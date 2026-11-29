from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from database import get_session
from models import Menu, Order, OrderItem, Product, User
from regles import est_jour_ferme, menu_est_servi
from schemas.order import OrderIn, OrderItemOut, OrderOut, StatusIn
from security import get_current_user, require_admin

router = APIRouter(tags=["Commandes"])


def quantities_by_product(lines: list[OrderItem], session: Session) -> dict[int, int]:
    quantities = {}
    for line in lines:
        if line.product_id is not None:
            product_ids = [line.product_id]
        else:
            product_ids = [product.id for product in session.get(Menu, line.menu_id).products]
        for product_id in product_ids:
            quantities[product_id] = quantities.get(product_id, 0) + line.quantity
    return quantities


def order_lines(order: Order, session: Session) -> list[OrderItem]:
    return session.exec(select(OrderItem).where(OrderItem.order_id == order.id)).all()


def order_to_out(order: Order, session: Session) -> OrderOut:
    items = []
    for line in order_lines(order, session):
        if line.menu_id is not None:
            kind = "menu"
            item_id = line.menu_id
            name = session.get(Menu, line.menu_id).name
        else:
            kind = "product"
            item_id = line.product_id
            name = session.get(Product, line.product_id).name
        items.append(OrderItemOut(
            kind=kind,
            item_id=item_id,
            name=name,
            quantity=line.quantity,
            unit_price_cents=line.unit_price_cents,
        ))

    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        pickup_date=order.pickup_date,
        status=order.status,
        created_at=order.created_at,
        items=items,
        total_cents=sum(item.quantity * item.unit_price_cents for item in items),
    )


def get_order_or_404(order_id: int, user: User, session: Session) -> Order:
    order = session.get(Order, order_id)
    if order is None or (order.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Commande introuvable")
    return order


@router.post("/orders", status_code=201, response_model=OrderOut, summary="Passer une commande")
def create_order(
    body: OrderIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if body.pickup_date <= date.today():
        raise HTTPException(status_code=400, detail="La date de retrait doit être dans le futur")

    if est_jour_ferme(body.pickup_date, session):
        raise HTTPException(status_code=400, detail="Le restaurant est fermé ce jour-là")

    lines = []
    for item in body.items:
        if item.kind == "menu":
            menu = session.get(Menu, item.item_id)
            if menu is None or not menu_est_servi(menu, body.pickup_date):
                raise HTTPException(status_code=400, detail=f"Le menu {item.item_id} n'est pas servi ce jour-là")
            lines.append(OrderItem(menu_id=menu.id, quantity=item.quantity, unit_price_cents=menu.price_cents))
        else:
            product = session.get(Product, item.item_id)
            if product is None or not product.is_available:
                raise HTTPException(status_code=400, detail=f"Le produit {item.item_id} n'est pas disponible")
            lines.append(OrderItem(product_id=product.id, quantity=item.quantity, unit_price_cents=product.price_cents))

    quantities = quantities_by_product(lines, session)
    for product_id, quantity in quantities.items():
        product = session.get(Product, product_id)
        if product.stock < quantity:
            raise HTTPException(status_code=409, detail=f"Stock insuffisant pour « {product.name} »")

    for product_id, quantity in quantities.items():
        product = session.get(Product, product_id)
        product.stock -= quantity
        session.add(product)

    order = Order(user_id=user.id, pickup_date=body.pickup_date)
    session.add(order)
    try:
        session.flush()
        for line in lines:
            line.order_id = order.id
            session.add(line)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Stock insuffisant")

    session.refresh(order)
    return order_to_out(order, session)


@router.get("/users/me/orders", response_model=list[OrderOut], summary="Mes commandes")
def my_orders(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    orders = session.exec(
        select(Order).where(Order.user_id == user.id).order_by(Order.pickup_date.desc(), Order.id.desc())
    ).all()
    return [order_to_out(order, session) for order in orders]


@router.get("/orders/{order_id}", response_model=OrderOut, summary="Voir une commande (la sienne, ou admin)")
def read_order(
    order_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return order_to_out(get_order_or_404(order_id, user, session), session)


@router.delete("/orders/{order_id}", status_code=204, summary="Annuler ma commande")
def cancel_order(
    order_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    order = session.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Commande introuvable")
    if order.status != "pending":
        raise HTTPException(status_code=400, detail="Seule une commande en attente peut être annulée")
    if order.pickup_date <= date.today():
        raise HTTPException(status_code=400, detail="Trop tard pour annuler cette commande")

    for product_id, quantity in quantities_by_product(order_lines(order, session), session).items():
        product = session.get(Product, product_id)
        product.stock += quantity
        session.add(product)

    order.status = "cancelled"
    session.add(order)
    session.commit()


@router.get("/orders", response_model=list[OrderOut], summary="Commandes d'un jour de retrait (admin)")
def orders_by_date(
    date: date,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    orders = session.exec(select(Order).where(Order.pickup_date == date).order_by(Order.id)).all()
    return [order_to_out(order, session) for order in orders]


@router.patch("/orders/{order_id}/status", response_model=OrderOut, summary="Changer le statut d'une commande (admin)")
def update_order_status(
    order_id: int,
    body: StatusIn,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    order = get_order_or_404(order_id, admin, session)
    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="Cette commande a été annulée")

    order.status = body.status
    session.add(order)
    session.commit()
    session.refresh(order)
    return order_to_out(order, session)
