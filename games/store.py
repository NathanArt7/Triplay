"""Persistance Redis des parties, verrou anti-double validation et historique (Membre 4).

Clés Redis gérées par ce module :
  - partie:<partie_id>                 String (JSON de la Partie, TTL)
  - partie:active:<jeu>:<user_id>      String (ID de la partie active, TTL)
  - partie:validated:<partie_id>       String ("1" posé via SET NX EX, anti-double soumission F21/RG11)
  - history:games                      List (journal global des 200 dernières parties)
  - history:user:<user_id>:<jeu>       List (50 dernières parties du joueur pour ce jeu)

Interagit avec les clés du Membre 5 (sans jamais les corrompre) :
  - user:<id>                          Hash (lecture de typing_score / quiz_score / nom)
  - leaderboard:global                 Sorted Set (lecture ZSCORE / ZREVRANK / ZCARD)
"""
from __future__ import annotations

import json
from typing import Any, Optional

import extensions
from games.models import Partie
from services.scores import GAME_FIELDS, LEADERBOARD_KEY

PARTIE_ACTIVE_TTL = 1800      # 30 minutes pour jouer une partie ouverte
PARTIE_VALIDATED_TTL = 86400  # 24 heures de rétention anti-double soumission (F21/T12)
GLOBAL_HISTORY_MAX = 200
USER_HISTORY_MAX = 50


def _redis():
    """Accès dynamique au client Redis partagé (`extensions.redis_client`)."""
    return extensions.redis_client


def _partie_key(partie_id: str) -> str:
    return f"partie:{partie_id}"


def _active_key(game: str, user_id: str) -> str:
    return f"partie:active:{game}:{user_id}"


def _lock_key(partie_id: str) -> str:
    return f"partie:validated:{partie_id}"


def _user_history_key(user_id: str, game: str) -> str:
    return f"history:user:{user_id}:{game}"


def save_new_partie(
    partie: Partie,
    game: str,
    ttl: int = PARTIE_ACTIVE_TTL,
) -> None:
    """Enregistre une nouvelle partie en cours dans Redis."""
    client = _redis()
    payload = json.dumps(partie.to_dict(), ensure_ascii=False)
    pipe = client.pipeline(transaction=True)
    pipe.set(_partie_key(partie.id), payload, ex=ttl)
    pipe.set(_active_key(game, partie.utilisateur_id), partie.id, ex=ttl)
    pipe.execute()


def get_partie(partie_id: str) -> Optional[Partie]:
    """Charge une Partie depuis Redis par son identifiant."""
    raw = _redis().get(_partie_key(partie_id))
    if not raw:
        return None
    return Partie.from_dict(json.loads(raw))


def get_active_partie_id(game: str, user_id: str) -> Optional[str]:
    """Retourne l'identifiant de la dernière partie active du joueur pour ce jeu."""
    return _redis().get(_active_key(game, str(user_id)))


def claim_validation_lock(partie_id: str) -> bool:
    """Pose un verrou atomique SET NX empêchant toute double validation (F21 / RG11 / T12)."""
    return bool(
        _redis().set(_lock_key(partie_id), "1", ex=PARTIE_VALIDATED_TTL, nx=True)
    )


def release_validation_lock(partie_id: str) -> None:
    """Libère le verrou si la requête a échoué avant la validation (ex. payload malformé)."""
    _redis().delete(_lock_key(partie_id))


def save_validated_partie(
    partie: Partie,
    game: str,
    summary: dict[str, Any],
) -> None:
    """Persiste la partie validée et journalise son résumé dans l'historique Redis."""
    client = _redis()
    payload = json.dumps(partie.to_dict(), ensure_ascii=False)
    history_entry = json.dumps(
        {
            "partie_id": partie.id,
            "jeu": game,
            "utilisateur_id": partie.utilisateur_id,
            "score": partie.scoreObtenu,
            "date_debut": partie.dateDebut.isoformat(),
            "date_fin": partie.dateFin.isoformat() if partie.dateFin else None,
            **summary,
        },
        ensure_ascii=False,
    )

    active_key = _active_key(game, partie.utilisateur_id)
    current_active = client.get(active_key)

    pipe = client.pipeline(transaction=True)
    pipe.set(_partie_key(partie.id), payload, ex=PARTIE_VALIDATED_TTL)
    if current_active == partie.id:
        pipe.delete(active_key)
    pipe.lpush("history:games", history_entry)
    pipe.ltrim("history:games", 0, GLOBAL_HISTORY_MAX - 1)
    user_hist_key = _user_history_key(partie.utilisateur_id, game)
    pipe.lpush(user_hist_key, history_entry)
    pipe.ltrim(user_hist_key, 0, USER_HISTORY_MAX - 1)
    pipe.execute()


def get_user_game_history(
    user_id: str,
    game: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Retourne les dernières parties validées d'un joueur pour un jeu donné."""
    safe_limit = max(1, min(int(limit), USER_HISTORY_MAX))
    rows = _redis().lrange(_user_history_key(str(user_id), game), 0, safe_limit - 1)
    result: list[dict[str, Any]] = []
    for row in rows:
        try:
            result.append(json.loads(row))
        except json.JSONDecodeError:
            continue
    return result


def get_player_scores_snapshot(user_id: str, game: str) -> dict[str, Any]:
    """Lit les scores et le rang actuel du joueur depuis Redis (Hash + Sorted Set)."""
    client = _redis()
    member = f"user:{user_id}"
    game_field = GAME_FIELDS[game]

    raw_game_score = client.hget(member, game_field)
    raw_global_score = client.zscore(LEADERBOARD_KEY, member)
    raw_rank = client.zrevrank(LEADERBOARD_KEY, member)
    total_players = client.zcard(LEADERBOARD_KEY)

    game_score = int(raw_game_score) if raw_game_score is not None else 0
    global_score = int(raw_global_score) if raw_global_score is not None else 0
    rank = int(raw_rank) + 1 if raw_rank is not None else None

    return {
        "game_score": game_score,
        "global_score": global_score,
        "rank": rank,
        "total_players": int(total_players or 0),
    }
