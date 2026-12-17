"""Module CLASSEMENT — Sorted Set `leaderboard:global`. TODO : F14-F16."""
from flask import Blueprint, jsonify, request

from extensions import redis_client
from responses import error_response, success_response
from services.scores import LEADERBOARD_KEY

bp = Blueprint("leaderboard", __name__)


@bp.route("/api/leaderboard")
def get_leaderboard():
    limit = min(request.args.get("limit", 10, type=int), 100)
    try:
        rows = redis_client.zrevrange(LEADERBOARD_KEY, 0, limit - 1, withscores=True)
    except Exception:
        return error_response("Redis indisponible", 503)
    return success_response([
        {"rank": i + 1, "player": member, "score": int(score)}
        for i, (member, score) in enumerate(rows)
    ])
