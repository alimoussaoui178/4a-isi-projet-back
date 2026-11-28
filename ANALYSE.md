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
| **CORS** limité aux origines de développement | `main.py` | Un site tiers ne peut pas appeler l'API depuis le navigateur d'un utilisateur |

### 1.2 Faiblesses identifiées et améliorations proposées

| # | Faiblesse | Risque | Amélioration proposée |
|---|---|---|---|
| 1 | La clé JWT a une **valeur par défaut dans le code** | Si elle n'est pas changée en production, n'importe qui peut fabriquer un token admin | Refuser de démarrer en production sans `POLIEATHECK_SECRET` ; générer une clé longue avec `secrets.token_urlsafe(32)` |
| 2 | Le serveur parle en **HTTP** | Mots de passe et tokens lisibles sur le réseau | **HTTPS** avec un reverse proxy (Nginx ou Caddy + Let's Encrypt) sur l'IAAS ou le Raspberry |
| 3 | **Pas de limite de tentatives** sur le login ni sur l'inscription | Attaque par force brute sur un mot de passe ; création massive de comptes | Limiter le nombre de requêtes par IP (ex. bibliothèque `slowapi`), bloquer temporairement après plusieurs échecs |
| 4 | **Pas de révocation des tokens** : changer de mot de passe n'invalide pas les anciens | Un token volé reste utilisable jusqu'à 24 h | Durée plus courte (15 à 60 min) avec un *refresh token*, ou une colonne `token_version` dans `users`, incrémentée au changement de mot de passe et vérifiée dans le token |
| 5 | Le front garde le token dans le **localStorage** | Une faille XSS côté front permettrait de voler le token | Cookie `HttpOnly` + `SameSite` (avec protection CSRF), ou au minimum une *Content Security Policy* et `textContent` au lieu de `innerHTML` côté front |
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

À compléter par Ali (tâche A8).

---

## 3. Résilience

À compléter par Ali (tâche A8).
