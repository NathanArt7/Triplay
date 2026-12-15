"""Quiz Challenge (Membre 4) — F09, F10, F11-F13, F20-F21, RG02-RG04, RG08, RG11, T05, T12.

Routes exposées (prefix `/games/quiz`) :
  - GET  /games/quiz/ping        : sonde de santé du module
  - GET  /games/quiz/            : page web interactive du Quiz Challenge
  - GET  /games/quiz/categories  : catégories et effectifs disponibles
  - POST /games/quiz/start       : démarre une Partie de 10 questions (sans bonneReponse)
  - POST /games/quiz/submit      : vérifie les réponses côté serveur (+10 / -5, min 0),
                                   appelle `services.scores.submit_score(user_id, "quiz", points)`
                                   et renvoie la correction détaillée
  - GET  /games/quiz/history     : historique récent des parties du joueur
"""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request
import redis

from games.common import (
    error_response,
    get_current_user_context,
    get_json_payload,
    record_validated_score,
    require_authenticated_user,
)
from games.data.quiz_questions import (
    get_categories,
    get_questions_by_ids,
    select_random_questions,
)
from games.models import (
    AccesRefuseError,
    GameError,
    Partie,
    PartieDejaValideeError,
    PartieIntrouvableError,
    QuizChallenge,
    SaisieInvalideError,
)
from games.store import (
    claim_validation_lock,
    get_active_partie_id,
    get_partie,
    get_user_game_history,
    release_validation_lock,
    save_new_partie,
    save_validated_partie,
)

bp = Blueprint("quiz", __name__, url_prefix="/games/quiz")


@bp.route("/ping")
def ping():
    return jsonify(module="quiz", status="ok")


@bp.route("")
@bp.route("/")
def play_page():
    """Affiche l'interface web interactive du Quiz Challenge."""
    user = get_current_user_context()
    return render_template(
        "games/quiz.html",
        user=user,
        categories=get_categories(),
        nb_questions=QuizChallenge.NB_QUESTIONS,
        points_bonne=QuizChallenge.POINTS_BONNE_REPONSE,
        penalite_mauvaise=QuizChallenge.PENALITE_MAUVAISE_REPONSE,
        score_max=QuizChallenge.SCORE_MAX,
    )


@bp.route("/categories", methods=["GET"])
def list_categories():
    """Liste les thèmes disponibles pour le Quiz Challenge."""
    return jsonify(
        categories=get_categories(),
        nb_questions_par_defaut=QuizChallenge.NB_QUESTIONS,
        bareme={
            "bonne_reponse": QuizChallenge.POINTS_BONNE_REPONSE,
            "mauvaise_reponse": QuizChallenge.PENALITE_MAUVAISE_REPONSE,
            "minimum": QuizChallenge.SCORE_MIN,
            "maximum": QuizChallenge.SCORE_MAX,
        },
    )


@bp.route("/start", methods=["POST"])
def start_quiz():
    """Démarre une partie de Quiz Challenge avec 10 questions aléatoires."""
    user_id, auth_err = require_authenticated_user()
    if auth_err:
        return auth_err

    payload, json_err = get_json_payload(optional=True)
    if json_err:
        return json_err
    assert payload is not None

    try:
        categorie = payload.get("categorie")
        raw_nb = payload.get("nb_questions", QuizChallenge.NB_QUESTIONS)
        try:
            nb_questions = int(raw_nb)
        except (TypeError, ValueError) as exc:
            raise SaisieInvalideError("Le nombre de questions doit être un entier.") from exc

        if not (1 <= nb_questions <= 20):
            raise SaisieInvalideError(
                "Le nombre de questions doit être compris entre 1 et 20."
            )

        questions = select_random_questions(count=nb_questions, categorie=categorie)
        challenge = QuizChallenge(questions=questions)
        partie = challenge.demarrer(utilisateur_id=user_id, questions=questions)
        save_new_partie(partie, game=QuizChallenge.CODE_JEU)

        return (
            jsonify(
                partie_id=partie.id,
                jeu=QuizChallenge.CODE_JEU,
                nb_questions=len(questions),
                bareme={
                    "bonne_reponse": challenge.POINTS_BONNE_REPONSE,
                    "mauvaise_reponse": challenge.PENALITE_MAUVAISE_REPONSE,
                    "minimum": challenge.SCORE_MIN,
                    "maximum": len(questions) * challenge.POINTS_BONNE_REPONSE,
                },
                questions=[q.to_public_dict() for q in questions],
                date_debut=partie.dateDebut.isoformat(),
            ),
            201,
        )
    except (GameError, redis.RedisError) as exc:
        return error_response(exc)


@bp.route("/submit", methods=["POST"])
def submit_quiz():
    """Valide les réponses du quiz côté serveur et enregistre le score dans Redis.

    Contrat API (API_CONTRACT.md) :
      Entrée JSON : { "partie_id"?: "...", "reponses": {question_id: reponse} | [...] }
      (Accepte également l'alias "answers".)
    """
    user_id, auth_err = require_authenticated_user()
    if auth_err:
        return auth_err

    payload, json_err = get_json_payload(optional=False)
    if json_err:
        return json_err
    assert payload is not None

    lock_acquired = False
    partie_id = None

    try:
        reponses = payload.get("reponses")
        if reponses is None:
            reponses = payload.get("answers")
        if reponses is None:
            raise SaisieInvalideError("Le champ 'reponses' est obligatoire.")

        partie_id = payload.get("partie_id")
        if partie_id is not None:
            partie_id = str(partie_id).strip()
        if not partie_id:
            partie_id = get_active_partie_id(QuizChallenge.CODE_JEU, user_id)
        if not partie_id:
            raise SaisieInvalideError(
                "Aucune partie de Quiz Challenge en cours. Démarrez d'abord une partie."
            )

        partie = get_partie(partie_id)
        if partie is None:
            raise PartieIntrouvableError("Partie introuvable ou expirée.")
        if partie.utilisateur_id != user_id:
            raise AccesRefuseError("Vous ne pouvez pas valider la partie d'un autre joueur.")
        if partie.jeu_nom != QuizChallenge.NOM:
            raise SaisieInvalideError("Cette partie ne correspond pas au Quiz Challenge.")
        if partie.statut == Partie.STATUT_VALIDEE:
            raise PartieDejaValideeError("Cette partie a déjà été validée.")

        # Verrou atomique SET NX : empêche toute double comptabilisation (F21/RG11/T12)
        if not claim_validation_lock(partie.id):
            raise PartieDejaValideeError("Cette partie a déjà été validée.")
        lock_acquired = True

        question_ids = partie.metadata.get("question_ids") or []
        questions = get_questions_by_ids(question_ids)
        if not questions:
            raise SaisieInvalideError("Questions de la partie introuvables.")

        challenge = QuizChallenge(questions=questions)
        points = challenge.calculerScore(reponses)

        partie.valider(points)
        snapshot = record_validated_score(user_id, QuizChallenge.CODE_JEU, points)

        detail = challenge.dernier_detail
        save_validated_partie(
            partie=partie,
            game=QuizChallenge.CODE_JEU,
            summary={
                "nb_questions": detail["nb_questions"],
                "bonnes_reponses": detail["bonnes_reponses"],
                "mauvaises_reponses": detail["mauvaises_reponses"],
                "sans_reponse": detail["sans_reponse"],
                "score_brut": detail["score_brut"],
            },
        )
        lock_acquired = False  # Conservé pour bloquer toute re-soumission

        return (
            jsonify(
                partie_id=partie.id,
                jeu=QuizChallenge.CODE_JEU,
                points=points,
                score=points,
                score_brut=detail["score_brut"],
                score_plancher_applique=detail["score_plancher_applique"],
                score_max=detail["nb_questions"] * challenge.POINTS_BONNE_REPONSE,
                nb_questions=detail["nb_questions"],
                bonnes_reponses=detail["bonnes_reponses"],
                mauvaises_reponses=detail["mauvaises_reponses"],
                sans_reponse=detail["sans_reponse"],
                points_positifs=detail["points_positifs"],
                penalites=detail["penalites"],
                corrections=detail["corrections"],
                quiz_score=snapshot["game_score"],
                score_global=snapshot["global_score"],
                rang=snapshot["rank"],
                total_joueurs=snapshot["total_players"],
                statut=partie.statut,
            ),
            200,
        )
    except (GameError, redis.RedisError) as exc:
        if lock_acquired and partie_id:
            try:
                release_validation_lock(partie_id)
            except Exception:
                pass
        return error_response(exc)


@bp.route("/history", methods=["GET"])
def quiz_history():
    """Retourne les dernières parties validées du joueur au Quiz Challenge."""
    user_id, auth_err = require_authenticated_user()
    if auth_err:
        return auth_err

    limit = request.args.get("limit", 10, type=int)
    try:
        items = get_user_game_history(user_id, QuizChallenge.CODE_JEU, limit=limit)
        return jsonify(jeu=QuizChallenge.CODE_JEU, parties=items)
    except (GameError, redis.RedisError) as exc:
        return error_response(exc)
