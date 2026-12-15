"""Typing Challenge (Membre 4) — F07, F08, F11-F13, F21, RG02-RG04, RG08, RG11, T04, T12.

Routes exposées (prefix `/games/typing`) :
  - GET  /games/typing/ping     : sonde de santé du module
  - GET  /games/typing/         : page web interactive du Typing Challenge
  - GET  /games/typing/texts    : catégories de textes disponibles
  - POST /games/typing/start    : démarre une Partie côté serveur et renvoie le texte
  - POST /games/typing/submit   : valide le texte saisi, calcule le score (vitesse + précision)
                                  et appelle `services.scores.submit_score(user_id, "typing", points)`
  - GET  /games/typing/history  : historique récent des parties du joueur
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
from games.data.typing_texts import (
    get_categories,
    get_random_text,
    get_text_by_id,
)
from games.models import (
    AccesRefuseError,
    GameError,
    Partie,
    PartieDejaValideeError,
    PartieExpireeError,
    PartieIntrouvableError,
    SaisieInvalideError,
    TypingChallenge,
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

bp = Blueprint("typing_game", __name__, url_prefix="/games/typing")

# Fenêtre maximale tolérée entre /start et /submit avant expiration de la partie
MAX_SESSION_DELAY_SECONDS = TypingChallenge.DUREE_PAR_DEFAUT + 300


@bp.route("/ping")
def ping():
    return jsonify(module="typing", status="ok")


@bp.route("")
@bp.route("/")
def play_page():
    """Affiche l'interface web interactive du Typing Challenge."""
    user = get_current_user_context()
    return render_template(
        "games/typing.html",
        user=user,
        categories=get_categories(),
        duration=TypingChallenge.DUREE_PAR_DEFAUT,
        max_score=TypingChallenge.SCORE_MAX,
    )


@bp.route("/texts", methods=["GET"])
def list_text_categories():
    """Retourne les catégories de textes disponibles pour le Typing Challenge."""
    return jsonify(
        categories=get_categories(),
        duree=TypingChallenge.DUREE_PAR_DEFAUT,
        score_max=TypingChallenge.SCORE_MAX,
    )


@bp.route("/start", methods=["POST"])
def start_typing():
    """Démarre une nouvelle partie de Typing Challenge côté serveur."""
    user_id, auth_err = require_authenticated_user()
    if auth_err:
        return auth_err

    payload, json_err = get_json_payload(optional=True)
    if json_err:
        return json_err
    assert payload is not None

    try:
        text_id = payload.get("text_id")
        categorie = payload.get("categorie")

        if text_id is not None:
            try:
                text_item = get_text_by_id(int(text_id))
            except (TypeError, ValueError) as exc:
                raise SaisieInvalideError("Identifiant de texte invalide.") from exc
            if text_item is None:
                raise SaisieInvalideError("Texte de référence introuvable.")
        else:
            text_item = get_random_text(categorie=categorie)

        challenge = TypingChallenge()
        partie = challenge.demarrer(utilisateur_id=user_id, text_item=text_item)
        save_new_partie(partie, game=TypingChallenge.CODE_JEU)

        return (
            jsonify(
                partie_id=partie.id,
                jeu=TypingChallenge.CODE_JEU,
                text_id=text_item["id"],
                titre=text_item["titre"],
                categorie=text_item["categorie"],
                texte=text_item["texte"],
                duree=challenge.duree,
                score_max=challenge.SCORE_MAX,
                date_debut=partie.dateDebut.isoformat(),
            ),
            201,
        )
    except (GameError, redis.RedisError) as exc:
        return error_response(exc)


@bp.route("/submit", methods=["POST"])
def submit_typing():
    """Valide une partie de Typing Challenge côté serveur et enregistre le score dans Redis.

    Contrat API (API_CONTRACT.md) :
      Entrée JSON : { "partie_id"?: "...", "texte_saisi": "...", "duree"?: 45 }
      (Accepte aussi les alias "texte" / "typed_text" pour faciliter l'intégration frontend.)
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
        raw_texte = payload.get("texte_saisi")
        if raw_texte is None:
            raw_texte = payload.get("texte", payload.get("typed_text"))
        if raw_texte is None or not isinstance(raw_texte, str):
            raise SaisieInvalideError(
                "Le champ 'texte_saisi' (chaîne de caractères) est obligatoire."
            )

        # Validation optionnelle du champ 'duree' s'il est fourni (jamais cru aveuglément)
        if "duree" in payload and payload["duree"] is not None:
            try:
                client_duree = float(payload["duree"])
            except (TypeError, ValueError) as exc:
                raise SaisieInvalideError("Le champ 'duree' doit être numérique.") from exc
            if client_duree < 0:
                raise SaisieInvalideError("La durée ne peut pas être négative.")

        partie_id = payload.get("partie_id")
        if partie_id is not None:
            partie_id = str(partie_id).strip()
        if not partie_id:
            partie_id = get_active_partie_id(TypingChallenge.CODE_JEU, user_id)
        if not partie_id:
            raise SaisieInvalideError(
                "Aucune partie de Typing Challenge en cours. Démarrez d'abord une partie."
            )

        partie = get_partie(partie_id)
        if partie is None:
            raise PartieIntrouvableError("Partie introuvable ou expirée.")
        if partie.utilisateur_id != user_id:
            raise AccesRefuseError("Vous ne pouvez pas valider la partie d'un autre joueur.")
        if partie.jeu_nom != TypingChallenge.NOM:
            raise SaisieInvalideError("Cette partie ne correspond pas au Typing Challenge.")
        if partie.statut == Partie.STATUT_VALIDEE:
            raise PartieDejaValideeError("Cette partie a déjà été validée.")

        duree_serveur = partie.duree_ecoulee()
        if duree_serveur > MAX_SESSION_DELAY_SECONDS:
            raise PartieExpireeError(
                "Le délai de soumission pour cette partie est expiré."
            )

        # Verrou atomique SET NX : garantit qu'une partie ne sera jamais comptée 2 fois (F21/T12)
        if not claim_validation_lock(partie.id):
            raise PartieDejaValideeError("Cette partie a déjà été validée.")
        lock_acquired = True

        texte_reference = partie.metadata.get("texte_reference", "")
        duree_max = int(partie.metadata.get("duree_max", TypingChallenge.DUREE_PAR_DEFAUT))

        challenge = TypingChallenge(duree=duree_max)
        points = challenge.calculerScore(
            texte_reference=texte_reference,
            texte_saisi=raw_texte,
            duree_ecoulee=duree_serveur,
        )

        partie.valider(points)
        snapshot = record_validated_score(user_id, TypingChallenge.CODE_JEU, points)

        detail = challenge.dernier_detail
        save_validated_partie(
            partie=partie,
            game=TypingChallenge.CODE_JEU,
            summary={
                "text_id": partie.metadata.get("text_id"),
                "categorie": partie.metadata.get("categorie"),
                "vitesse": detail["vitesse"],
                "precision": detail["precision"],
                "caracteres_corrects": detail["caracteres_corrects"],
                "erreurs": detail["erreurs"],
                "duree_effective": detail["duree_effective"],
            },
        )
        lock_acquired = False  # Verrou définitivement conservé pour bloquer les doublons

        return (
            jsonify(
                partie_id=partie.id,
                jeu=TypingChallenge.CODE_JEU,
                points=points,
                score=points,
                score_max=challenge.SCORE_MAX,
                vitesse=detail["vitesse"],
                precision=detail["precision"],
                caracteres_corrects=detail["caracteres_corrects"],
                caracteres_saisis=detail["caracteres_saisis"],
                caracteres_reference=detail["caracteres_reference"],
                erreurs=detail["erreurs"],
                progression=detail["progression"],
                texte_complet=detail["texte_complet"],
                duree_effective=detail["duree_effective"],
                typing_score=snapshot["game_score"],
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
def typing_history():
    """Retourne les dernières parties validées du joueur au Typing Challenge."""
    user_id, auth_err = require_authenticated_user()
    if auth_err:
        return auth_err

    limit = request.args.get("limit", 10, type=int)
    try:
        items = get_user_game_history(user_id, TypingChallenge.CODE_JEU, limit=limit)
        return jsonify(jeu=TypingChallenge.CODE_JEU, parties=items)
    except (GameError, redis.RedisError) as exc:
        return error_response(exc)
