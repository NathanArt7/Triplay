"""Tests unitaires pour services.scores.submit_score (étape 2).

Base Redis /15. Aucune nouvelle dépendance : uniquement unittest (stdlib).
"""
import unittest

import redis

from app import app
from extensions import redis_client
from services.scores import submit_score, LEADERBOARD_KEY, HISTORY_KEY

TEST_DB = 15


def _create_user(r, user_id, nom, email, role="joueur",
                 click=0, typing=0, quiz=0, admin=0):
    """Crée un utilisateur de test directement dans Redis."""
    member = f"user:{user_id}"
    r.hset(member, mapping={
        "id": str(user_id),
        "nom": nom,
        "email": email,
        "click_score": click,
        "typing_score": typing,
        "quiz_score": quiz,
        "admin_adjust": admin,
        "role": role,
    })
    r.zadd(LEADERBOARD_KEY, {member: click + typing + quiz + admin})
    r.set(f"email:{email}", user_id)


class ScoresTestCase(unittest.TestCase):
    """Cas de tests pour submit_score."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()
        # Switcher redis_client sur la DB de test /15
        redis_client.select(TEST_DB)
        redis_client.flushdb()
        redis_client.set("next_user_id", 0)
        # Client de vérification sur la même DB
        self.test_redis = redis.Redis.from_url(
            "redis://localhost:6379/15", decode_responses=True
        )

    def tearDown(self):
        redis_client.flushdb()
        redis_client.select(0)

    # --- Double soumission ---

    def test_double_submission_refused(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=10, quiz=10)
        # Première soumission OK
        result = submit_score(1, "click", 5, "game-1")
        self.assertEqual(result, {"new_game_score": 15, "new_global": 35, "applied": 5})
        # Même game_id -> refus
        with self.assertRaises(ValueError) as ctx:
            submit_score(1, "click", 5, "game-1")
        self.assertEqual(str(ctx.exception), "Déjà utilisé")

    # --- Pénalité à zéro ---

    def test_penalty_to_zero(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=5, typing=0, quiz=0)
        # global = 5, pénalité -10 -> global reste 0
        result = submit_score(1, "click", -10, "game-2")
        self.assertEqual(result["new_global"], 0)
        self.assertEqual(result["applied"], -5)
        # Le score du jeu diminue du même montant réellement appliqué
        self.assertEqual(int(self.test_redis.hget("user:1", "click_score")), 0)
        # Le Sorted Set reflète le global à 0
        self.assertEqual(float(self.test_redis.zscore(LEADERBOARD_KEY, "user:1")), 0)

    # --- Cohérence Hash / Sorted Set ---

    def test_hash_zset_consistency(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=20, quiz=30)
        # global initial = 60
        submit_score(1, "typing", 5, "game-3")
        # typing = 25, global = 65
        self.assertEqual(int(self.test_redis.hget("user:1", "typing_score")), 25)
        self.assertEqual(float(self.test_redis.zscore(LEADERBOARD_KEY, "user:1")), 65)

    # --- Joueur inexistant ---

    def test_unknown_player(self):
        with self.assertRaises(ValueError) as ctx:
            submit_score(999, "click", 5, "game-4")
        self.assertEqual(str(ctx.exception), "Joueur inexistant")

    # --- Jeu inconnu ---

    def test_unknown_game(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com")
        with self.assertRaises(ValueError) as ctx:
            submit_score(1, "inconnu", 5, "game-5")
        self.assertEqual(str(ctx.exception), "Jeu inconnu")

    # --- Stream d'historique ---

    def test_history_stream_written(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=10, quiz=10)
        submit_score(1, "click", 3, "game-hist")
        self.assertEqual(self.test_redis.xlen(HISTORY_KEY), 1)
        entry = self.test_redis.xrange(HISTORY_KEY, count=1)[0]
        fields = entry[1]
        self.assertEqual(fields["user_id"], "1")
        self.assertEqual(fields["game"], "click")
        self.assertEqual(fields["game_id"], "game-hist")
        self.assertEqual(fields["new_global"], "33")

    # --- Nouveaux tests de borne ---

    def test_penalty_on_zero_game_positive_global(self):
        """Pénalité sur un jeu à 0 alors que le global est positif : applied = 0."""
        # click=0, typing=0, quiz=0, admin_adjust=50 -> global=50
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=0, typing=0, quiz=0, admin=50)
        result = submit_score(1, "click", -10, "game-pen1")
        # applied doit être 0 car click est déjà à 0
        self.assertEqual(result, {"new_game_score": 0, "new_global": 50, "applied": 0})
        self.assertEqual(int(self.test_redis.hget("user:1", "click_score")), 0)
        self.assertEqual(float(self.test_redis.zscore(LEADERBOARD_KEY, "user:1")), 50)

    def test_penalty_exceeds_global_with_negative_admin(self):
        """Pénalité supérieure au global quand admin_adjust est négatif."""
        # click=100, typing=0, quiz=0, admin_adjust=-50 -> global=50
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=100, typing=0, quiz=0, admin=-50)
        result = submit_score(1, "click", -100, "game-pen2")
        # applied limité par le global : -50 (global descend à 0, click descend à 50)
        self.assertEqual(result, {"new_game_score": 50, "new_global": 0, "applied": -50})
        self.assertEqual(int(self.test_redis.hget("user:1", "click_score")), 50)
        self.assertEqual(float(self.test_redis.zscore(LEADERBOARD_KEY, "user:1")), 0)

    # --- Validation des arguments Python ---

    def test_decimal_points_rejected(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=10, quiz=10)
        with self.assertRaises(ValueError) as ctx:
            submit_score(1, "click", 5.5, "game-decimal")
        self.assertEqual(str(ctx.exception), "points doit être un entier")

    def test_boolean_points_rejected(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=10, quiz=10)
        with self.assertRaises(ValueError) as ctx:
            submit_score(1, "click", True, "game-bool")
        self.assertEqual(str(ctx.exception), "points doit être un entier")

    def test_empty_game_id_rejected(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=10, quiz=10)
        with self.assertRaises(ValueError) as ctx:
            submit_score(1, "click", 5, "")
        self.assertEqual(str(ctx.exception), "game_id requis")

    def test_none_game_id_rejected(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com",
                     click=10, typing=10, quiz=10)
        with self.assertRaises(ValueError) as ctx:
            submit_score(1, "click", 5, None)
        self.assertEqual(str(ctx.exception), "game_id requis")


if __name__ == "__main__":
    unittest.main()