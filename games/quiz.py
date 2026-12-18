"""Quiz Challenge (F09-F10, RG03).

GET  /games/quiz/         page de jeu
POST /games/quiz/start    tire 10 questions au hasard, melange les propositions,
                          memorise les bonnes reponses cote serveur (jamais envoyees)
POST /games/quiz/submit   corrige la partie, calcule les points et appelle submit_score()

Bareme : +10 par bonne reponse, -5 par mauvaise, 0 si sans reponse,
         total par partie borne entre 0 et 100.
"""
import json
import random
import secrets
import time

from flask import Blueprint, jsonify, request, render_template, session

from extensions import redis_client
from responses import error_response, success_response
from auth.decorators import login_required
from services.scores import submit_score

bp = Blueprint("quiz", __name__, url_prefix="/games/quiz")

PARTIE_PREFIX = "quiz:"
PARTIE_TTL = 900          # secondes
NB_QUESTIONS = 10
DUREE_MIN = 10            # secondes : en dessous, partie refusee
DUREE_MAX = 660           # secondes : le client s'arrete a 600 s
POINTS_BONNE = 10
POINTS_MAUVAISE = -5

# (question, bonne reponse, [3 mauvaises reponses])
BANQUE = [
    ("Quelle est la capitale de l'Australie ?", "Canberra", ["Sydney", "Melbourne", "Perth"]),
    ("Quel est le plus long fleuve d'Afrique ?", "Le Nil", ["Le Congo", "Le Niger", "Le Zambèze"]),
    ("Quelle est la capitale du Togo ?", "Lomé", ["Kara", "Sokodé", "Atakpamé"]),
    ("Quel est le plus grand océan du monde ?", "L'océan Pacifique", ["L'océan Atlantique", "L'océan Indien", "L'océan Arctique"]),
    ("Quel est le pays le plus peuplé d'Afrique ?", "Le Nigeria", ["L'Éthiopie", "L'Égypte", "L'Afrique du Sud"]),
    ("Quelle est la plus haute montagne du monde ?", "L'Everest", ["Le K2", "Le Kilimandjaro", "Le mont Blanc"]),
    ("Quel est le plus grand désert chaud du monde ?", "Le Sahara", ["Le Gobi", "Le Kalahari", "Le Namib"]),
    ("Quelle est la capitale du Japon ?", "Tokyo", ["Kyoto", "Osaka", "Séoul"]),
    ("Quelle est la capitale du Brésil ?", "Brasilia", ["Rio de Janeiro", "São Paulo", "Salvador"]),
    ("Quel pays est situé à l'est du Togo ?", "Le Bénin", ["Le Ghana", "Le Burkina Faso", "Le Niger"]),
    ("Quelle planète est la plus proche du Soleil ?", "Mercure", ["Vénus", "Mars", "La Terre"]),
    ("Quelle est la formule chimique de l'eau ?", "H2O", ["CO2", "O2", "NaCl"]),
    ("Combien d'os compte le corps d'un adulte ?", "206", ["106", "256", "306"]),
    ("Quel gaz les plantes absorbent-elles pour la photosynthèse ?", "Le dioxyde de carbone", ["L'oxygène", "L'azote", "L'hydrogène"]),
    ("Quel est le plus grand organe du corps humain ?", "La peau", ["Le foie", "Le cœur", "Le poumon"]),
    ("Quelle planète est surnommée la planète rouge ?", "Mars", ["Jupiter", "Saturne", "Vénus"]),
    ("Quelle est approximativement la vitesse de la lumière ?", "300 000 km/s", ["30 000 km/s", "3 000 km/s", "3 000 000 km/s"]),
    ("Quel est l'animal terrestre le plus rapide ?", "Le guépard", ["Le lion", "L'antilope", "L'autruche"]),
    ("Combien de côtés possède un hexagone ?", "6", ["5", "7", "8"]),
    ("Quelle est la racine carrée de 144 ?", "12", ["11", "14", "16"]),
    ("Qui fut le premier président du Togo indépendant ?", "Sylvanus Olympio", ["Gnassingbé Eyadéma", "Nicolas Grunitzky", "Kléber Dadjo"]),
    ("En quelle année le Togo est-il devenu indépendant ?", "1960", ["1957", "1963", "1975"]),
    ("En quelle année a eu lieu la Révolution française ?", "1789", ["1769", "1799", "1815"]),
    ("Qui a été le premier homme à marcher sur la Lune ?", "Neil Armstrong", ["Buzz Aldrin", "Youri Gagarine", "John Glenn"]),
    ("En quelle année a commencé la Première Guerre mondiale ?", "1914", ["1905", "1918", "1939"]),
    ("Dans quel pays se trouvent les pyramides de Gizeh ?", "L'Égypte", ["Le Mexique", "Le Soudan", "Le Pérou"]),
    ("Qui a peint la Joconde ?", "Léonard de Vinci", ["Michel-Ange", "Raphaël", "Pablo Picasso"]),
    ("En quelle année s'est terminée la Seconde Guerre mondiale ?", "1945", ["1943", "1944", "1946"]),
    ("Qui a été le premier homme dans l'espace ?", "Youri Gagarine", ["Neil Armstrong", "Alan Shepard", "Buzz Aldrin"]),
    ("Nelson Mandela a été président de quel pays ?", "L'Afrique du Sud", ["Le Zimbabwe", "Le Kenya", "La Namibie"]),
    ("Combien de joueurs une équipe de football aligne-t-elle sur le terrain ?", "11", ["9", "10", "12"]),
    ("Quel pays a organisé la Coupe du monde de football en 2022 ?", "Le Qatar", ["La Russie", "Le Brésil", "L'Allemagne"]),
    ("Combien de couleurs compte l'arc-en-ciel ?", "7", ["5", "6", "8"]),
    ("Qui a écrit « Les Misérables » ?", "Victor Hugo", ["Émile Zola", "Molière", "Alexandre Dumas"]),
    ("Quelle langue compte le plus de locuteurs natifs dans le monde ?", "Le mandarin", ["L'anglais", "L'espagnol", "L'hindi"]),
    ("Quel instrument de musique possède 88 touches ?", "Le piano", ["L'orgue", "L'accordéon", "La harpe"]),
    ("Quelle est la monnaie du Japon ?", "Le yen", ["Le won", "Le yuan", "Le dollar"]),
    ("Qui a écrit « Roméo et Juliette » ?", "William Shakespeare", ["Charles Dickens", "Oscar Wilde", "Molière"]),
    ("Combien de joueurs une équipe de basket aligne-t-elle sur le terrain ?", "5", ["4", "6", "7"]),
    ("Quelle monnaie est utilisée au Togo ?", "Le franc CFA", ["Le cedi", "Le naira", "Le dirham"]),
]


@bp.route("/ping")
def ping():
    return jsonify(module="quiz", status="ok")


@bp.route("/")
@login_required
def index():
    """Page de jeu Quiz Challenge."""
    return render_template("quiz.html")


@bp.route("/start", methods=["POST"])
@login_required
def start():
    """Tire les questions, melange les propositions et garde les solutions cote serveur."""
    user_id = session["user_id"]
    game_id = secrets.token_urlsafe(16)

    questions = []
    bonnes = []
    for question, bonne, mauvaises in random.sample(BANQUE, NB_QUESTIONS):
        choix = [bonne] + list(mauvaises)
        random.shuffle(choix)
        bonnes.append(choix.index(bonne))
        questions.append({"question": question, "choix": choix})

    member = f"{PARTIE_PREFIX}{game_id}"
    redis_client.hset(member, mapping={
        "user_id": str(user_id),
        "start_time": time.time(),
        "bonnes": json.dumps(bonnes),
        "status": "active",
    })
    redis_client.expire(member, PARTIE_TTL)

    # Les bonnes reponses ne sont JAMAIS envoyees au navigateur (RG03)
    return success_response({"game_id": game_id, "questions": questions})


@bp.route("/submit", methods=["POST"])
@login_required
def submit():
    """Corrige la partie, calcule les points et appelle submit_score()."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("Corps JSON invalide", 400)

    game_id = data.get("game_id")
    reponses = data.get("reponses")

    if not isinstance(game_id, str) or game_id == "":
        return error_response("game_id requis", 400)
    if not isinstance(reponses, list) or len(reponses) != NB_QUESTIONS:
        return error_response(f"reponses doit contenir {NB_QUESTIONS} elements", 400)
    for r in reponses:
        if r is None:
            continue
        if isinstance(r, bool) or not isinstance(r, int) or r < 0 or r > 3:
            return error_response("Chaque reponse doit etre null ou un entier de 0 a 3", 400)

    member = f"{PARTIE_PREFIX}{game_id}"
    partie = redis_client.hgetall(member)
    if not partie:
        return error_response("Partie introuvable", 404)

    if partie.get("user_id") != str(session["user_id"]):
        return error_response("Cette partie ne vous appartient pas", 403)

    if partie.get("status") == "consumed":
        return error_response("Cette partie a deja ete validee", 409)

    duree = time.time() - float(partie.get("start_time", 0))
    if duree < DUREE_MIN:
        return error_response(f"Partie trop courte ({int(duree)}s, {DUREE_MIN}s minimum)", 400)
    if duree > DUREE_MAX:
        return error_response(f"Partie trop longue ({int(duree)}s, {DUREE_MAX}s maximum)", 400)

    try:
        bonnes = json.loads(partie.get("bonnes", "[]"))
    except ValueError:
        return error_response("Partie corrompue", 500)

    nb_bonnes = 0
    nb_mauvaises = 0
    for donnee, attendue in zip(reponses, bonnes):
        if donnee is None:
            continue
        if donnee == attendue:
            nb_bonnes += 1
        else:
            nb_mauvaises += 1
    sans_reponse = NB_QUESTIONS - nb_bonnes - nb_mauvaises

    total = nb_bonnes * POINTS_BONNE + nb_mauvaises * POINTS_MAUVAISE
    points = max(0, min(100, total))

    try:
        result = submit_score(session["user_id"], "quiz", points, game_id)
    except ValueError as e:
        if str(e) == "Déjà utilisé":
            return error_response("Cette partie a deja ete validee", 409)
        return error_response(str(e), 400)

    redis_client.hset(member, "status", "consumed")

    return success_response({
        "points": points,
        "bonnes": nb_bonnes,
        "mauvaises": nb_mauvaises,
        "sans_reponse": sans_reponse,
        "corrections": bonnes,   # revelees seulement apres la validation
        "new_global": result["new_global"],
    })