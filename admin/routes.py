"""Espace ADMIN. TODO : F17-F19 (réservé au rôle admin, motif obligatoire)."""
from flask import Blueprint, jsonify

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/ping")
def ping():
    return jsonify(module="admin", status="ok")
