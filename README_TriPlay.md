# TriPlay — README de contexte et de reprise

> Plateforme de mini-jeux avec classement global en temps réel.
> Projet académique IAI-TOGO (cours Big Data / Redis). Cahier des charges v1.0, novembre 2026.
> Ce document résume tout ce qui a été décidé et fait, et ce qu'il reste à faire, pour reprendre le projet sans perdre le contexte.

---

## 1. Situation actuelle (à lire en premier)

- **Auteur** : Nathan, étudiant en 3e année de Génie Logiciel à l'IAI-TOGO. Il travaille sous **Windows / PowerShell**, avec **VS Code**.
- **Mode de travail** : le projet était prévu en équipe de 6. **Nathan le réalise désormais seul**, en s'appuyant sur l'agent IA **Cline** qui écrit le code. Le rôle de l'assistant (Claude) est donc de fournir des workflows, des consignes précises et de la relecture. Éviter de répondre avec de grands blocs de code à copier-coller, sauf demande explicite : donner plutôt les étapes et les prompts à transmettre à Cline.
- **Langue** : tout en français.
- **Avancement** : le **squelette de l'application Flask est construit, testé et fonctionne en local** (toutes les routes `/ping` répondent, `/health` répond, la connexion à Redis est validée). Le dépôt GitHub et les branches ont été créés. **Aucune fonctionnalité métier n'est encore développée** : ni authentification, ni jeux, ni logique de classement complète.
- **Prochaine étape** : voir la section 10 (feuille de route).

---

## 2. Objectif du projet

Concevoir une application web où des joueurs s'inscrivent, jouent à trois mini-jeux, et voient leur score global alimenter un **classement mis à jour en temps réel**.

Le but technique principal est de mettre en œuvre les **Sorted Sets de Redis** : ajout d'un membre, incrémentation et décrémentation d'un score, tri automatique, consultation du rang.

Acteurs :
- **Joueur** : crée un compte, se connecte, joue, consulte ses scores et le classement.
- **Administrateur** : consulte les joueurs et ajuste leurs points, avec un motif obligatoire.

---

## 3. Stack technique

| Composant | Technologie |
|---|---|
| Serveur | Python, Flask (architecture « app factory » + blueprints) |
| Base de données | Redis (Hashes, Sorted Set, éventuellement Stream/List pour l'historique) |
| Client Redis | redis-py |
| Interface | HTML, CSS, JavaScript (templates Jinja2) |
| Actualisation du classement | Polling JavaScript toutes les ~2 s (Flask-SocketIO en option, plus tard) |
| Variables d'environnement | python-dotenv, fichier `.env` |
| Déploiement visé | Render (ou équivalent) + Redis Cloud ou Upstash |

`requirements.txt` (versions figées par `pip freeze`, celui de Nathan) :
```
blinker==1.9.0
click==8.5.1
Flask==3.1.3
itsdangerous==2.2.0
Jinja2==3.1.6
MarkupSafe==3.0.4
python-dotenv==1.2.4
redis==8.1.0
Werkzeug==3.1.9
```

---

## 4. Les mini-jeux et le barème (propositions de départ, à équilibrer)

| Jeu | Principe | Barème |
|---|---|---|
| Click Challenge | Cliquer sur une cible pendant 30 s | 1 point par clic valide, max 100 par partie |
| Typing Challenge | Recopier un texte en 60 s | Score selon vitesse et précision, max 100 |
| Quiz Challenge | 10 questions | +10 par bonne réponse, −5 par mauvaise, minimum 0 par partie |

**Score global = score clic + score saisie + score quiz.**
Le classement est trié par score global décroissant. En cas d'égalité, les joueurs peuvent partager le même rang (règle secondaire d'affichage possible).

---

## 5. Spécifications fonctionnelles (F01 à F26)

- **Comptes** : F01 création de compte ; F02 connexion/déconnexion ; F03 email unique ; F04 profil et statistiques.
- **Jeux** : F05–F06 Click (accès, mesure et validation des clics) ; F07–F08 Typing (accès, score selon vitesse et précision) ; F09–F10 Quiz (accès, points avec pénalités).
- **Scores** : F11 enregistrer les résultats validés ; F12 mettre à jour le score du jeu ; F13 mettre à jour le score global.
- **Classement** : F14 classement décroissant ; F15 rang d'un joueur ; F16 mise à jour sans intervention manuelle.
- **Administration** : F17 liste des joueurs ; F18 ajouter/retirer des points ; F19 motif obligatoire.
- **Contraintes** : F20 pas de score global négatif ; F21 pas de double validation d'une même partie ; F22 persistance après redémarrage ; F23 afficher scores personnels et résultats ; F24 droits joueur/admin distincts ; F25 signaler erreurs de saisie et opérations non autorisées ; F26 compatible navigateurs récents.

## 6. Règles de gestion (RG01 à RG14)

- RG01 identifiant de compte unique.
- RG02 authentification requise pour jouer et voir ses infos.
- **RG03 scores calculés et validés côté serveur ; le navigateur ne décide jamais du nombre de points.**
- RG04 score global = somme des trois scores.
- RG05 classement du plus élevé au plus faible.
- RG06 gain : augmente score du jeu et score global.
- RG07 pénalité : diminue score du jeu et score global.
- **RG08 score global jamais inférieur à zéro.**
- RG09 un joueur ne peut pas modifier son propre score.
- RG10 toute modification admin est enregistrée avec son motif.
- RG11 une même partie n'est comptée qu'une seule fois.
- **RG12 cohérence entre scores par jeu et classement global (opérations atomiques).**
- RG13 égalité : même rang possible.
- RG14 persistance selon la configuration de Redis.

## 7. Sécurité

- Mots de passe stockés **hachés** (jamais en clair).
- Routes admin protégées par contrôle de rôle.
- Validation de toutes les entrées côté serveur.
- Anti double soumission d'une partie.
- Clés et URL Redis dans des **variables d'environnement**, jamais dans le dépôt.
- HTTPS en production si l'hébergeur le permet.
- Ajustements de points réservés à l'admin et tracés.

---

## 8. Modèle de données Redis

**Hash par joueur** : clé `user:<id>`, champs `id`, `nom`, `email`, `click_score`, `typing_score`, `quiz_score`, `role` (joueur ou administrateur). Le mot de passe haché est à stocker aussi (champ à prévoir, par exemple `password_hash`). Prévoir un index pour retrouver un compte par email (par exemple une clé `email:<email>` → id), nécessaire pour F03 et la connexion.

**Sorted Set du classement** : clé `leaderboard:global`, membre `user:<id>` (ou identifiant du joueur), score = score global.

**Commandes utiles** : `HSET`, `HINCRBY`, `ZADD`, `ZINCRBY` (valeur négative possible pour décrémenter), `ZREVRANGE`, `ZREVRANK`, `ZSCORE`, `ZCARD`, `ZREM`.

**Atomicité** : les mises à jour d'une même partie (Hash + Sorted Set) doivent passer par une **transaction** (`pipeline(transaction=True)`) ou un **script Lua**.

**Historique** : parties et ajustements admin à conserver dans une Stream ou une List (format à définir pendant la conception détaillée).

---

## 9. Ce qui a déjà été fait

### 9.1 Squelette Flask (terminé, testé en local)

Arborescence :
```
triplay/
├── app.py                  # create_app() : config, Redis, enregistrement des blueprints, routes / et /health
├── config.py               # Config : SECRET_KEY, REDIS_URL (lus depuis .env via python-dotenv)
├── extensions.py           # redis_client partagé + init_redis(app)
├── auth/
│   ├── __init__.py         # from .routes import bp
│   └── routes.py           # blueprint "auth", préfixe /auth, route /ping
├── games/
│   ├── __init__.py         # liste `blueprints` = [click_bp, typing_bp, quiz_bp]
│   ├── click.py            # blueprint "click",  préfixe /games/click,  /ping
│   ├── typing_game.py      # blueprint "typing_game", préfixe /games/typing, /ping
│   └── quiz.py             # blueprint "quiz", préfixe /games/quiz, /ping
├── leaderboard/
│   ├── __init__.py
│   └── routes.py           # GET /api/leaderboard?limit=10 (ZREVRANGE), 503 si Redis indisponible
├── admin/
│   ├── __init__.py
│   └── routes.py           # blueprint "admin", préfixe /admin, /ping
├── services/
│   ├── __init__.py
│   └── scores.py           # LEADERBOARD_KEY, GAME_FIELDS, submit_score(user_id, game, points)
├── templates/index.html    # page d'accueil minimale
├── static/                 # vide (contient .gitkeep)
├── requirements.txt
├── .env.example            # SECRET_KEY, REDIS_URL
├── .gitignore              # venv/, .env, __pycache__/, *.pyc, .vscode/
├── README.md               # installation et lancement
└── API_CONTRACT.md         # tableau des routes prévues
```

Points clés du squelette :
- **`app.py`** utilise le pattern *app factory* : `create_app()` charge la config, initialise Redis, enregistre tous les blueprints, définit `/` et `/health`. Une instance `app = create_app()` est exposée pour `flask --app app run`.
- **`/health`** renvoie `{"status":"ok","redis":true|false}` (fait un `PING` Redis).
- **`services/scores.py`** : `submit_score(user_id, game, points)` ajoute les points au champ du jeu dans `user:<id>` (`HINCRBY`) et au Sorted Set `leaderboard:global` (`ZINCRBY`) dans une transaction. Jeux acceptés : `click`, `typing`, `quiz` (champs `click_score`, `typing_score`, `quiz_score`). **Les jeux ne doivent jamais écrire directement dans Redis : ils passent par cette fonction.**
- **Connexion Redis** : `extensions.redis_client` (decode_responses=True), reconfigurée avec `REDIS_URL` par `init_redis(app)`.

### 9.2 Vérifications effectuées par Nathan
- Environnement virtuel créé, dépendances installées.
- `flask --app app run --debug` démarre ; la page `/` affiche « TriPlay — le serveur fonctionne ».
- Les routes de test et `/health` répondent ; Redis (lancé via Docker : `docker run -d --name triplay-redis -p 6379:6379 redis`) est connecté.
- Une erreur d'import rencontrée au début (`cannot import name 'bp' from 'games.click'`) venait d'un fichier `games/click.py` incomplet ; corrigée.

### 9.3 Git
- Dépôt GitHub créé. Branches créées : une par membre (dont `feature/backend` pour Nathan), plus `develop` (branche d'harmonisation, alimentée par pull request).
- Maintenant que Nathan est seul, ce découpage peut être simplifié : par exemple travailler sur `develop` ou une branche par fonctionnalité, et fusionner dans `main` quand une étape fonctionne.
- **À confirmer** : que le squelette ci-dessus a bien été commité et poussé sur le dépôt (jamais `venv/`, `.env`, `__pycache__/`).

---

## 10. Feuille de route (ce qu'il reste à faire)

Ordre conseillé (le planning du cahier des charges prévoit 16 jours, indicatif) :

**Étape 0 — Base transversale (backend)**
1. Gestionnaire d'erreurs global dans `app.py` (réponses JSON propres pour 400, 401, 403, 404, 500) — F25.
2. Format de réponse commun (par exemple `{"ok": true, "data": ...}` / `{"ok": false, "error": ...}`).
3. Configuration de la session Flask (`SECRET_KEY`, cookies, durée).
4. `auth/decorators.py` : `get_current_user_id()`, `@login_required`, `@admin_required`.

**Étape 1 — Authentification (F01–F04, F24, RG01, RG02)**
- Inscription (nom, email, mot de passe haché, email unique via index Redis), connexion, déconnexion, profil `/api/me`, rôles joueur/admin. Prévoir la création d'un compte admin de démonstration.

**Étape 2 — Cœur Redis et classement (F11–F16, F20, F21, RG06–RG08, RG11, RG12)**
- Finaliser `submit_score()` : empêcher un score global négatif, empêcher la double validation (identifiant de partie unique, par exemple une clé `game:<id>` à usage unique ou un `SETNX`), tracer dans un historique, rester atomique (transaction ou Lua).
- Routes : classement paginé, rang du joueur (`ZREVRANK`), score global (`ZSCORE`), nombre de joueurs (`ZCARD`).

**Étape 3 — Les trois jeux (F05–F10, RG03)**
- Pour chacun : démarrage d'une partie côté serveur (identifiant de partie, horodatage), page de jeu, route `submit`, **calcul des points côté serveur uniquement**, appel à `submit_score()`.
- Routes prévues : `POST /games/click/submit`, `POST /games/typing/submit`, `POST /games/quiz/submit`.
- Équilibrer les barèmes pour que les trois jeux pèsent de façon cohérente.

**Étape 4 — Interface (section 9 du cahier des charges)**
- Accueil, inscription/connexion, tableau de bord joueur, pages des jeux (consignes, compte à rebours, résultat), page classement avec polling toutes les 2 s, responsive (ordinateur et mobile).

**Étape 5 — Administration (F17–F19, RG09, RG10)**
- Liste des joueurs, `POST /admin/adjust` (user_id, points, motif obligatoire), journalisation des ajustements, protégée par `@admin_required`.

**Étape 6 — Tests et données de démonstration (section 14)**
- Tests T01 à T12 : inscription, authentification, Click, Typing, Quiz, classement, incrémentation, décrémentation sans passer sous zéro, administration, synchronisation entre deux navigateurs, persistance après redémarrage, double soumission.
- Jeu de données de démonstration.

**Étape 7 — Déploiement**
- Flask sur Render (ou équivalent), Redis distant (Redis Cloud ou Upstash), variables d'environnement, persistance Redis activée si possible, HTTPS, tests depuis plusieurs appareils. Vérifier les limites des offres gratuites.

**Étape 8 — Livrables**
- Code source ; scripts/instructions de configuration Redis ; interface joueur et admin ; application déployée avec URL publique ; jeu de données de démo ; **rapport technique** (architecture, structures Redis, commandes utilisées) ; support de démonstration du classement.

---

## 11. Contrat d'API prévu (à compléter au fil du développement)

| Méthode | Route | Corps | Réponse | État |
|---|---|---|---|---|
| GET | `/health` | — | `{status, redis}` | fait |
| GET | `/auth/ping`, `/games/*/ping`, `/admin/ping` | — | `{module, status}` | fait (tests) |
| GET | `/api/leaderboard?limit=10` | — | `[{rank, player, score}]` | version de base faite |
| POST | `/auth/register` | nom, email, mot de passe | 201 + utilisateur | à faire |
| POST | `/auth/login` | email, mot de passe | 200 + session | à faire |
| GET | `/api/me` | — | profil + scores + rang | à faire |
| POST | `/games/click/submit` | clics, durée | points + score global | à faire |
| POST | `/games/typing/submit` | texte saisi, durée | points + score global | à faire |
| POST | `/games/quiz/submit` | réponses | points + score global | à faire |
| POST | `/admin/adjust` | user_id, points, motif | nouveau score | à faire |

Règle : le serveur calcule les points (RG03), jamais le navigateur.

---

## 12. Lancer le projet en local (Windows / PowerShell)

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # puis mettre une vraie SECRET_KEY
docker run -d --name triplay-redis -p 6379:6379 redis    # la 1re fois ; ensuite : docker start triplay-redis
flask --app app run --debug
```
Puis ouvrir `http://127.0.0.1:5000/health` : on doit voir `"redis": true`.

Contenu de `.env.example` :
```
SECRET_KEY=change-me
REDIS_URL=redis://localhost:6379/0
```
Générer une clé secrète : `python -c "import secrets; print(secrets.token_hex(32))"`.

---

## 13. Décisions et conventions à respecter

- Un blueprint par module ; `app.py` est le seul fichier qui enregistre les blueprints.
- Les jeux passent **toujours** par `services/scores.py` pour toucher aux scores.
- Les points sont calculés côté serveur (RG03). Valider toutes les entrées.
- Noms de clés Redis : `user:<id>`, `leaderboard:global`.
- Ne jamais pousser `.env`, `venv/` ni `__pycache__/`. Le nom du fichier de dépendances est bien `requirements.txt`.
- Python importe les dossiers comme packages grâce aux `__init__.py` ; `from .routes import bp` signifie « depuis le même dossier ».
- Points à finir dans le squelette : section 10, étapes 0 et 2.

## 14. Problèmes déjà rencontrés (pour ne pas les refaire)

- « Not Found » sur `/` : la racine n'avait pas de route au début ; ajoutée dans `app.py`.
- `ImportError: cannot import name 'bp'` : un fichier de blueprint était vide ou incomplet.
- Après `pip freeze > requirements.txt` sous PowerShell, le fichier peut être encodé en UTF-16 et faire échouer `pip install -r` : l'enregistrer en UTF-8 depuis VS Code.

---

## 15. Message de reprise à coller dans une nouvelle conversation

> Je continue mon projet TriPlay (Flask + Redis, plateforme de mini-jeux avec classement en temps réel, projet IAI-TOGO). Je le fais maintenant seul, avec l'agent IA Cline qui écrit le code : donne-moi des workflows et des prompts pour Cline plutôt que du code à copier, sauf si je te le demande. Le squelette Flask est fait et fonctionne en local. Le README joint contient tout le contexte, le modèle de données, les règles de gestion et la feuille de route. On en est à l'**étape 0 / étape 1** de la feuille de route (section 10). Dis-moi ce que je dois faire ensuite et comment le demander à Cline.
