# Module Membre 4 — Typing Challenge & Quiz Challenge

Documentation d'intégration de la branche `feature/typing-quiz` (Otniel) avec le reste du projet **TriPlay**.

## 1. Fichiers ajoutés / complétés

- `games/models.py` : implémentation exacte du diagramme de classes (`Jeu` abstraite, `TypingChallenge`, `QuizChallenge`, `Question`, `Partie`) et exceptions métier.
- `games/data/typing_texts.py` : banque de 10 textes français équilibrés (220–300 caractères) couvrant Redis/Big Data, Informatique, Culture & Togo et Général.
- `games/data/quiz_questions.py` : banque de 32 questions réparties en 4 thèmes (dont 12 sur Redis & Big Data) avec explications pédagogiques.
- `games/store.py` : persistance Redis des parties (`partie:<id>`), verrou atomique anti-double soumission (`SET NX`), historique (`history:games`, `history:user:<id>:<jeu>`) et lecture des scores/rangs (`HGET`, `ZSCORE`, `ZREVRANK`).
- `games/common.py` : lecture de la session utilisateur (RG02), gestion d'erreurs JSON (F25) et appel direct à `services.scores.submit_score(user_id, game, points)`.
- `games/typing_game.py` : Blueprint Flask `/games/typing` (F07, F08, T04, T12).
- `games/quiz.py` : Blueprint Flask `/games/quiz` (F09, F10, T05, T12).
- `games/memory_redis.py` : implémentation Redis en mémoire utilisée uniquement par les tests et le lanceur local autonome.
- `templates/games/typing.html`, `templates/games/quiz.html`, `static/css/typing_quiz.css`, `static/js/game_ui.js`, `static/js/typing_game.js`, `static/js/quiz_game.js` : interfaces web responsives (noms dédiés pour éviter tout conflit avec `feature/frontend`).
- `run_typing_quiz_dev.py`, `templates/games/dev_hub.html` & `static/js/dev_hub.js` : lanceur de test local autonome.
- `tests/test_typing_quiz.py` : suite de tests automatisés (`unittest`).

## 2. Routes API (conformes à `API_CONTRACT.md`)

### Typing Challenge (`/games/typing`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| GET | `/games/typing/` | Interface web du Typing Challenge | Optionnelle (requise pour jouer) |
| GET | `/games/typing/ping` | Sonde de santé | Non |
| GET | `/games/typing/texts` | Catégories de textes et barème | Non |
| POST | `/games/typing/start` | Crée une `Partie` côté serveur et renvoie `{partie_id, texte, duree, score_max}` | Oui (401) |
| POST | `/games/typing/submit` | Valide `{partie_id?, texte_saisi, duree?}` côté serveur, appelle `submit_score(user_id, "typing", points)` et renvoie score, vitesse (MPM), précision (%), `typing_score`, `score_global`, `rang` | Oui (401) |
| GET | `/games/typing/history` | Dernières parties validées du joueur | Oui (401) |

### Quiz Challenge (`/games/quiz`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| GET | `/games/quiz/` | Interface web du Quiz Challenge | Optionnelle (requise pour jouer) |
| GET | `/games/quiz/ping` | Sonde de santé | Non |
| GET | `/games/quiz/categories` | Catégories et barème (+10 / −5, min 0) | Non |
| POST | `/games/quiz/start` | Crée une `Partie` de 10 questions aléatoires **sans exposer `bonneReponse`** (RG03) | Oui (401) |
| POST | `/games/quiz/submit` | Valide `{partie_id?, reponses}` côté serveur, appelle `submit_score(user_id, "quiz", points)` et renvoie score, `score_brut`, statistiques, `corrections`, `quiz_score`, `score_global`, `rang` | Oui (401) |
| GET | `/games/quiz/history` | Dernières parties validées du joueur | Oui (401) |

## 3. Points d'intégration avec l'équipe

- **Membre 1 (Backend)** : aucun fichier existant de `develop` n'est cassé ; `games/__init__.py` enregistre déjà `typing_bp` et `quiz_bp`.
- **Membre 2 (Auth)** : `games/common.py` lit `session["user_id"]` (ou `session["user"]["id"]`). Sans session, les routes API retournent `401 Unauthorized` (RG02).
- **Membre 5 (Redis & classement)** : les deux jeux appellent exactement `services.scores.submit_score(user_id, "typing", points)` et `services.scores.submit_score(user_id, "quiz", points)`. Clés supplémentaires utilisées : `partie:<id>`, `partie:active:<jeu>:<user_id>`, `partie:validated:<id>`, `history:games`, `history:user:<user_id>:<jeu>`.
- **Membre 6 (Frontend)** : les pages `/games/typing/` et `/games/quiz/` reprennent la même charte visuelle (`--typing`, `--quiz`, polices `Bricolage Grotesque` et `DM Sans`), et `static/js/game.js` pourra aussi appeler directement les mêmes routes JSON `/start` et `/submit`.

## 4. Tests et lancement local

```bash
# Lancer toute la suite de tests automatisés (aucun serveur Redis requis)
python -m unittest discover -s tests -v

# Lancer le mode autonome local (utilise Redis si lancé, sinon fallback mémoire)
python run_typing_quiz_dev.py
# Ouvrir http://127.0.0.1:5000/dev
```
