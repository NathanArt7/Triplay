"""Tests unitaires pour le Click Challenge v2 (test de CPS).

Redis DB /15. Aucune nouvelle dépendance : uniquement unittest (stdlib).
Les tests ne doivent pas attendre 30 s réelles : on modifie start_time
directement dans Redis pour simuler une partie prête.
"""
import time
import unittest
import redis
from app import app
from extensions import redis_client
from tests.base import TestCase

TEST_DB = 15


def _create_user(r, user_id, email, role="joueur"):
    member = f"user:{user_id}"
    r.hset(member, mapping={
        "id": str(user_id),
        "nom": f"User {user_id}",
        "email": email,
        "click_score": 0,
        "typing_score": 0,
        "quiz_score": 0,
        "admin_adjust": 0,
        "role": role,
    })
    r.set(f"email:{email}", user_id)


class ClickTestCase(TestCase):
    """Cas de tests pour les routes du Click Challenge (CPS)."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()
        redis_client.select(TEST_DB)
        self.flush_test_db()
        redis_client.set("next_user_id", 0)
        self.test_redis = redis.Redis.from_url(
            "redis://localhost:6379/15", decode_responses=True
        )

    def tearDown(self):
        self.flush_test_db()
        redis_client.select(0)

    def _login(self, user_id):
        with self.client.session_transaction() as sess:
            sess["user_id"] = user_id
            sess.permanent = True

    def _start_party(self, user_id):
        """Démarre une partie et retourne le game_id."""
        self._login(user_id)
        resp = self.client.post("/games/click/start", json={})
        self.assertEqual(resp.status_code, 200)
        return resp.get_json()["data"]["game_id"]

    def _make_ready(self, game_id):
        """Place start_time dans le passé pour simuler une partie de 30 s+."""
        self.test_redis.hset(f"play:{game_id}", "start_time", time.time() - 31)

    # --- start ---

    def test_start_returns_game_id(self):
        self._login(1)
        resp = self.client.post("/games/click/start", json={})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertIsInstance(data["data"]["game_id"], str)
        self.assertTrue(len(data["data"]["game_id"]) > 0)
        gid = data["data"]["game_id"]
        self.assertTrue(self.test_redis.exists(f"play:{gid}"))
        self.assertTrue(0 < self.test_redis.ttl(f"play:{gid}") <= 120)

    def test_start_unauthenticated(self):
        resp = self.client.post("/games/click/start", json={})
        self.assertEqual(resp.status_code, 401)

    # --- submit : succès ---

    def test_submit_success(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        gid = self._start_party(1)
        self._make_ready(gid)

        # 90 clics : floor(90/3 + 0.5) = floor(30.5) = 30 points
        resp = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 90
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["points"], 30)
        self.assertEqual(data["data"]["new_global"], 30)
        self.assertEqual(data["data"]["points"], 30)
        self.assertEqual(data["data"]["new_global"], 30)
        self.assertEqual(data["data"]["applied"], 30)

    def test_submit_caps_at_100(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        gid = self._start_party(1)
        self._make_ready(gid)

        # 300 clics : floor(300/3 + 0.5) = 100 points (cap)
        resp = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 300
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["data"]["points"], 100)
        self.assertEqual(data["data"]["new_global"], 100)

    def test_submit_points_calculation(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        # 3 clics → floor(3/3 + 0.5) = floor(1.5) = 1
        # 6 clics → floor(6/3 + 0.5) = floor(2.5) = 2
        # 150 clics → floor(150/3 + 0.5) = floor(50.5) = 50
        cases = [(0, 0), (1, 0), (2, 1), (3, 1), (6, 2), (150, 50), (300, 100), (600, 100)]
        for clics, expected in cases:
            self.flush_test_db()
            redis_client.set("next_user_id", 0)
            _create_user(self.test_redis, 1, "alice@test.com")
            gid = self._start_party(1)
            self._make_ready(gid)
            resp = self.client.post("/games/click/submit", json={
                "game_id": gid, "clics": clics
            })
            self.assertEqual(resp.status_code, 200, f"clics={clics}")
            self.assertEqual(resp.get_json()["data"]["points"], expected, f"clics={clics}")

    # --- submit : partie d'un autre joueur ---

    def test_submit_other_player_party(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        _create_user(self.test_redis, 2, "bob@test.com")
        self._login(1)
        gid = self._start_party(1)
        self._make_ready(gid)
        self._login(2)
        resp = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 10
        })
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(resp.get_json()["ok"])

    # --- submit : envoi trop tôt ---

    def test_submit_too_early(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        self._login(1)
        resp = self.client.post("/games/click/start", json={})
        gid = resp.get_json()["data"]["game_id"]
        resp = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 10
        })
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.get_json()["ok"])

    def test_submit_too_late(self):
        """Soumission plus de 35 s après le début doit être refusée."""
        _create_user(self.test_redis, 1, "alice@test.com")
        self._login(1)
        resp = self.client.post("/games/click/start", json={})
        gid = resp.get_json()["data"]["game_id"]
        # start_time à -36 s : partie trop longue
        self.test_redis.hset(f"play:{gid}", "start_time", time.time() - 36)
        resp = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 10
        })
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.get_json()["ok"])

    # --- submit : double envoi ---

    def test_double_submission(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        gid = self._start_party(1)
        self._make_ready(gid)

        resp1 = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 30
        })
        self.assertEqual(resp1.status_code, 200)

        resp2 = self.client.post("/games/click/submit", json={
            "game_id": gid, "clics": 30
        })
        self.assertEqual(resp2.status_code, 409)
        self.assertFalse(resp2.get_json()["ok"])

    # --- submit : clics invalides ---

    def test_submit_invalid_clicks(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        gid = self._start_party(1)
        self._make_ready(gid)

        for clics in (-1, 601, "abc", 2.5, True, None):
            resp = self.client.post("/games/click/submit", json={
                "game_id": gid, "clics": clics
            })
            self.assertEqual(resp.status_code, 400, f"clics={clics!r}")
            self.assertFalse(resp.get_json()["ok"])

    def test_submit_missing_game_id(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        self._login(1)
        resp = self.client.post("/games/click/submit", json={"clics": 10})
        self.assertEqual(resp.status_code, 400)

    def test_submit_unknown_game(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        self._login(1)
        resp = self.client.post("/games/click/submit", json={
            "game_id": "inconnu", "clics": 10
        })
        self.assertEqual(resp.status_code, 404)

    # --- page de jeu ---

    def test_page_requires_login(self):
        resp = self.client.get("/games/click/")
        self.assertEqual(resp.status_code, 401)

    def test_page_ok_authenticated(self):
        _create_user(self.test_redis, 1, "alice@test.com")
        self._login(1)
        resp = self.client.get("/games/click/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Click Challenge", resp.data)


if __name__ == "__main__":
    unittest.main()