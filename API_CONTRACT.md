# Contrat d'API (à compléter ensemble)

## Format de réponse commun

Toutes les réponses JSON suivent l'un des deux formats :

| Cas | Corps JSON | Exemple |
|-----|-----------|---------|
| Succès | `{"ok": true, "data": ...}` | `{"ok": true, "data": [{...}]}` |
| Erreur | `{"ok": false, "error": ...}` | `{"ok": false, "error": "Non authentifié"}` |

## Gestionnaires d'erreurs globaux (app.py)

| Code HTTP | Message renvoyé | Signification |
|-----------|----------------|---------------|
| 400 | `Requête invalide` | Mauvaise requête client |
| 401 | `Non authentifié` | Session manquante ou invalide |
| 403 | `Accès interdit` | Droits insuffisants (rôle non admin) |
| 404 | `Ressource introuvable` | Route inexistante |
| 500 | `Erreur interne du serveur` | Erreur serveur (aucun détail interne exposé) |

## Configuration de la session (config.py)

- Cookie : `triplay_session`, `HttpOnly`, `SameSite=Lax`
- `Secure` : activable via la variable d'environnement `SESSION_SECURE=true` (désactivé par défaut en local HTTP)
- Durée de vie : 2 heures (`PERMANENT_SESSION_LIFETIME`)

## Décorateurs d'authentification (auth/decorators.py)

- `get_current_user_id()` : lit `session["user_id"]` (ou `None`).
- `@login_required` : renvoie 401 JSON si l'utilisateur n'est pas connecté.
- `@admin_required` : renvoie 401 si non connecté, 403 si le rôle lu dans Redis (`user:<id>.role`) n'est pas `"administrateur"`, 503 si Redis est indisponible.
- Le rôle est **relevé dans Redis à chaque requête** (jamais mis en cache en session).

| Méthode | Route | Corps (JSON) | Réponse | Responsable |
|---|---|---|---|---|
| POST | /auth/register | nom, email, mot_de_passe | 201 + user (sans password_hash) | Thérèse |
| POST | /auth/login | email, mot_de_passe | 200 + user (sans password_hash) | Thérèse |
| POST | /auth/logout | - | 200 + message | Thérèse |
| GET | /api/me | - | profil + scores (sans password_hash) | Thérèse |
| GET | /games/typing/ | - | page de jeu HTML | Romaric |
| POST | /games/typing/start | - | 200 + {game_id, text_len} | Romaric |
| POST | /games/typing/submit | texte saisi | points + score global (points = min(100, floor(wpm * précision * 2 + 0.5)), durée mesurée côté serveur) | Romaric |
| POST | /games/click/submit | game_id, clics | points + score global | Romaric |
| POST | /games/quiz/submit | réponses | points + score global | Otniel |
| GET | /api/leaderboard?limit=10&offset=0 | - | `{ok, data: [{rank, player, score}]}` | Cyrille |
| GET | /api/leaderboard/me | - | `{ok, data: {rank, score}}` (login_required) | Cyrille |
| GET | /api/leaderboard/count | - | `{ok, data: {count}}` | Cyrille |
| POST | /admin/adjust | user_id, points, motif | nouveau score | à répartir |

## Commande CLI

| Commande | Description |
|----------|-------------|
| `flask create-admin` | Crée un compte administrateur (email et mot de passe saisis interactivement, jamais en dur dans le code) |

Règle : le serveur calcule les points (RG03), jamais le navigateur.
Tous les jeux appellent `services.scores.submit_score(user_id, game, points)`.

Pour le Click Challenge, la durée de la partie est mesurée par le serveur (horodatage de début stocké dans `play:<game_id>`), jamais reçue du navigateur. Le client ne doit pas envoyer de durée.

Pour le Typing Challenge, la vitesse (WPM) et la précision sont calculées par le serveur à partir du texte saisi par le client. La durée maximale admise est de 65 secondes. Le client ne doit pas envoyer de durée.
