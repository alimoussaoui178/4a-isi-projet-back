# Analyse du back-end Pol-eat-heck

Réponse à la partie « Extension : analyse » de l'énoncé : à partir de notre application et de sa conception, comment améliorer sa sécurité, son extensibilité et sa résilience.

- Partie 1, sécurité : Yazi
- Parties 2 et 3, extensibilité et résilience : Ali

---

## 1. Sécurité

### 1.1 Ce qui est déjà en place

| Mesure | Où | Ce que ça protège |
|---|---|---|
| Mots de passe hachés avec **Argon2** (pwdlib), jamais stockés ni renvoyés en clair | `security.py`, `models/accounts.py` | Une fuite de la base ne donne pas les mots de passe |
| Mot de passe initial **généré aléatoirement** (`secrets`) et affiché une seule fois | `routers/auth.py` | Pas de mots de passe faibles choisis à l'inscription |
| **Token JWT signé** (HS256), valable 24 h, clé lue dans `POLIEATHECK_SECRET` | `security.py` | Le token ne peut pas être modifié ou fabriqué sans la clé |
| Le token ne contient que l'**id** de l'utilisateur ; le rôle et le blocage sont **relus en base à chaque requête** | `security.py` (`get_current_user`) | Un compte bloqué ou un admin rétrogradé perd ses droits immédiatement, même avec un token encore valide |
| Contrôle d'accès **centralisé** : `Depends(get_current_user)` et `Depends(require_admin)` | toutes les routes | Le niveau d'accès est visible dans la signature de chaque route : un oubli se repère facilement |
| Même message d'erreur au login que le nom existe ou non | `routers/auth.py` | Limite la découverte des noms d'utilisateur |
| Commande d'un autre utilisateur : **404** et pas 403 | `routers/orders.py` | Ne révèle pas qu'une commande existe |
| Compte admin créable **uniquement en ligne de commande** | `create_admin.py` | Aucune route ne permet de devenir admin |
| Toutes les entrées validées par **Pydantic** (422 sinon) | `schemas/` | Pas de données inattendues jusqu'à la base |
| Requêtes SQL faites par l'ORM (paramètres liés) | `routers/` | Pas d'injection SQL |
| Contraintes `CHECK`, clés étrangères et **transaction** sur les commandes | `models/`, `routers/orders.py` | Le stock ne peut jamais devenir négatif, même avec deux commandes simultanées |
| Front **servi par le back**, à la même adresse que l'API, sans CORS | `main.py` | Aucun autre site n'est autorisé à appeler l'API depuis le navigateur d'un utilisateur |

### 1.2 Faiblesses identifiées et améliorations proposées

| # | Faiblesse | Risque | Amélioration proposée |
|---|---|---|---|
| 1 | La clé JWT a une **valeur par défaut dans le code** | Si elle n'est pas changée en production, n'importe qui peut fabriquer un token admin | Refuser de démarrer en production sans `POLIEATHECK_SECRET` ; générer une clé longue avec `secrets.token_urlsafe(32)` |
| 2 | Le serveur parle en **HTTP** | Mots de passe et tokens lisibles sur le réseau | **HTTPS** avec un reverse proxy (Nginx ou Caddy + Let's Encrypt) sur l'IAAS ou le Raspberry |
| 3 | **Pas de limite de tentatives** sur le login ni sur l'inscription | Attaque par force brute sur un mot de passe ; création massive de comptes | Limiter le nombre de requêtes par IP (ex. bibliothèque `slowapi`), bloquer temporairement après plusieurs échecs |
| 4 | **Pas de révocation des tokens** : changer de mot de passe n'invalide pas les anciens | Un token volé reste utilisable jusqu'à 24 h | Durée plus courte (15 à 60 min) avec un *refresh token*, ou une colonne `token_version` dans `users`, incrémentée au changement de mot de passe et vérifiée dans le token |
| 5 | Le front garde le token dans le **sessionStorage** | Une faille XSS côté front permettrait de voler le token | Cookie `HttpOnly` + `SameSite` (avec protection CSRF), ou au minimum une *Content Security Policy* et `textContent` au lieu de `innerHTML` côté front |
| 6 | Au login, le hash n'est calculé que **si le nom existe** | La différence de temps de réponse peut révéler si un nom existe | Vérifier un hash factice quand l'utilisateur n'existe pas, pour un temps de réponse constant |
| 7 | `create_admin.py` reçoit le mot de passe **en argument** | Il reste visible dans l'historique du terminal | Le demander avec `getpass` (saisie masquée) |
| 8 | Politique de mot de passe minimale (**8 caractères**) | Mots de passe faciles à deviner après un changement | Longueur minimale plus grande et refus des mots de passe les plus courants |
| 9 | **Aucune journalisation** des actions sensibles | Impossible de savoir qui a bloqué un compte ou de repérer une attaque | Journal d'audit : connexions échouées, blocages, changements de statut des commandes |
| 10 | La documentation `/docs` est **exposée en production** | Donne la carte complète de l'API à un attaquant | La désactiver en production (`FastAPI(docs_url=None)`) ou la protéger |
| 11 | Versions des dépendances **non figées** dans `requirements.txt` | Une mise à jour peut introduire une faille ou casser l'application | Épingler les versions et vérifier les failles connues (`pip-audit`, Dependabot) |

### 1.3 Priorités

Avec une journée de plus, nous ferions dans cet ordre :

1. **Clé secrète obligatoire et HTTPS** (points 1 et 2) : sans eux, les autres protections ne servent à rien en production.
2. **Limite de tentatives sur le login** (point 3) : la seule attaque possible sans aucun accès préalable.
3. **Révocation des tokens** avec `token_version` (point 4) : une colonne et quelques lignes dans `security.py`.
4. **`getpass` dans `create_admin.py`** (point 7) : quelques lignes.

---

## 2. Extensibilité

Pouvoir ajouter une fonctionnalité sans casser ni réécrire l'existant.

### 2.1 Ce qui est déjà en place

| Choix de conception | Où | Ce que ça permet |
|---|---|---|
| **Un router par famille de routes** (produits, menus, fermetures, comptes, commandes) | `routers/` | Ajouter une famille = un nouveau fichier + une ligne `include_router` dans `main.py`, sans toucher aux autres |
| **Schémas séparés des modèles** : `schemas/` décrit le JSON de l'API, `models/` décrit les tables | `schemas/`, `models/` | L'API et la base évoluent séparément. Ex. : un menu est stocké dans 3 tables mais renvoyé comme un seul objet (`menu_to_out`) ; le front ne voit pas ce découpage |
| **Règles métier isolées** dans des fonctions courtes | `regles.py` | `est_jour_ferme` et `menu_est_servi` servent à la fois au catalogue (`GET /menus?date=`) et aux commandes : une règle qui change ne se modifie qu'à un seul endroit (ex. la convention 0 = lundi) |
| **Injection de dépendances** FastAPI : `Depends(get_session)`, `Depends(require_admin)` | toutes les routes | La sécurité est passée de « bidon » à « réelle » sans changer une seule route du catalogue. Changer de base ou d'authentification ne touche qu'une fonction |
| **Tables de liaison** au lieu de colonnes multiples | `menu_products`, `menu_weekdays` | Un menu peut avoir autant de produits et de jours qu'on veut, sans changer le schéma |
| **Contrat d'API écrit avant le code**, et `/docs` généré automatiquement | contrat, `/docs` | Le front et le back avancent en parallèle (paliers 1 → 4) ; une nouvelle route apparaît seule dans la doc |
| **Configuration par variables d'environnement** avec valeurs par défaut | `POLIEATHECK_*` | Même code en développement, sur l'IAAS ou sur le Raspberry |
| **Front découplé** en sous-module, servi en fichiers statiques | `front/`, `main.py` | Le front peut être changé (ou remplacé par une appli mobile) sans toucher au back : il ne dépend que du contrat |
| **SQLModel / SQLAlchemy** au lieu de SQL écrit à la main | `database.py`, `models/` | Passer de SQLite à PostgreSQL ne demande que de changer l'URL de connexion |

### 2.2 Limites et améliorations proposées

| # | Limite actuelle | Conséquence | Amélioration proposée |
|---|---|---|---|
| 1 | Les tables sont créées par `create_all()`, qui **ne modifie jamais une table existante** | Ajouter une colonne (ex. `allergenes` sur `products`) oblige à supprimer la base et à perdre les données | Utiliser des **migrations** avec **Alembic** : chaque changement de schéma devient un script versionné et rejouable |
| 2 | **Pas de version dans l'URL** (`/api/products`) | Changer le format d'une réponse casse le front déjà déployé | Préfixer par `/api/v1` ; une v2 peut coexister pendant la transition |
| 3 | Une partie de la logique est **dans les routes** (conversion des menus, vérifications des commandes) | Impossible de la réutiliser ailleurs (script, tâche planifiée, tests) sans passer par HTTP | Une couche `services/` entre les routes et la base ; les routes ne feraient que lire la requête et renvoyer la réponse |
| 4 | Les variables d'environnement sont **lues à plusieurs endroits** (`os.getenv` dans 3 fichiers) | Ajouter un réglage oblige à chercher où il est lu | Une classe `Settings` unique avec **pydantic-settings**, validée au démarrage |
| 5 | Les listes renvoient **tout** (`GET /products`, `GET /menus`) | Avec beaucoup de produits ou d'historique, réponses lentes et lourdes | **Pagination** (`?limit=&offset=`) et filtres (catégorie, prix) |
| 6 | Un produit ou menu déjà commandé **ne peut pas être supprimé** (409) | L'admin ne peut pas « nettoyer » le catalogue | Colonne `is_archived` : le produit disparaît du catalogue mais reste dans l'historique des commandes |
| 7 | Deux rôles seulement (`user` / `admin`), fixés par un `CHECK` | Impossible d'ajouter un rôle « cuisine » qui verrait les commandes sans gérer les comptes | Une table `roles` / `permissions`, et une dépendance `require_permission("orders:read")` |
| 8 | **Aucun test automatique** dans le dépôt (tests faits à la main dans `/docs`) | Chaque nouvelle fonctionnalité risque de casser une ancienne sans qu'on le voie | Tests `pytest` + `TestClient` sur une base temporaire, lancés à chaque PR (voir 3.2) |

### 2.3 Priorités

1. **Migrations Alembic** (point 1) : c'est la condition pour faire évoluer la base sans perdre les données.
2. **Archivage** (point 6) : demandé implicitement par l'énoncé (gérer un catalogue qui change chaque semaine).
3. **Tests automatiques** (point 8) : ils rendent tous les autres changements moins risqués.

---

## 3. Résilience

Résister aux erreurs (données invalides, actions simultanées) et aux pannes (serveur, disque).

### 3.1 Ce qui est déjà en place

| Mesure | Où | Ce que ça protège |
|---|---|---|
| **Validation de toutes les entrées** par Pydantic (types, `ge=0`, longueurs, dates cohérentes) | `schemas/` | Une donnée mal formée donne une **422** claire, jamais une erreur 500 |
| **Contraintes dans la base** : `CHECK` (prix et stock ≥ 0, jours entre 0 et 6, statut…), `NOT NULL`, `UNIQUE` | `models/` | Même si le code Python a un bug, la base refuse une donnée incohérente |
| **Clés étrangères activées** à chaque connexion (`PRAGMA foreign_keys = ON`) | `database.py` | SQLite les ignore par défaut : sans ça, une commande pourrait pointer vers un produit supprimé |
| **Erreurs de la base traduites** : `IntegrityError` → **409** avec un message | `routers/products.py`, `menus.py`, `orders.py` | Supprimer un produit utilisé ou commander le dernier article en même temps qu'un autre donne une erreur propre, pas un plantage |
| **Transaction** sur la création d'une commande, avec `rollback` en cas d'échec | `routers/orders.py` | Une commande est enregistrée entièrement ou pas du tout : jamais de stock décrémenté sans commande |
| `null` refusé dans le `PATCH` produit | `schemas/product.py` | Ancien bug corrigé : `{"name": null}` donnait une 500 |
| **Une session par requête**, fermée automatiquement (`with` + `yield`) | `database.py` | Pas de connexion laissée ouverte après une erreur |
| **Prix copié** dans la commande au moment où elle est passée | `order_items.unit_price_cents` | Changer un prix ne modifie pas les commandes déjà passées |
| `create_all()` **idempotent** au démarrage | `database.py` | Relancer le serveur ne casse ni n'efface jamais la base |
| L'API **démarre même sans le front** | `main.py` | Un problème côté front ne rend pas l'API indisponible |
| Route `GET /api/health` | `main.py` | Un outil de supervision peut vérifier que le serveur répond |

### 3.2 Faiblesses identifiées et améliorations proposées

| # | Faiblesse | Risque | Amélioration proposée |
|---|---|---|---|
| 1 | **Aucune sauvegarde** : toute la base est **un seul fichier** | Disque ou carte SD du Raspberry abîmé = toutes les commandes et tous les comptes perdus | Sauvegarde automatique quotidienne (`sqlite3 polieatheck.db ".backup ..."` dans une tâche `cron`), copiée **hors de la machine** |
| 2 | **Aucune journalisation** (pas de `logging`) | Après une panne ou une erreur 500, impossible de savoir ce qui s'est passé | Module `logging` (fichier tournant) + un gestionnaire d'exceptions global qui journalise l'erreur et renvoie un message propre |
| 3 | SQLite **verrouille toute la base** pendant une écriture | Plusieurs commandes au même moment peuvent échouer avec « database is locked » | Activer le mode **WAL** (`PRAGMA journal_mode = WAL`) et un `busy_timeout` ; au-delà de quelques dizaines d'utilisateurs simultanés, passer à **PostgreSQL** (un changement d'URL grâce à SQLModel) |
| 4 | Le serveur est lancé **à la main** | Si le processus plante ou si la machine redémarre, l'application reste arrêtée | Service **systemd** avec `Restart=always` sur l'IAAS / le Raspberry |
| 5 | `/api/health` répond « ok » **sans tester la base** | Le serveur peut sembler vivant alors que la base est inaccessible | Faire un `SELECT 1` dans `/health` et renvoyer 503 en cas d'échec ; supervision qui alerte (ex. Uptime Kuma) |
| 6 | **Un seul serveur**, un seul processus | Une panne = service indisponible pour tout le monde | Plusieurs workers (`fastapi run --workers 4`) et, si besoin, une deuxième machine derrière un reverse proxy (nécessite PostgreSQL) |
| 7 | **Pas d'intégration continue** : les PR sont fusionnées après un test manuel | Une régression peut arriver sur `main` sans être vue | **GitHub Actions** qui lance les tests `pytest` à chaque PR et bloque la fusion s'ils échouent |
| 8 | Changer le schéma oblige à **supprimer la base** (voir 2.2, point 1) | Perte de données à chaque évolution | Migrations Alembic, testées sur une copie de la sauvegarde avant la production |

### 3.3 Priorités

1. **Sauvegarde automatique hors machine** (point 1) : c'est la seule panne dont on ne peut pas se remettre aujourd'hui.
2. **systemd + journalisation** (points 2 et 4) : le service redémarre seul, et on sait pourquoi il est tombé.
3. **Mode WAL** (point 3) : deux lignes dans `database.py`, et les commandes simultanées ne se bloquent plus.
4. **Intégration continue** (point 7) : protège `main` contre les régressions.
