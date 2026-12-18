"""Tests unitaires pour les routes de classement (étape 2).

Base Redis /15. Aucune nouvelle dépendance : uniquement unittest (stdlib).
"""
import unittest

import redis

from app import app
from extensions import redis_client
from services.scores import LEADERBOARD_KEY

TEST_DB = 15


def _create_user(r, user_id, nom, email, click=0, typing=0, quiz=0, admin=0):
    member = f"user:{user_id}"
    r.hset(member, mapping={
        "id": str(user_id),
        "nom": nom,
        "email": email,
        "click_score": click,
        "typing_score": typing,
        "quiz_score": quiz,
        "admin_adjust": admin,
        "role": "joueur",
    })
    r.zadd(LEADERBOARD_KEY, {member: click + typing + quiz + admin})
    r.set(f"email:{email}", user_id)


class LeaderboardTestCase(unittest.TestCase):
    """Cas de tests pour les routes de classement."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()
        redis_client.select(TEST_DB)
        redis_client.flushdb()
        redis_client.set("next_user_id", 0)
        self.test_redis = redis.Redis.from_url(
            "redis://localhost:6379/15", decode_responses=True
        )

    def tearDown(self):
        redis_client.flushdb()
        redis_client.select(0)

    def _login(self, user_id):
        """Simule une connexion en définissant la session."""
        with self.client.session_transaction() as sess:
            sess["user_id"] = user_id
            sess.permanent = True

    # --- GET /api/leaderboard (paginé, noms, jamais emails) ---

    def test_leaderboard_paginated_with_names(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com", click=100)
        _create_user(self.test_redis, 2, "Bob", "bob@test.com", click=50)
        _create_user(self.test_redis, 3, "Carol", "carol@test.com", click=25)

        response = self.client.get("/api/leaderboard?limit=2&offset=0")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["data"]), 2)
        # Jamais d'email dans la réponse
        self.assertNotIn("alice@test.com", str(data["data"]))
        self.assertNotIn("bob@test.com", str(data["data"]))
        self.assertEqual(data["data"][0]["player"], "Alice")
        self.assertEqual(data["data"][0]["score"], 100)
        self.assertEqual(data["data"][0]["rank"], 1)
        self.assertEqual(data["data"][1]["player"], "Bob")
        self.assertEqual(data["data"][1]["score"], 50)
        self.assertEqual(data["data"][1]["rank"], 2)

    def test_leaderboard_offset(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com", click=100)
        _create_user(self.test_redis, 2, "Bob", "bob@test.com", click=50)
        response = self.client.get("/api/leaderboard?limit=1&offset=1")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(len(data["data"]), 1)
        self.assertEqual(data["data"][0]["player"], "Bob")
        self.assertEqual(data["data"][0]["rank"], 2)

    # --- GET /api/leaderboard/me ---

    def test_leaderboard_me_authenticated(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com", click=100)
        _create_user(self.test_redis, 2, "Bob", "bob@test.com", click=50)
        self._login(1)
        response = self.client.get("/api/leaderboard/me")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["rank"], 1)
        self.assertEqual(data["data"]["score"], 100)

    def test_leaderboard_me_unauthenticated(self):
        response = self.client.get("/api/leaderboard/me")
        self.assertEqual(response.status_code, 401)

    def test_leaderboard_me_not_ranked(self):
        # Utilisateur connecté mais pas dans le ZSET
        with self.client.session_transaction() as sess:
            sess["user_id"] = 999
            sess.permanent = True
        response = self.client.get("/api/leaderboard/me")
        self.assertEqual(response.status_code, 404)

    # --- GET /api/leaderboard/count ---

    def test_leaderboard_count(self):
        _create_user(self.test_redis, 1, "Alice", "alice@test.com", click=100)
        _create_user(self.test_redis, 2, "Bob", "bob@test.com", click=50)
        response = self.client.get("/api/leaderboard/count")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["count"], 2)


if __name__ == "__main__":
    unittest.main()