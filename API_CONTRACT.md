# Contrat d'API (à compléter ensemble)

| Méthode | Route | Corps (JSON) | Réponse | Responsable |
|---|---|---|---|---|
| POST | /auth/register | nom, email, mot_de_passe | 201 + user | Thérèse |
| POST | /auth/login | email, mot_de_passe | 200 + session | Thérèse |
| GET | /api/me | - | profil + scores | Thérèse |
| POST | /games/click/submit | clics, durée | points + score global | Romaric |
| POST | /games/typing/submit | texte saisi, durée | points + score global | Otniel |
| POST | /games/quiz/submit | réponses | points + score global | Otniel |
| GET | /api/leaderboard?limit=10 | - | [{rank, player, score}] | Cyrille |
| POST | /admin/adjust | user_id, points, motif | nouveau score | à répartir |

Règle : le serveur calcule les points (RG03), jamais le navigateur.
Tous les jeux appellent `services.scores.submit_score(user_id, game, points)`.
