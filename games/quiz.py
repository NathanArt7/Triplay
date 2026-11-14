"""Quiz Challenge. TODO : F09-F10."""
from flask import Blueprint, jsonify

bp = Blueprint("quiz", __name__, url_prefix="/games/quiz")


@bp.route("/ping")
def ping():
    return jsonify(module="quiz", status="ok")
