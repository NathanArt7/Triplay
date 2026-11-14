"""Fonction commune appelée par les 3 jeux.

Noms de clés Redis :
  user:<id>           Hash  -> click_score, typing_score, quiz_score, ...
  leaderboard:global  ZSET  -> membre = user:<id>, score = score global
"""
from extensions import redis_client

LEADERBOARD_KEY = "leaderboard:global"
GAME_FIELDS = {"click": "click_score", "typing": "typing_score", "quiz": "quiz_score"}


def submit_score(user_id, game, points):
    """Ajoute `points` au score du jeu ET au score global, de façon atomique."""
    if game not in GAME_FIELDS:
        raise ValueError(f"Jeu inconnu : {game}")
    member = f"user:{user_id}"
    pipe = redis_client.pipeline(transaction=True)  # MULTI/EXEC
    pipe.hincrby(member, GAME_FIELDS[game], points)
    pipe.zincrby(LEADERBOARD_KEY, points, member)
    pipe.execute()
    # TODO : empêcher un score négatif (RG08), double validation (F21), historique.
