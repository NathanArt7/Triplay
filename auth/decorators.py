"""Décorateurs d'authentification et d'autorisation pour TriPlay.

- get_current_user_id() : identifiant utilisateur depuis la session Flask.
- login_required : renvoie 401 JSON si l'utilisateur n'est pas connecté.
- admin_required : renvoie 401 si non connecté, 403 si le rôle (lu dans Redis
  à chaque requête) n'est pas "administrateur".
"""
from functools import wraps

from flask import session

from extensions import redis_client
from responses import error_response


def get_current_user_id():
    """Retourne l'id utilisateur stocké en session, ou None."""
    return session.get("user_id")


def _get_user_role(user_id):
    """Lit le champ `role` du hash Redis `user:<id>` à chaque requête.

    Retourne None si l'utilisateur n'existe pas ou si Redis est indisponible.
    Le rôle n'est JAMAIS mis en cache en session (relé à chaque requête).
    """
    try:
        return redis_client.hget(f"user:{user_id}", "role")
    except Exception:
        return None


def login_required(f):
    """Décorateur : exige un utilisateur connecté (sinon 401 JSON)."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if get_current_user_id() is None:
            return error_response("Non authentifié", 401)
        return f(*args, **kwargs)

    return decorated


def admin_required(f):
    """Décorateur : exige un utilisateur connecté ET rôle administrateur.

    - 401 si non connecté.
    - 403 si le rôle lu dans Redis n'est pas "administrateur".
    - 503 si Redis est indisponible lors de la lecture du rôle.
    """

    @wraps(f)
    def decorated(*args, **kwargs):
        user_id = get_current_user_id()
        if user_id is None:
            return error_response("Non authentifié", 401)
        role = _get_user_role(user_id)
        if role is None:
            return error_response("Service indisponible", 503)
        if role != "administrateur":
            return error_response("Accès réservé aux administrateurs", 403)
        return f(*args, **kwargs)

    return decorated