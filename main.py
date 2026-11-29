import os

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from database import init_db
from routers import auth, closing_days, menus, orders, products, users


# Au démarrage du serveur : crée les tables manquantes dans polieatheck.db
init_db()

app = FastAPI(
    title="Pol-eat-heck API",
    description="API du projet Pol-eat-heck (contrat back ↔ front)",
    version="0.1.0",
)

# Toutes les routes de l'API sont sous /api (voir le contrat).
# La racine / est réservée au front (voir la fin du fichier).
api = APIRouter(prefix="/api")


@api.get("/health", summary="Vérifier que l'API répond")
def health():
    return {"status": "ok"}


# Partie Yazi : utilisateurs et commandes
api.include_router(auth.router)
api.include_router(users.router)
api.include_router(orders.router)

# Partie Ali : catalogue (products, menus, closing_days)
api.include_router(products.router)
api.include_router(menus.router)
api.include_router(closing_days.router)

app.include_router(api)

# Front servi en fichiers statiques sur la racine / (même adresse que l'API).
# Le dossier vient du dépôt 4a-isi-projet-front, ajouté en sous-module git dans front/.
# Chemin modifiable avec la variable POLIEATHECK_FRONT_DIR.
# Monté APRÈS /api : les routes de l'API restent prioritaires sur les fichiers du front.
FRONT_DIR = os.getenv("POLIEATHECK_FRONT_DIR", "front")

if os.path.isdir(FRONT_DIR):
    # html=True : / renvoie index.html, et /page/ renvoie page/index.html
    app.mount("/", StaticFiles(directory=FRONT_DIR, html=True), name="front")
else:
    # Pas de dossier front : l'API démarre quand même, seul / répond 404.
    print(f"Front non servi : dossier « {FRONT_DIR} » introuvable.")
