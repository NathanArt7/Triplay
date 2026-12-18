"""Click Challenge — Test de CPS (F05-F06, RG03).

GET  /games/click/          page de jeu (zone fixe, chrono 30 s au premier clic, résultat)
POST /games/click/start     crée un game_id et enregistre play:<game_id> (120 s)
POST /games/click/submit    valide une partie (>= 29 s, joueur proprietaire)
                            et appelle submit_score() (RG03).
"""
import math
import secrets
import time

from flask import Blueprint, jsonify, request, render_template, session

from extensions import redis_client
from responses import error_response, success_response
from auth.decorators import login_required
from services.scores import submit_score

bp = Blueprint("click", __name__, url_prefix="/games/click")

PARTIE_PREFIX = "play:"
PARTIE_TTL = 120  # secondes
DUREE_MIN = 29  # secondes (marge réseau, le client vise 30 s)
CLICS_MAX = 600


@bp.route("/ping")
def ping():
    return jsonify(module="click", status="ok")


@bp.route("/")
@login_required
def index():
    """Page de jeu Click Challenge (test de CPS)."""
    return render_template("click.html")


@bp.route("/start", methods=["POST"])
@login_required
def start():
    """Crée une partie et renvoie un game_id à usage unique."""
    user_id = session["user_id"]
    game_id = secrets.token_urlsafe(16)
    member = f"{PARTIE_PREFIX}{game_id}"
    redis_client.hset(member, mapping={
        "user_id": str(user_id),
        "start_time": time.time(),
        "status": "active",
    })
    redis_client.expire(member, PARTIE_TTL)
    return success_response({"game_id": game_id})


@bp.route("/submit", methods=["POST"])
@login_required
def submit():
    """Valide une partie, calcule les points CPS et appelle submit_score()."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("Corps JSON invalide", 400)

    game_id = data.get("game_id")
    clics = data.get("clics")

    if not isinstance(game_id, str) or game_id == "":
        return error_response("game_id requis", 400)

    if isinstance(clics, bool) or not isinstance(clics, int):
        return error_response("clics doit être un entier entre 0 et 600", 400)
    if clics < 0 or clics > CLICS_MAX:
        return error_response("clics doit être un entier entre 0 et 600", 400)

    member = f"{PARTIE_PREFIX}{game_id}"
    partie = redis_client.hgetall(member)
    if not partie:
        return error_response("Partie introuvable", 404)

    # Protection : la partie appartient au joueur connecté
    if partie.get("user_id") != str(session["user_id"]):
        return error_response("Cette partie ne vous appartient pas", 403)

    # Mesure de la durée côté serveur uniquement
    start_time = float(partie.get("start_time", 0))
    duration = time.time() - start_time
    if duration < DUREE_MIN:
        return error_response(f"Partie trop courte ({int(duration)}s, {DUREE_MIN}s minimum)", 400)
    if duration > 35:
        return error_response(f"Partie trop longue ({int(duration)}s, 35s maximum)", 400)

    # Calcul des points CPS : points = min(100, floor(clics / 3 + 0.5))
    points = min(100, math.floor(clics / 3 + 0.5))

    try:
        result = submit_score(session["user_id"], "click", points, game_id)
    except ValueError as e:
        if str(e) == "Déjà utilisé":
            return error_response("Cette partie a déjà été validée", 409)
        return error_response(str(e), 400)

    # Marquer la partie comme consommée
    redis_client.hset(member, "status", "consumed")

    return success_response({
        "points": points,
        "new_global": result["new_global"],
        "applied": result["applied"],
    })