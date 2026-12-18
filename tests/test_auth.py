"""Tests unitaires pour le module d'authentification (étape 1).

Aucune nouvelle dépendance : uniquement unittest (stdlib) et le client de test Flask.
L'authentification n'est pas modifiée ; les tests passent par les routes HTTP.
"""
import unittest

from app import app
from extensions import redis_client


class AuthTestCase(unittest.TestCase):
    """Cas de tests pour les routes d'authentification."""

    def setUp(self):
        """Initialise le client de test et vide Redis avant chaque test."""
        self.app = app
        self.client = self.app.test_client()
        redis_client.flushdb()

    def tearDown(self):
        """Nettoie Redis après chaque test."""
        redis_client.flushdb()

    # --- /auth/register ---

    def test_register_success(self):
        response = self.client.post("/auth/register", json={
            "nom": "Alice Dupont",
            "email": "ALICE@Test.COM",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["email"], "alice@test.com")
        self.assertEqual(data["data"]["role"], "joueur")
        self.assertNotIn("password_hash", str(data))

    def test_register_email_already_used(self):
        self.client.post("/auth/register", json={
            "nom": "Alice Dupont",
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        response = self.client.post("/auth/register", json={
            "nom": "Alice Bis",
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.get_json()["ok"])

    def test_register_invalid_json(self):
        response = self.client.post(
            "/auth/register", data="not json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])

    def test_register_non_string_fields(self):
        response = self.client.post("/auth/register", json={
            "nom": 123,
            "email": "a@b.com",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])

    def test_register_name_too_short(self):
        response = self.client.post("/auth/register", json={
            "nom": "A",
            "email": "a@b.com",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 400)

    def test_register_invalid_email(self):
        response = self.client.post("/auth/register", json={
            "nom": "Alice",
            "email": "not-an-email",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 400)

    def test_register_password_too_short(self):
        response = self.client.post("/auth/register", json={
            "nom": "Alice",
            "email": "a@b.com",
            "mot_de_passe": "short",
        })
        self.assertEqual(response.status_code, 400)

    # --- /auth/login ---

    def test_login_success(self):
        self.client.post("/auth/register", json={
            "nom": "Alice Dupont",
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        response = self.client.post("/auth/login", json={
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

    def test_login_invalid_json(self):
        response = self.client.post(
            "/auth/login", data="not json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])

    def test_login_unknown_email(self):
        response = self.client.post("/auth/login", json={
            "email": "inconnu@test.com",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "Identifiants invalides")

    def test_login_wrong_password(self):
        self.client.post("/auth/register", json={
            "nom": "Alice Dupont",
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        response = self.client.post("/auth/login", json={
            "email": "alice@test.com",
            "mot_de_passe": "wrongpass123",
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "Identifiants invalides")

    def test_login_invalid_email_format(self):
        response = self.client.post("/auth/login", json={
            "email": "bad-email",
            "mot_de_passe": "secret123",
        })
        self.assertEqual(response.status_code, 401)

    # --- GET /api/me ---

    def test_api_me_authenticated(self):
        self.client.post("/auth/register", json={
            "nom": "Alice Dupont",
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        self.client.post("/auth/login", json={
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["email"], "alice@test.com")
        self.assertNotIn("password_hash", str(data))

    def test_api_me_unauthenticated(self):
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.get_json()["ok"])

    # --- /auth/logout ---

    def test_logout(self):
        self.client.post("/auth/register", json={
            "nom": "Alice Dupont",
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        self.client.post("/auth/login", json={
            "email": "alice@test.com",
            "mot_de_passe": "secret123",
        })
        response = self.client.post("/auth/logout")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

        # Après logout, /api/me doit renvoyer 401
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)

    # --- GET /health ---

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")


if __name__ == "__main__":
    unittest.main()