"""Module AUTHENTIFICATION — inscription, connexion, déconnexion, profil (F01-F04, F24, RG01, RG02)."""
import re

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import redis_client
from responses import error_response, success_response
from services.scores import LEADERBOARD_KEY

bp = Blueprint("auth", __name__, url_prefix="/auth")

EMAIL_INDEX_KEY = "email:{}"
NEXT_USER_ID_KEY = "next_user_id"
USER_KEY = "user:{}"
GENERIC_AUTH_ERROR = "Identifiants invalides"

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _user_public_data(user_id, raw_user):
    """Retourne les données publiques d'un utilisateur (sans password_hash)."""
    return {
        "id": int(user_id),
        "nom": raw_user.get("nom"),
        "email": raw_user.get("email"),
        "role": raw_user.get("role"),
        "click_score": int(raw_user.get("click_score", 0)),
        "typing_score": int(raw_user.get("typing_score", 0)),
        "quiz_score": int(raw_user.get("quiz_score", 0)),
        "admin_adjust": int(raw_user.get("admin_adjust", 0)),
    }


@bp.route("/ping")
def ping():
    return jsonify(module="auth", status="ok")


@bp.route("/register", methods=["POST"])
def register():
    """Crée un compte joueur. Rôle imposé par le serveur : 'joueur'."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("Corps JSON invalide", 400)

    nom = data.get("nom")
    email = data.get("email")
    password = data.get("mot_de_passe")

    if not isinstance(nom, str) or not isinstance(email, str) or not isinstance(password, str):
        return error_response("Champs requis : nom, email, mot_de_passe (chaînes)", 400)

    nom = nom.strip()
    email = email.strip().lower()

    if len(nom) < 2 or len(nom) > 30:
        return error_response("Le nom doit contenir entre 2 et 30 caractères", 400)

    if len(email) > 254 or not EMAIL_REGEX.match(email):
        return error_response("Email invalide", 400)

    if len(password) < 8 or len(password) > 128:
        return error_response("Le mot de passe doit contenir entre 8 et 128 caractères", 400)

    # Calcul du hash AVANT la réservation email
    password_hash = generate_password_hash(password)

    # Réservation atomique de l'email (SET NX)
    reserved = redis_client.set(EMAIL_INDEX_KEY.format(email), "", nx=True)
    if not reserved:
        return error_response("Email déjà utilisé", 409)

    try:
        user_id = redis_client.incr(NEXT_USER_ID_KEY)
        redis_client.set(EMAIL_INDEX_KEY.format(email), user_id)
        member = USER_KEY.format(user_id)

        pipe = redis_client.pipeline(transaction=True)
        pipe.hset(member, mapping={
            "id": str(user_id),
            "nom": nom,
            "email": email,
            "password_hash": password_hash,
            "click_score": 0,
            "typing_score": 0,
            "quiz_score": 0,
            "admin_adjust": 0,
            "role": "joueur",  # imposé par le serveur
        })
        pipe.zadd(LEADERBOARD_KEY, {member: 0})
        pipe.execute()
    except Exception:
        # Nettoyage : supprimer la réservation email si la création échoue
        redis_client.delete(EMAIL_INDEX_KEY.format(email))
        return error_response("Erreur lors de la création du compte", 500)

    return success_response(_user_public_data(user_id, {
        "nom": nom, "email": email, "role": "joueur",
        "click_score": 0, "typing_score": 0, "quiz_score": 0, "admin_adjust": 0,
    }), 201)


@bp.route("/login", methods=["POST"])
def login():
    """Connecte un utilisateur. Même message d'erreur pour email inconnu et mot de passe faux."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("Corps JSON invalide", 400)

    email = data.get("email")
    password = data.get("mot_de_passe")

    if not isinstance(email, str) or not isinstance(password, str):
        return error_response("Champs requis : email, mot_de_passe (chaînes)", 400)

    email = email.strip().lower()

    if len(email) > 254 or not EMAIL_REGEX.match(email):
        return error_response(GENERIC_AUTH_ERROR, 401)

    if len(password) < 8 or len(password) > 128:
        return error_response(GENERIC_AUTH_ERROR, 401)

    user_id = redis_client.get(EMAIL_INDEX_KEY.format(email))
    if not user_id:
        return error_response(GENERIC_AUTH_ERROR, 401)

    raw_user = redis_client.hgetall(USER_KEY.format(user_id))
    if not raw_user:
        return error_response(GENERIC_AUTH_ERROR, 401)

    if not check_password_hash(raw_user.get("password_hash", ""), password):
        return error_response(GENERIC_AUTH_ERROR, 401)

    # Protection contre la fixation de session : vide la session avant de connecter
    session.clear()
    session["user_id"] = int(user_id)
    session.permanent = True  # applique PERMANENT_SESSION_LIFETIME (2 h)

    return success_response(_user_public_data(user_id, raw_user))


@bp.route("/logout", methods=["POST"])
def logout():
    """Déconnecte l'utilisateur courant."""
    session.clear()
    return success_response({"message": "Déconnecté"})
