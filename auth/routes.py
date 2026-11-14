"""Module AUTHENTIFICATION — inscription, connexion, profils, rôles.
TODO : F01-F04, F24 (hachage des mots de passe, session, rôles joueur/admin).
"""
from flask import Blueprint, jsonify

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.route("/ping")
def ping():
    return jsonify(module="auth", status="ok")
