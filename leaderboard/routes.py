"""Module CLASSEMENT — Sorted Set `leaderboard:global`. (F14-F16)"""
from flask import Blueprint, jsonify, request, session

from extensions import redis_client
from responses import error_response, success_response
from auth.decorators import login_required
from services.scores import LEADERBOARD_KEY

bp = Blueprint("leaderboard", __name__)


@bp.route("/api/leaderboard")
def get_leaderboard():
    """Classement paginé avec le nom des joueurs (jamais l'email)."""
    limit = min(request.args.get("limit", 10, type=int), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    try:
        rows = redis_client.zrevrange(LEADERBOARD_KEY, offset, offset + limit - 1, withscores=True)
    except Exception:
        return error_response("Redis indisponible", 503)
    data = []
    for i, (member, score) in enumerate(rows):
        user_id = member.replace("user:", "", 1)
        nom = redis_client.hget(f"user:{user_id}", "nom") or user_id
        data.append({
            "rank": offset + i + 1,
            "player": nom,
            "score": int(score),
        })
    return success_response(data)


@bp.route("/api/leaderboard/me")
@login_required
def get_my_rank():
    """Rang et score global du joueur connecté."""
    user_id = session.get("user_id")
    member = f"user:{user_id}"
    try:
        rank = redis_client.zrevrank(LEADERBOARD_KEY, member)
        score = redis_client.zscore(LEADERBOARD_KEY, member)
    except Exception:
        return error_response("Redis indisponible", 503)
    if rank is None:
        return error_response("Joueur non classé", 404)
    return success_response({"rank": rank + 1, "score": int(score or 0)})


@bp.route("/api/leaderboard/count")
def get_leaderboard_count():
    """Nombre de joueurs dans le classement."""
    try:
        count = redis_client.zcard(LEADERBOARD_KEY)
    except Exception:
        return error_response("Redis indisponible", 503)
    return success_response({"count": int(count)})
