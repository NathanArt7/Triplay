"""Click Challenge. TODO : F05-F06."""
from flask import Blueprint, jsonify

bp = Blueprint("click", __name__, url_prefix="/games/click")


@bp.route("/ping")
def ping():
    return jsonify(module="click", status="ok")