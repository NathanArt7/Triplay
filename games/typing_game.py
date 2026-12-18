"""Typing Challenge (F07-F08, RG03).

GET  /games/typing/         page de jeu
POST /games/typing/start    choisit un texte, cree game_id et typing:<game_id> (120 s)
POST /games/typing/submit   valide la partie, calcule les points cote serveur
                            et appelle submit_score() (RG03).

Bareme : points = min(100, floor(mots_par_minute * precision * 2 + 0.5))
         (50 mots/min sans faute = 100 points)
"""
import math
import random
import secrets
import time

from flask import Blueprint, jsonify, request, render_template, session

from extensions import redis_client
from responses import error_response, success_response
from auth.decorators import login_required
from services.scores import submit_score

bp = Blueprint("typing_game", __name__, url_prefix="/games/typing")

PARTIE_PREFIX = "typing:"
PARTIE_TTL = 120          # secondes
DUREE_JEU = 60            # secondes
DUREE_MIN = 5             # secondes : en dessous, partie refusee
DUREE_MAX = 65            # secondes : marge reseau au-dela du chrono
TEXTE_MAX = 2000          # longueur maximale du texte recu
WPM_MAX = 300             # au-dela : saisie automatisee, partie refusee

TEXTES = [
    "Le soleil se levait doucement sur la ville et les rues commencaient a s'animer. "
    "Les boulangers sortaient leurs premiers pains, les enfants marchaient vers l'ecole "
    "et les commercants ouvraient leurs boutiques. Chacun avait sa routine, et pourtant "
    "chaque matin semblait un peu different du precedent, avec sa lumiere et ses odeurs.",

    "Apprendre a programmer demande de la patience et beaucoup de pratique. Au debut, "
    "les erreurs sont nombreuses et les messages du terminal paraissent incomprehensibles. "
    "Mais en lisant calmement chaque ligne et en testant des petites modifications, on "
    "finit par comprendre la logique et par prendre plaisir a resoudre les problemes.",

    "Le marche du samedi est un endroit vivant ou l'on trouve des fruits, des legumes, "
    "des epices et des tissus colores. Les vendeurs appellent les passants, comparent "
    "leurs prix et partagent les nouvelles du quartier. On y vient autant pour acheter "
    "que pour discuter avec les voisins et profiter de l'ambiance.",

    "Une bonne equipe ne se reconnait pas seulement a ses resultats. Elle se reconnait "
    "a la facon dont ses membres s'ecoutent, se repartissent le travail et s'entraident "
    "quand une difficulte apparait. Avec un objectif clair et du respect mutuel, meme "
    "un projet complique peut etre mene a bien dans les delais.",

    "Pendant la saison des pluies, le fleuve gonfle et change la couleur des champs. "
    "Les agriculteurs surveillent le ciel chaque jour et preparent la terre pour les "
    "prochaines semences. Cette periode demande de l'attention et de l'experience, "
    "car une seule averse mal prevue peut modifier tout le calendrier des travaux.",

    "La lecture est un voyage que l'on peut faire sans quitter sa chaise. Un roman "
    "nous emmene dans une autre epoque, un essai nous fait changer d'avis et un recit "
    "de voyage nous donne envie de partir. Il suffit parfois de quelques pages chaque "
    "soir pour decouvrir de nouveaux mondes et enrichir son vocabulaire.",

    "Dans un jeu video bien concu, chaque defi est un peu plus difficile que le "
    "precedent. Le joueur echoue, recommence, observe ses erreurs et ameliore sa "
    "technique. C'est cette progression reguliere qui donne envie de continuer, et "
    "la satisfaction de battre enfin son propre record vaut tous les efforts.",

    "Le football rassemble des millions de personnes autour d'un ballon et de quelques "
    "regles simples. Sur un terrain de quartier ou dans un grand stade, l'emotion est "
    "la meme quand un but est marque. Les supporters chantent, se serrent dans les "
    "bras et oublient pour un instant les soucis de la semaine.",
]


def _normaliser(texte):
    """Uniformise les apostrophes courbes que certains claviers produisent."""
    return texte.replace("\u2018", "'").replace("\u2019", "'")


@bp.route("/ping")
def ping():
    return jsonify(module="typing_game", status="ok")


@bp.route("/")
@login_required
def index():
    """Page de jeu Typing Challenge."""
    return render_template("typing.html")


@bp.route("/start", methods=["POST"])
@login_required
def start():
    """Cree une partie : texte choisi par le serveur et game_id a usage unique."""
    user_id = session["user_id"]
    game_id = secrets.token_urlsafe(16)
    texte = random.choice(TEXTES)
    member = f"{PARTIE_PREFIX}{game_id}"
    redis_client.hset(member, mapping={
        "user_id": str(user_id),
        "texte": texte,
        "start_time": time.time(),
        "status": "active",
    })
    redis_client.expire(member, PARTIE_TTL)
    return success_response({"game_id": game_id, "texte": texte})


@bp.route("/submit", methods=["POST"])
@login_required
def submit():
    """Valide une partie, calcule les points et appelle submit_score()."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("Corps JSON invalide", 400)

    game_id = data.get("game_id")
    texte = data.get("texte")

    if not isinstance(game_id, str) or game_id == "":
        return error_response("game_id requis", 400)
    if not isinstance(texte, str):
        return error_response("texte doit etre une chaine de caracteres", 400)
    if len(texte) > TEXTE_MAX:
        return error_response("texte trop long", 400)

    member = f"{PARTIE_PREFIX}{game_id}"
    partie = redis_client.hgetall(member)
    if not partie:
        return error_response("Partie introuvable", 404)

    if partie.get("user_id") != str(session["user_id"]):
        return error_response("Cette partie ne vous appartient pas", 403)

    if partie.get("status") == "consumed":
        return error_response("Cette partie a deja ete validee", 409)

    # Duree mesuree uniquement par le serveur
    duree = time.time() - float(partie.get("start_time", 0))
    if duree < DUREE_MIN:
        return error_response(f"Partie trop courte ({int(duree)}s, {DUREE_MIN}s minimum)", 400)
    if duree > DUREE_MAX:
        return error_response(f"Partie trop longue ({int(duree)}s, {DUREE_MAX}s maximum)", 400)

    # Comparaison caractere par caractere avec le texte d'origine
    original = partie.get("texte", "")
    saisi = _normaliser(texte)[:len(original)]
    nb_saisis = len(saisi)
    nb_justes = sum(1 for a, b in zip(saisi, original) if a == b)

    precision = (nb_justes / nb_saisis) if nb_saisis else 0.0
    minutes = min(duree, DUREE_JEU) / 60
    wpm = (nb_justes / 5) / minutes

    if wpm > WPM_MAX:
        return error_response("Vitesse de saisie invalide", 400)

    points = math.floor(wpm * precision * 2 + 0.5) if nb_saisis else 0
    points = max(0, min(100, points))

    try:
        result = submit_score(session["user_id"], "typing", points, game_id)
    except ValueError as e:
        if str(e) == "Déjà utilisé":
            return error_response("Cette partie a deja ete validee", 409)
        return error_response(str(e), 400)

    redis_client.hset(member, "status", "consumed")

    return success_response({
        "points": points,
        "wpm": round(wpm, 1),
        "precision": round(precision * 100, 1),
        "new_global": result["new_global"],
    })