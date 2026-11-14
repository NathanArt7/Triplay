"""Extensions partagées. Tous les modules importent `redis_client` d'ici :
    from extensions import redis_client
"""
import redis

# Connexion paresseuse : aucune requête n'est faite avant la première commande.
redis_client = redis.Redis.from_url(
    "redis://localhost:6379/0", decode_responses=True
)


def init_redis(app):
    """Reconfigure le client avec l'URL de la config (.env)."""
    global redis_client
    pool = redis.ConnectionPool.from_url(
        app.config["REDIS_URL"], decode_responses=True
    )
    redis_client.connection_pool = pool
