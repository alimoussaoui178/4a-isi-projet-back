from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from database import get_session
from models import User
from schemas.user import BlockIn, PasswordChangeIn, UserOut
from security import get_current_user, hash_password, require_admin, verify_password

router = APIRouter(tags=["Utilisateurs"])


@router.get("/users/me", response_model=UserOut, summary="Voir mon compte")
def read_me(user: User = Depends(get_current_user)):
    return user


@router.patch("/users/me/password", status_code=204, summary="Changer mon mot de passe")
def change_password(
    body: PasswordChangeIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Ancien mot de passe incorrect")

    user.password_hash = hash_password(body.new_password)
    session.add(user)
    session.commit()


@router.get("/users", response_model=list[UserOut], summary="Lister tous les comptes (admin)")
def list_users(admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    return session.exec(select(User).order_by(User.id)).all()


@router.patch("/users/{user_id}/block", response_model=UserOut, summary="Bloquer / débloquer un compte (admin)")
def block_user(
    user_id: int,
    body: BlockIn,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Un admin ne peut pas se bloquer lui-même")

    user.is_blocked = body.blocked
    session.add(user)
    session.commit()
    session.refresh(user)
    return user
