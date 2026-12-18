"""Module ADMINISTRATION (F18 et suivantes).

GET  /admin/          page d'administration (administrateur uniquement)
GET  /admin/users     liste paginee des joueurs (recherche par nom ou email)
POST /admin/adjust    ajoute ou retire des points a un joueur, motif obligatoire
GET  /admin/history   historique des ajustements (les plus recents d'abord)

Regle : score global = click_score + typing_score + quiz_score + admin_adjust
        et le score global ne descend jamais sous 0.
L'ajustement est donc borne : si on retire plus de points que le joueur n'en a,
seul le montant reellement applique est ajoute a admin_adjust.
"""
from flask import Blueprint, jsonify, request, render_template, session

from extensions import redis_client
from responses import error_response, success_response
from auth.decorators import admin_required
from services.scores import LEADERBOARD_KEY

bp = Blueprint("admin", __name__, url_prefix="/admin")

ADMIN_HISTORY_KEY = "history:admin"
POINTS_MAX = 10000        # ajustement maximal par operation (en valeur absolue)
MOTIF_MIN = 3
MOTIF_MAX = 200
LISTE_MAX = 100           # joueurs par page, au maximum
HISTORIQUE_MAX = 200

CHAMPS_JOUEUR = ["nom", "email", "role", "click_score", "typing_score",
                 "quiz_score", "admin_adjust"]

LUA_ADJUST = """
local user_key = "user:" .. ARGV[1]
local points = tonumber(ARGV[2])

if redis.call("EXISTS", user_key) == 0 then
    return "Joueur inexistant"
end

local current_global = tonumber(redis.call("ZSCORE", KEYS[1], user_key) or "0")
local current_adjust = tonumber(redis.call("HGET", user_key, "admin_adjust") or "0")

-- Le score global ne descend jamais sous 0
local new_global = current_global + points
if new_global < 0 then
    new_global = 0
end

local applied = new_global - current_global
if applied == 0 then
    return "Aucun changement possible (le score est deja a 0)"
end

local new_adjust = current_adjust + applied

redis.call("HSET", user_key, "admin_adjust", tostring(new_adjust))
redis.call("ZADD", KEYS[1], new_global, user_key)
redis.call("XADD", KEYS[2], "*",
    "admin_id", ARGV[3],
    "user_id", ARGV[1],
    "points", ARGV[2],
    "applied", tostring(applied),
    "motif", ARGV[4],
    "new_global", tostring(new_global))

return {applied, new_adjust, new_global}
"""


def _entier(valeur):
    """Vrai entier JSON (les booleens et les chaines sont refuses)."""
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def _int_param(nom, defaut, minimum, maximum):
    brut = request.args.get(nom)
    if brut is None:
        return defaut
    try:
        valeur = int(brut)
    except ValueError:
        return defaut
    return max(minimum, min(maximum, valeur))


def _entier_sur(valeur, defaut=0):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return defaut


@bp.route("/ping")
def ping():
    return jsonify(module="admin", status="ok")


@bp.route("/")
@admin_required
def index():
    """Page d'administration."""
    return render_template("admin.html")


@bp.route("/users")
@admin_required
def users():
    """Liste des joueurs classes par score, avec recherche et pagination."""
    q = (request.args.get("q") or "").strip().lower()
    limit = _int_param("limit", 20, 1, LISTE_MAX)
    offset = _int_param("offset", 0, 0, 1000000)

    try:
        membres = redis_client.zrevrange(LEADERBOARD_KEY, 0, -1, withscores=True)
        pipe = redis_client.pipeline(transaction=False)
        for membre, _ in membres:
            pipe.hmget(membre, CHAMPS_JOUEUR)
        fiches = pipe.execute()
    except Exception:
        return error_response("Redis indisponible", 503)

    joueurs = []
    for rang, ((membre, score), fiche) in enumerate(zip(membres, fiches), start=1):
        valeurs = dict(zip(CHAMPS_JOUEUR, fiche))
        if valeurs.get("nom") is None:
            continue  # entree orpheline dans le classement
        if q and q not in (valeurs["nom"] or "").lower() and q not in (valeurs["email"] or "").lower():
            continue
        joueurs.append({
            "id": _entier_sur(membre.split(":", 1)[1]),
            "rang": rang,
            "nom": valeurs["nom"],
            "email": valeurs["email"],
            "role": valeurs["role"],
            "click_score": _entier_sur(valeurs["click_score"]),
            "typing_score": _entier_sur(valeurs["typing_score"]),
            "quiz_score": _entier_sur(valeurs["quiz_score"]),
            "admin_adjust": _entier_sur(valeurs["admin_adjust"]),
            "score_global": int(score),
        })

    return success_response({
        "total": len(joueurs),
        "joueurs": joueurs[offset:offset + limit],
    })


@bp.route("/adjust", methods=["POST"])
@admin_required
def adjust():
    """Ajoute ou retire des points a un joueur. Le motif est obligatoire."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("Corps JSON invalide", 400)

    user_id = data.get("user_id")
    points = data.get("points")
    motif = data.get("motif")

    if not _entier(user_id) or user_id < 1:
        return error_response("user_id doit etre un entier positif", 400)
    if not _entier(points) or points == 0 or abs(points) > POINTS_MAX:
        return error_response(f"points doit etre un entier non nul (maximum {POINTS_MAX} en valeur absolue)", 400)
    if not isinstance(motif, str):
        return error_response("motif obligatoire", 400)
    motif = motif.strip()
    if len(motif) < MOTIF_MIN or len(motif) > MOTIF_MAX:
        return error_response(f"Le motif doit contenir entre {MOTIF_MIN} et {MOTIF_MAX} caracteres", 400)
    if any(ord(c) < 32 for c in motif):
        return error_response("Le motif contient des caracteres invalides", 400)

    admin_id = session["user_id"]
    if user_id == admin_id:
        return error_response("Vous ne pouvez pas ajuster votre propre score", 403)

    try:
        resultat = redis_client.eval(
            LUA_ADJUST, 2, LEADERBOARD_KEY, ADMIN_HISTORY_KEY,
            str(user_id), str(points), str(admin_id), motif,
        )
    except Exception:
        return error_response("Redis indisponible", 503)

    if isinstance(resultat, str):
        return error_response(resultat, 404 if "inexistant" in resultat else 400)

    applique, nouvel_ajustement, nouveau_global = resultat
    return success_response({
        "user_id": user_id,
        "demande": points,
        "applique": int(applique),
        "admin_adjust": int(nouvel_ajustement),
        "new_global": int(nouveau_global),
    })


@bp.route("/history")
@admin_required
def history():
    """Historique des ajustements, les plus recents d'abord."""
    limit = _int_param("limit", 50, 1, HISTORIQUE_MAX)
    try:
        entrees = redis_client.xrevrange(ADMIN_HISTORY_KEY, count=limit)
        ids = set()
        for _, champs in entrees:
            ids.add(champs.get("admin_id"))
            ids.add(champs.get("user_id"))
        ids.discard(None)
        ids = list(ids)
        pipe = redis_client.pipeline(transaction=False)
        for i in ids:
            pipe.hget(f"user:{i}", "nom")
        noms = dict(zip(ids, pipe.execute()))
    except Exception:
        return error_response("Redis indisponible", 503)

    lignes = []
    for entree_id, champs in entrees:
        admin_id = champs.get("admin_id")
        user_id = champs.get("user_id")
        lignes.append({
            "date_ms": _entier_sur(entree_id.split("-", 1)[0]),
            "admin": noms.get(admin_id) or f"Compte n°{admin_id}",
            "joueur": noms.get(user_id) or f"Compte n°{user_id}",
            "joueur_id": _entier_sur(user_id),
            "demande": _entier_sur(champs.get("points")),
            "applique": _entier_sur(champs.get("applied")),
            "motif": champs.get("motif", ""),
            "new_global": _entier_sur(champs.get("new_global")),
        })
    return success_response(lignes)