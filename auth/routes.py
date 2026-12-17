"""Module AUTHENTIFICATION — inscription, connexion, déconnexion, profil (F01-F04, F24, RG01, RG02)."""
from flask import Blueprint, jsonify, request, session

from extensions import redis_client
from responses import error_response, success_response

bp = Blueprint("auth", __name__, url_prefix="/auth")

EMAIL_INDEX_KEY = "email:{}"
NEXT_USER_ID_KEY = "next_user_id"
USER_KEY = "user:{}"
LEADERBOARD_KEY = "leaderboard:global"
GENERIC_AUTH_ERROR = "Identifiants invalides"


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
    data = request.get_json(silent=True) or {}
    nom = (data.get("nom") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("mot_de_passe") or ""

    if not nom or not email or not password:
        return error_response("Champs requis : nom, email, mot_de_passe", 400)

    # Réservation atomique de l'email (SET NX) avec un placeholder
    reserved = redis_client.set(EMAIL_INDEX_KEY.format(email), "", nx=True)
    if not reserved:
        return error_response("Email déjà utilisé", 400)

    user_id = redis_client.incr(NEXT_USER_ID_KEY)
    # On enregistre le véritable user_id dans l'index email
    redis_client.set(EMAIL_INDEX_KEY.format(email), user_id)
    member = USER_KEY.format(user_id)
    from werkzeug.security import generate_password_hash
    password_hash = generate_password_hash(password)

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

    return success_response(_user_public_data(user_id, {
        "nom": nom, "email": email, "role": "joueur",
        "click_score": 0, "typing_score": 0, "quiz_score": 0, "admin_adjust": 0,
    }), 201)


@bp.route("/login", methods=["POST"])
def login():
    """Connecte un utilisateur. Même message d'erreur pour email inconnu et mot de passe faux."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("mot_de_passe") or ""

    if not email or not password:
        return error_response(GENERIC_AUTH_ERROR, 401)

    user_id = redis_client.get(EMAIL_INDEX_KEY.format(email))
    if not user_id:
        return error_response(GENERIC_AUTH_ERROR, 401)

    raw_user = redis_client.hgetall(USER_KEY.format(user_id))
    if not raw_user:
        return error_response(GENERIC_AUTH_ERROR, 401)

    from werkzeug.security import check_password_hash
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
