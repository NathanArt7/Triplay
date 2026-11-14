"""Typing Challenge. TODO : F07-F08."""
from flask import Blueprint, jsonify

bp = Blueprint("typing_game", __name__, url_prefix="/games/typing")


@bp.route("/ping")
def ping():
    return jsonify(module="typing", status="ok")
