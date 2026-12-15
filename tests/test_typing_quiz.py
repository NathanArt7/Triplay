"""Suite de tests automatisés pour la partie Membre 4 (Typing Challenge & Quiz Challenge).

Couvre les exigences du cahier des charges :
  - Diagramme de classes : Jeu (ABC), TypingChallenge, QuizChallenge, Question, Partie
  - F07-F08 / T04 : Typing Challenge (vitesse, précision, borne 0..100, anti copier-coller)
  - F09-F10 / T05 : Quiz Challenge (10 questions, +10 / -5, plancher 0, réponses cachées)
  - F11-F13 / RG04 / RG06 / RG12 : mise à jour atomique Hash + Sorted Set via submit_score
  - F20 / RG08 : aucun score négatif
  - F21 / RG11 / T12 : rejet de la double validation (HTTP 409)
  - RG02 : authentification requise (HTTP 401 sans session)
  - RG03 : calcul strictement côté serveur (les scores envoyés par le client sont ignorés)
  - F25 : erreurs de saisie, propriétaire de partie invalide (HTTP 403)

Exécution :
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import unittest

import extensions
import leaderboard.routes as leaderboard_routes
import services.scores as scores_service
from app import create_app
from games.data.quiz_questions import get_question_by_id
from games.memory_redis import InMemoryRedis
from games.models import (
    Jeu,
    Partie,
    PartieDejaValideeError,
    Question,
    QuizChallenge,
    SaisieInvalideError,
    TypingChallenge,
)
from games.store import get_partie
from services.scores import LEADERBOARD_KEY


class TestDomainModels(unittest.TestCase):
    """Vérifie la conformité au diagramme de classes TriPlay."""

    def test_heritage_jeu_abstrait(self):
        self.assertTrue(issubclass(TypingChallenge, Jeu))
        self.assertTrue(issubclass(QuizChallenge, Jeu))
        with self.assertRaises(TypeError):
            Jeu(1, "Abstrait", 30)  # type: ignore[abstract]

    def test_question_verifier_reponse_texte_et_index(self):
        q = Question(
            id=1,
            enonce="Capitale du Togo ?",
            propositions=["Lomé", "Kara", "Atakpamé", "Sokodé"],
            bonneReponse="Lomé",
        )
        self.assertTrue(q.verifierReponse("Lomé"))
        self.assertTrue(q.verifierReponse("  lomé "))
        self.assertTrue(q.verifierReponse(0))
        self.assertTrue(q.verifierReponse("0"))
        self.assertFalse(q.verifierReponse("Kara"))
        self.assertFalse(q.verifierReponse(1))
        self.assertFalse(q.verifierReponse(99))
        self.assertFalse(q.verifierReponse(None))
        self.assertFalse(q.verifierReponse(True))

        # Ne jamais exposer bonneReponse dans le dictionnaire public (RG03)
        public = q.to_public_dict()
        self.assertNotIn("bonneReponse", public)
        self.assertNotIn("bonne_reponse", public)

    def test_partie_valider_une_seule_fois(self):
        p = Partie.creer(jeu_id=2, jeu_nom="Typing Challenge", utilisateur_id="42")
        self.assertEqual(p.statut, Partie.STATUT_EN_COURS)
        p.valider(75)
        self.assertEqual(p.statut, Partie.STATUT_VALIDEE)
        self.assertEqual(p.scoreObtenu, 75)
        self.assertIsNotNone(p.dateFin)

        with self.assertRaises(PartieDejaValideeError):
            p.valider(75)

    def test_typing_score_vitesse_et_precision_T04(self):
        challenge = TypingChallenge()
        ref = "a" * 250  # 50 mots équivalents

        # Saisie vide -> 0
        self.assertEqual(challenge.calculerScore(ref, "", 60), 0)

        # Texte complet en 45s à 100 % de précision -> > 60 MPM -> plafonné à 100 pts
        score_fast = challenge.calculerScore(ref, ref, 45.0)
        self.assertEqual(score_fast, 100)
        self.assertGreater(challenge.vitesse, 60.0)
        self.assertEqual(challenge.precision, 100.0)

        # Même durée (60s) mais précision dégradée -> score strictement inférieur
        saisie_exacte = "a" * 200
        saisie_fautes = "a" * 120 + "b" * 80
        score_exact = challenge.calculerScore(ref, saisie_exacte, 60.0)
        score_fautes = challenge.calculerScore(ref, saisie_fautes, 60.0)
        self.assertGreater(score_exact, score_fautes)
        self.assertGreater(score_exact, 0)

        # Arrêt prématuré après 5 caractères ne permet pas d'obtenir 100 points
        score_court = challenge.calculerScore(ref, "aaaaa", 2.0)
        self.assertLess(score_court, 10)

        # Anti copier-coller (250 caractères en 0.4 s) -> rejeté
        with self.assertRaises(SaisieInvalideError):
            challenge.calculerScore(ref, ref, 0.4)

    def test_quiz_score_bareme_et_plancher_zero_T05(self):
        questions = [
            Question(i, f"Q{i}", ["A", "B", "C", "D"], "A") for i in range(1, 11)
        ]
        quiz = QuizChallenge(questions=questions)

        # 10 bonnes réponses -> 100 points
        self.assertEqual(quiz.calculerScore({i: "A" for i in range(1, 11)}), 100)

        # 6 bonnes (+60) et 4 mauvaises (-20) -> 40 points
        mix = {i: ("A" if i <= 6 else "B") for i in range(1, 11)}
        self.assertEqual(quiz.calculerScore(mix), 40)
        self.assertEqual(quiz.dernier_detail["bonnes_reponses"], 6)
        self.assertEqual(quiz.dernier_detail["mauvaises_reponses"], 4)
        self.assertEqual(quiz.dernier_detail["penalites"], -20)

        # 1 bonne (+10) et 9 mauvaises (-45) -> score brut -35 -> plancher 0 (RG08)
        mostly_wrong = {i: ("A" if i == 1 else "C") for i in range(1, 11)}
        self.assertEqual(quiz.calculerScore(mostly_wrong), 0)
        self.assertEqual(quiz.dernier_detail["score_brut"], -35)
        self.assertTrue(quiz.dernier_detail["score_plancher_applique"])


class TestTypingAndQuizAPI(unittest.TestCase):
    """Tests fonctionnels HTTP + Redis (InMemoryRedis) des blueprints Membre 4."""

    def setUp(self):
        self.fake_redis = InMemoryRedis()
        extensions.redis_client = self.fake_redis
        scores_service.redis_client = self.fake_redis
        leaderboard_routes.redis_client = self.fake_redis

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.app.config["SECRET_KEY"] = "test-secret"
        # Réattache après init_redis(app)
        extensions.redis_client = self.fake_redis
        scores_service.redis_client = self.fake_redis
        leaderboard_routes.redis_client = self.fake_redis

        self.client = self.app.test_client()

    def _login(self, user_id: str = "4", nom: str = "Otniel"):
        self.fake_redis.hset(
            f"user:{user_id}",
            mapping={
                "id": user_id,
                "nom": nom,
                "email": f"{nom.lower()}@triplay.tg",
                "role": "joueur",
            },
        )
        with self.client.session_transaction() as sess:
            sess["user_id"] = user_id
            sess["user_name"] = nom
            sess["role"] = "joueur"

    def _backdate_partie(self, partie_id: str, seconds_ago: float):
        """Recule dateDebut dans Redis pour simuler une durée réelle de jeu sans sleep()."""
        partie = get_partie(partie_id)
        assert partie is not None
        partie.dateDebut = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
        self.fake_redis.set(
            f"partie:{partie_id}",
            json.dumps(partie.to_dict(), ensure_ascii=False),
            ex=1800,
        )

    def test_ping_et_pages_html(self):
        self.assertEqual(self.client.get("/games/typing/ping").get_json()["status"], "ok")
        self.assertEqual(self.client.get("/games/quiz/ping").get_json()["status"], "ok")
        self.assertEqual(self.client.get("/games/typing/").status_code, 200)
        self.assertEqual(self.client.get("/games/quiz/").status_code, 200)
        self.assertEqual(self.client.get("/games/typing/texts").status_code, 200)
        self.assertEqual(self.client.get("/games/quiz/categories").status_code, 200)

    def test_rg02_authentification_requise(self):
        for url in [
            "/games/typing/start",
            "/games/typing/submit",
            "/games/quiz/start",
            "/games/quiz/submit",
        ]:
            resp = self.client.post(url, json={})
            self.assertEqual(resp.status_code, 401, f"{url} devrait exiger une connexion")

        self.assertEqual(self.client.get("/games/typing/history").status_code, 401)
        self.assertEqual(self.client.get("/games/quiz/history").status_code, 401)

    def test_typing_parcours_complet_et_double_soumission_T04_T12(self):
        self._login("4", "Otniel")

        # 1. Démarrage
        start_resp = self.client.post("/games/typing/start", json={"text_id": 2})
        self.assertEqual(start_resp.status_code, 201)
        start_data = start_resp.get_json()
        partie_id = start_data["partie_id"]
        texte_ref = start_data["texte"]

        # Simule 42 secondes de frappe réaliste
        self._backdate_partie(partie_id, 42.0)

        # 2. Soumission (tente aussi de forger "points": 9999 -> doit être ignoré, RG03)
        submit_resp = self.client.post(
            "/games/typing/submit",
            json={
                "partie_id": partie_id,
                "texte_saisi": texte_ref,
                "duree": 42,
                "points": 9999,
            },
        )
        self.assertEqual(submit_resp.status_code, 200)
        data = submit_resp.get_json()
        self.assertGreater(data["points"], 0)
        self.assertLessEqual(data["points"], 100)
        self.assertNotEqual(data["points"], 9999)
        self.assertEqual(data["precision"], 100.0)
        self.assertEqual(data["typing_score"], data["points"])
        self.assertEqual(data["score_global"], data["points"])
        self.assertEqual(data["rang"], 1)

        # Vérifie la cohérence Redis Hash + Sorted Set (RG12)
        self.assertEqual(int(self.fake_redis.hget("user:4", "typing_score")), data["points"])
        self.assertEqual(int(self.fake_redis.zscore(LEADERBOARD_KEY, "user:4")), data["points"])

        # 3. Tentative de double validation de la même partie -> 409 Conflict (F21 / T12)
        dup_resp = self.client.post(
            "/games/typing/submit",
            json={"partie_id": partie_id, "texte_saisi": texte_ref, "duree": 42},
        )
        self.assertEqual(dup_resp.status_code, 409)
        # Le score n'a pas bougé
        self.assertEqual(int(self.fake_redis.zscore(LEADERBOARD_KEY, "user:4")), data["points"])

        # 4. Historique enregistré
        hist_resp = self.client.get("/games/typing/history")
        self.assertEqual(hist_resp.status_code, 200)
        self.assertEqual(len(hist_resp.get_json()["parties"]), 1)

    def test_typing_contrat_minimal_sans_partie_id(self):
        """Vérifie la compatibilité avec le corps minimal d'API_CONTRACT.md."""
        self._login("5", "Ama")
        start_resp = self.client.post("/games/typing/start", json={"text_id": 1})
        start_data = start_resp.get_json()
        self._backdate_partie(start_data["partie_id"], 50.0)

        # Envoi sans partie_id : le serveur retrouve la partie active du joueur
        resp = self.client.post(
            "/games/typing/submit",
            json={"texte_saisi": start_data["texte"][:180], "duree": 50},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertGreater(resp.get_json()["points"], 0)

        # Une deuxième soumission sans relancer /start est bloquée (pas de double validation)
        resp2 = self.client.post(
            "/games/typing/submit",
            json={"texte_saisi": start_data["texte"][:180], "duree": 50},
        )
        self.assertEqual(resp2.status_code, 400)

    def test_typing_rejet_copier_coller(self):
        self._login("4", "Otniel")
        start_data = self.client.post("/games/typing/start", json={"text_id": 1}).get_json()
        # Soumission instantanée (< 2s) d'un long texte -> rejetée (400)
        resp = self.client.post(
            "/games/typing/submit",
            json={"partie_id": start_data["partie_id"], "texte_saisi": start_data["texte"]},
        )
        self.assertEqual(resp.status_code, 400)
        # Aucun point crédité
        self.assertIsNone(self.fake_redis.zscore(LEADERBOARD_KEY, "user:4"))

    def test_quiz_parcours_complet_penalites_et_double_soumission_T05_T12(self):
        self._login("4", "Otniel")

        start_resp = self.client.post("/games/quiz/start", json={"categorie": "Redis & Big Data"})
        self.assertEqual(start_resp.status_code, 201)
        start_data = start_resp.get_json()
        partie_id = start_data["partie_id"]
        questions_pub = start_data["questions"]
        self.assertEqual(len(questions_pub), 10)

        # Vérifie que les bonnes réponses ne fuitent jamais dans les questions (RG03)
        for q_pub in questions_pub:
            self.assertNotIn("bonneReponse", q_pub)
            self.assertNotIn("bonne_reponse", q_pub)
            self.assertNotIn("explication", q_pub)
            self.assertEqual(set(q_pub.keys()), {"id", "enonce", "propositions", "categorie"})

        # Construit 7 bonnes réponses (+70) et 3 mauvaises (-15) -> attendu 55 points
        reponses = {}
        for idx, q_pub in enumerate(questions_pub):
            q_real = get_question_by_id(q_pub["id"])
            assert q_real is not None
            if idx < 7:
                reponses[str(q_pub["id"])] = q_real.bonne_reponse_index
            else:
                wrong_idx = (q_real.bonne_reponse_index + 1) % len(q_real.propositions)
                reponses[str(q_pub["id"])] = wrong_idx

        submit_resp = self.client.post(
            "/games/quiz/submit",
            json={"partie_id": partie_id, "reponses": reponses},
        )
        self.assertEqual(submit_resp.status_code, 200)
        res = submit_resp.get_json()
        self.assertEqual(res["points"], 55)
        self.assertEqual(res["bonnes_reponses"], 7)
        self.assertEqual(res["mauvaises_reponses"], 3)
        self.assertEqual(res["penalites"], -15)
        self.assertEqual(len(res["corrections"]), 10)
        self.assertEqual(res["quiz_score"], 55)
        self.assertEqual(res["score_global"], 55)

        # Double soumission -> 409 Conflict (T12)
        dup_resp = self.client.post(
            "/games/quiz/submit",
            json={"partie_id": partie_id, "reponses": reponses},
        )
        self.assertEqual(dup_resp.status_code, 409)
        self.assertEqual(int(self.fake_redis.zscore(LEADERBOARD_KEY, "user:4")), 55)

    def test_quiz_score_plancher_zero_et_classement_multi_joueurs(self):
        # Joueur 1 joue et marque 80 pts
        self._login("1", "Ama")
        s1 = self.client.post("/games/quiz/start", json={}).get_json()
        rep1 = {}
        for idx, qp in enumerate(s1["questions"]):
            qr = get_question_by_id(qp["id"])
            assert qr is not None
            rep1[str(qp["id"])] = (
                qr.bonneReponse if idx < 8 else qr.propositions[(qr.bonne_reponse_index + 1) % 4]
            )
        r1 = self.client.post("/games/quiz/submit", json={"partie_id": s1["partie_id"], "reponses": rep1}).get_json()
        # 8 * 10 - 2 * 5 = 70
        self.assertEqual(r1["points"], 70)

        # Joueur 2 répond faux à tout -> score brut -50 -> 0 pt (jamais négatif, RG08)
        self._login("2", "Kofi")
        s2 = self.client.post("/games/quiz/start", json={}).get_json()
        rep2 = [
            (get_question_by_id(qp["id"]).bonne_reponse_index + 1) % 4  # type: ignore[union-attr]
            for qp in s2["questions"]
        ]
        r2 = self.client.post("/games/quiz/submit", json={"partie_id": s2["partie_id"], "reponses": rep2}).get_json()
        self.assertEqual(r2["points"], 0)
        self.assertEqual(r2["score_brut"], -50)
        self.assertTrue(r2["score_plancher_applique"])
        self.assertEqual(r2["score_global"], 0)
        self.assertEqual(r2["rang"], 2)

        # Vérifie le classement global via /api/leaderboard (T06)
        lb = self.client.get("/api/leaderboard?limit=10").get_json()
        self.assertEqual(lb[0]["player"], "user:1")
        self.assertEqual(lb[0]["score"], 70)
        self.assertEqual(lb[1]["player"], "user:2")
        self.assertEqual(lb[1]["score"], 0)

    def test_interdiction_valider_partie_autre_joueur(self):
        self._login("1", "Ama")
        start_data = self.client.post("/games/quiz/start", json={}).get_json()
        partie_id = start_data["partie_id"]

        # Joueur 2 tente de valider la partie de Joueur 1 -> 403 Forbidden
        self._login("2", "Kofi")
        resp = self.client.post(
            "/games/quiz/submit",
            json={"partie_id": partie_id, "reponses": {}},
        )
        self.assertEqual(resp.status_code, 403)

    def test_cross_game_et_formats_reponses_quiz(self):
        self._login("4", "Otniel")
        quiz_start = self.client.post("/games/quiz/start", json={"nb_questions": 5}).get_json()
        quiz_pid = quiz_start["partie_id"]

        # Soumettre un partie_id de quiz sur l'endpoint typing -> 400
        wrong_endpoint = self.client.post(
            "/games/typing/submit",
            json={"partie_id": quiz_pid, "texte_saisi": "test"},
        )
        self.assertEqual(wrong_endpoint.status_code, 400)

        # Soumettre le quiz au format liste d'objets sans partie_id (contrat minimal)
        payload_list = [
            {
                "question_id": qp["id"],
                "reponse": get_question_by_id(qp["id"]).bonneReponse,  # type: ignore[union-attr]
            }
            for qp in quiz_start["questions"]
        ]
        ok_resp = self.client.post("/games/quiz/submit", json={"reponses": payload_list})
        self.assertEqual(ok_resp.status_code, 200)
        self.assertEqual(ok_resp.get_json()["points"], 50)

    def test_lanceur_dev_autonome(self):
        from run_typing_quiz_dev import build_dev_app

        dev_app = build_dev_app(force_memory_redis=True)
        dev_app.config["TESTING"] = True
        dev_client = dev_app.test_client()

        self.assertEqual(dev_client.get("/dev").status_code, 200)
        self.assertEqual(dev_client.get("/games/typing/").status_code, 200)
        self.assertEqual(dev_client.get("/games/quiz/").status_code, 200)
        self.assertEqual(dev_client.get("/health").get_json()["redis"], True)

        lb = dev_client.get("/api/leaderboard?limit=5").get_json()
        self.assertEqual(len(lb), 4)
        self.assertEqual(lb[0]["player"], "user:1")

        # Changement de joueur de démo
        switch_resp = dev_client.get("/dev/switch/2", follow_redirects=True)
        self.assertEqual(switch_resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
