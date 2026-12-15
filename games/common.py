"""Utilitaires communs aux mini-jeux du Membre 4 (auth session, erreurs, scores)."""
from __future__ import annotations

from typing import Any, Optional

from flask import current_app, jsonify, request, session
import redis

import extensions
from games.models import GameError
from games.store import get_player_scores_snapshot
from services.scores import submit_score


def get_current_user_id() -> Optional[str]:
    """Récupère l'identifiant du joueur authentifié depuis la session Flask (RG02).

    Compatible avec plusieurs formats de session possibles du Membre 2 :
      - session["user_id"]
      - session["user"]["id"]

    En mode développement local autonome (`run_typing_quiz_dev.py`),
    `DEV_AUTO_USER_ID` peut fournir un joueur de test par défaut.
    """
    uid = session.get("user_id")
    if uid is not None and str(uid).strip():
        return str(uid).strip()

    user_obj = session.get("user")
    if isinstance(user_obj, dict) and user_obj.get("id") is not None:
        return str(user_obj["id"]).strip()

    dev_uid = current_app.config.get("DEV_AUTO_USER_ID")
    if dev_uid is not None and str(dev_uid).strip():
        return str(dev_uid).strip()

    return None


def get_current_user_context() -> Optional[dict[str, Any]]:
    """Retourne les informations d'affichage du joueur courant pour les templates."""
    uid = get_current_user_id()
    if not uid:
        return None

    user_obj = session.get("user")
    nom = (
        session.get("user_name")
        or session.get("nom")
        or (user_obj.get("nom") if isinstance(user_obj, dict) else None)
    )
    role = (
        session.get("role")
        or (user_obj.get("role") if isinstance(user_obj, dict) else None)
        or "joueur"
    )

    if not nom:
        try:
            nom = extensions.redis_client.hget(f"user:{uid}", "nom")
        except Exception:
            nom = None

    return {
        "id": uid,
        "nom": nom or f"Joueur #{uid}",
        "role": role,
    }


def require_authenticated_user():
    """Retourne `(user_id, None)` si connecté, sinon `(None, response_401)` (RG02)."""
    uid = get_current_user_id()
    if not uid:
        return None, (
            jsonify(
                error="Authentification requise pour participer aux mini-jeux.",
                code="AUTH_REQUIRED",
            ),
            401,
        )
    return uid, None


def get_json_payload(optional: bool = False) -> tuple[Optional[dict[str, Any]], Any]:
    """Extrait et valide un corps JSON objet."""
    if optional and not request.data:
        return {}, None
    data = request.get_json(silent=True)
    if data is None:
        if optional:
            return {}, None
        return None, (
            jsonify(
                error="Corps JSON requis et valide.",
                code="INVALID_JSON",
            ),
            400,
        )
    if not isinstance(data, dict):
        return None, (
            jsonify(
                error="Le corps JSON doit être un objet.",
                code="INVALID_JSON",
            ),
            400,
        )
    return data, None


def record_validated_score(user_id: str, game: str, points: int) -> dict[str, Any]:
    """Transmet les points validés au service central Redis (API_CONTRACT.md)
    puis retourne le nouvel état des scores et du rang du joueur.
    """
    safe_points = max(0, int(points))
    submit_score(user_id, game, safe_points)
    return get_player_scores_snapshot(user_id, game)


def error_response(exc: Exception):
    """Traduit une exception métier ou Redis en réponse HTTP JSON propre (F25)."""
    if isinstance(exc, GameError):
        return jsonify(error=str(exc), code=exc.__class__.__name__), exc.status_code
    if isinstance(exc, redis.RedisError):
        return (
            jsonify(
                error="Service Redis temporairement indisponible.",
                code="REDIS_UNAVAILABLE",
            ),
            503,
        )
    raise exc
