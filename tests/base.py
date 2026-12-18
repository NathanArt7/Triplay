"""Classe de base commune pour tous les tests unitaires de TriPlay.

Initialise l'application Flask et configure extensions.redis_client sur la
base de test Redis /15. Fournit une méthode flush_test_db() qui neFlushdb()
que si le client est sur la DB 15, sinon lève une erreur sans rien effacer.
"""
import unittest

from app import app
from extensions import redis_client

TEST_DB = 15

# Variable globale suivie pour connaître la base attendue en cours de test
_expected_test_db = TEST_DB


class TestCase(unittest.TestCase):
    """Classe de base pour tous les tests TriPlay."""

    def setUp(self):
        """Initialise l'app et bascule redis_client sur la DB de test /15."""
        global _expected_test_db
        _expected_test_db = TEST_DB
        self.app = app
        self.client = self.app.test_client()
        redis_client.select(TEST_DB)

    def tearDown(self):
        """Retourne à la base 0 après chaque test."""
        redis_client.select(0)

    def flush_test_db(self):
        """Efface la base de test UNiquement si le client est sur la DB 15.

        Si le client est sur une autre base, lève RuntimeError sans rien effacer.
        """
        if _expected_test_db != TEST_DB:
            raise RuntimeError(
                f"Refus de flushdb : la base attendue est {_expected_test_db}, "
                "mais le client est sur une autre base."
            )
        redis_client.flushdb()