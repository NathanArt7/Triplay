"""Modèles métier des mini-jeux Typing Challenge et Quiz Challenge (Membre 4).

Implémentation conforme au diagramme de classes TriPlay :
  - Jeu (classe abstraite)
  - TypingChallenge(Jeu)
  - QuizChallenge(Jeu)
  - Question
  - Partie

Respecte les règles de gestion du cahier des charges :
  - RG03 : calcul et validation des scores côté serveur
  - RG08 : score minimal à 0 (aucun score négatif)
  - RG11 / F21 : une même partie ne peut être validée qu'une seule fois
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
import unicodedata
import uuid
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Exceptions métier
# ---------------------------------------------------------------------------

class GameError(Exception):
    """Erreur métier générique d'un mini-jeu."""

    status_code = 400


class SaisieInvalideError(GameError):
    """Données transmises par le client invalides ou suspectes (F25 / RG03)."""

    status_code = 400


class AccesRefuseError(GameError):
    """Opération non autorisée pour cet utilisateur (F25)."""

    status_code = 403


class PartieIntrouvableError(GameError):
    """Identifiant de partie inconnu ou introuvable."""

    status_code = 404


class PartieDejaValideeError(GameError):
    """Tentative de double validation d'une même partie (F21 / RG11 / T12)."""

    status_code = 409


class PartieExpireeError(GameError):
    """La fenêtre temporelle de la partie est expirée."""

    status_code = 410


# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_text(text: str) -> str:
    """Normalise les fins de ligne et variantes d'apostrophes/espaces."""
    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = (
        normalized.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u00a0", " ")
    )
    return normalized


# ---------------------------------------------------------------------------
# Entités du diagramme de classes
# ---------------------------------------------------------------------------

@dataclass
class Partie:
    """Représente une partie jouée par un utilisateur (Diagramme de classes)."""

    id: str
    jeu_id: int
    jeu_nom: str
    utilisateur_id: str
    dateDebut: datetime = field(default_factory=_utc_now)
    dateFin: Optional[datetime] = None
    scoreObtenu: int = 0
    statut: str = "en_cours"
    metadata: dict[str, Any] = field(default_factory=dict)

    STATUT_EN_COURS = "en_cours"
    STATUT_VALIDEE = "validee"
    STATUT_EXPIREE = "expiree"

    @classmethod
    def creer(
        cls,
        jeu_id: int,
        jeu_nom: str,
        utilisateur_id: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> "Partie":
        return cls(
            id=uuid.uuid4().hex,
            jeu_id=jeu_id,
            jeu_nom=jeu_nom,
            utilisateur_id=str(utilisateur_id),
            dateDebut=_utc_now(),
            dateFin=None,
            scoreObtenu=0,
            statut=cls.STATUT_EN_COURS,
            metadata=dict(metadata or {}),
        )

    def valider(
        self,
        score_obtenu: int,
        date_fin: Optional[datetime] = None,
    ) -> "Partie":
        """Valide la partie une seule fois (RG11 / F21)."""
        if self.statut == self.STATUT_VALIDEE:
            raise PartieDejaValideeError("Cette partie a déjà été validée.")
        if self.statut == self.STATUT_EXPIREE:
            raise PartieExpireeError("Cette partie a expiré.")
        self.scoreObtenu = max(0, int(score_obtenu))
        self.dateFin = date_fin or _utc_now()
        self.statut = self.STATUT_VALIDEE
        return self

    def duree_ecoulee(self, instant: Optional[datetime] = None) -> float:
        """Retourne la durée écoulée en secondes entre dateDebut et instant."""
        fin = instant or self.dateFin or _utc_now()
        delta = (fin - self.dateDebut).total_seconds()
        return max(0.0, delta)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "jeu_id": self.jeu_id,
            "jeu_nom": self.jeu_nom,
            "utilisateur_id": self.utilisateur_id,
            "dateDebut": self.dateDebut.isoformat(),
            "dateFin": self.dateFin.isoformat() if self.dateFin else None,
            "scoreObtenu": self.scoreObtenu,
            "statut": self.statut,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Partie":
        date_debut = datetime.fromisoformat(data["dateDebut"])
        if date_debut.tzinfo is None:
            date_debut = date_debut.replace(tzinfo=timezone.utc)
        raw_fin = data.get("dateFin")
        date_fin = datetime.fromisoformat(raw_fin) if raw_fin else None
        if date_fin and date_fin.tzinfo is None:
            date_fin = date_fin.replace(tzinfo=timezone.utc)
        return cls(
            id=str(data["id"]),
            jeu_id=int(data["jeu_id"]),
            jeu_nom=str(data["jeu_nom"]),
            utilisateur_id=str(data["utilisateur_id"]),
            dateDebut=date_debut,
            dateFin=date_fin,
            scoreObtenu=int(data.get("scoreObtenu", 0)),
            statut=str(data.get("statut", cls.STATUT_EN_COURS)),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class Question:
    """Question d'un Quiz Challenge (Diagramme de classes)."""

    id: int
    enonce: str
    propositions: list[str]
    bonneReponse: str
    categorie: str = "Général"
    explication: str = ""

    @property
    def bonne_reponse_index(self) -> int:
        norm_good = _normalize_text(self.bonneReponse).strip().lower()
        for idx, prop in enumerate(self.propositions):
            if _normalize_text(prop).strip().lower() == norm_good:
                return idx
        return -1

    def verifierReponse(self, reponse: Any) -> bool:
        """Vérifie si la réponse fournie (texte ou index) correspond à bonneReponse."""
        if reponse is None or isinstance(reponse, bool):
            return False

        norm_good = _normalize_text(self.bonneReponse).strip().lower()

        if isinstance(reponse, int):
            if 0 <= reponse < len(self.propositions):
                return (
                    _normalize_text(self.propositions[reponse]).strip().lower()
                    == norm_good
                )
            return False

        if isinstance(reponse, str):
            cleaned = _normalize_text(reponse).strip()
            if not cleaned:
                return False
            if cleaned.lower() == norm_good:
                return True
            # Vérification par index textuel ("0", "1", ...) uniquement si la chaîne
            # ne correspond pas littéralement à une autre proposition.
            norm_props = [
                _normalize_text(p).strip().lower() for p in self.propositions
            ]
            if cleaned.lower() not in norm_props and cleaned.isdigit():
                idx = int(cleaned)
                if 0 <= idx < len(self.propositions):
                    return norm_props[idx] == norm_good
            return False

        return False

    def resoudre_libelle_reponse(self, reponse: Any) -> Optional[str]:
        """Convertit un index ou un texte soumis en libellé lisible."""
        if reponse is None or isinstance(reponse, bool):
            return None
        if isinstance(reponse, int):
            if 0 <= reponse < len(self.propositions):
                return self.propositions[reponse]
            return f"Option #{reponse}"
        if isinstance(reponse, str):
            cleaned = reponse.strip()
            if not cleaned:
                return None
            norm_props = [
                _normalize_text(p).strip().lower() for p in self.propositions
            ]
            if _normalize_text(cleaned).lower() in norm_props:
                return self.propositions[
                    norm_props.index(_normalize_text(cleaned).lower())
                ]
            if cleaned.isdigit():
                idx = int(cleaned)
                if 0 <= idx < len(self.propositions):
                    return self.propositions[idx]
            return cleaned
        return str(reponse)

    def to_public_dict(self) -> dict[str, Any]:
        """Sérialisation sécurisée sans exposer bonneReponse (RG03)."""
        return {
            "id": self.id,
            "enonce": self.enonce,
            "propositions": list(self.propositions),
            "categorie": self.categorie,
        }


class Jeu(ABC):
    """Classe abstraite de base pour tous les mini-jeux (Diagramme de classes)."""

    def __init__(self, jeu_id: int, nom: str, duree: int) -> None:
        self.id = int(jeu_id)
        self.nom = str(nom)
        self.duree = int(duree)

    def demarrer(
        self,
        utilisateur_id: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Partie:
        """Crée et initialise une nouvelle Partie pour ce jeu."""
        return Partie.creer(
            jeu_id=self.id,
            jeu_nom=self.nom,
            utilisateur_id=str(utilisateur_id),
            metadata=metadata,
        )

    @abstractmethod
    def calculerScore(self, *args: Any, **kwargs: Any) -> int:
        """Calcule et retourne le score validé côté serveur (RG03)."""


class TypingChallenge(Jeu):
    """Mini-jeu Typing Challenge (F07, F08, T04)."""

    JEU_ID = 2
    NOM = "Typing Challenge"
    CODE_JEU = "typing"
    DUREE_PAR_DEFAUT = 60
    SCORE_MAX = 100
    VITESSE_CIBLE_MPM = 60.0
    VITESSE_MAX_HUMAINE_MPM = 220.0
    TOLERANCE_RESEAU_SEC = 15.0

    def __init__(
        self,
        jeu_id: int = JEU_ID,
        nom: str = NOM,
        duree: int = DUREE_PAR_DEFAUT,
    ) -> None:
        super().__init__(jeu_id=jeu_id, nom=nom, duree=duree)
        self.vitesse: float = 0.0
        self.precision: float = 0.0
        self.dernier_detail: dict[str, Any] = {}

    def demarrer(
        self,
        utilisateur_id: str,
        text_item: dict[str, Any],
    ) -> Partie:
        """Démarre une partie de Typing Challenge avec un texte de référence."""
        metadata = {
            "text_id": text_item["id"],
            "categorie": text_item.get("categorie", "Général"),
            "texte_reference": text_item["texte"],
            "duree_max": self.duree,
        }
        return super().demarrer(utilisateur_id=utilisateur_id, metadata=metadata)

    def calculerScore(
        self,
        texte_reference: str,
        texte_saisi: str,
        duree_ecoulee: float,
    ) -> int:
        """Calcule le score côté serveur à partir de la vitesse et de la précision.

        Barème (Section 3.1 / F08) :
          - Durée : 60 secondes
          - Maximum : 100 points, minimum : 0 point
          - Vitesse nette (MPM) = (caractères corrects / 5) / (durée_calcul / 60)
          - Précision (%) = (caractères corrects / caractères saisis) * 100
          - Score = arrondi((vitesse / 60) * 100 * (précision / 100)), borné à [0, 100]
          - Anti-triche : un texte non achevé est rapporté sur la durée complète (60 s)
            pour éviter de gonfler artificiellement la vitesse en arrêtant tôt, et une
            vitesse surhumaine (> 220 MPM sur >= 30 caractères) est rejetée (copier-coller).
        """
        if not isinstance(texte_reference, str) or not texte_reference.strip():
            raise SaisieInvalideError("Texte de référence invalide.")
        if not isinstance(texte_saisi, str):
            raise SaisieInvalideError("Le texte saisi doit être une chaîne de caractères.")

        try:
            duree_val = float(duree_ecoulee)
        except (TypeError, ValueError) as exc:
            raise SaisieInvalideError("Durée invalide.") from exc

        if duree_val < 0:
            raise SaisieInvalideError("La durée ne peut pas être négative.")

        ref_norm = _normalize_text(texte_reference)
        typed_norm = _normalize_text(texte_saisi)

        max_allowed_len = len(ref_norm) * 2 + 50
        if len(typed_norm) > max_allowed_len:
            raise SaisieInvalideError(
                "Le texte saisi dépasse la longueur maximale autorisée."
            )

        total_saisis = len(typed_norm)
        longueur_reference = len(ref_norm)

        if total_saisis == 0:
            self.vitesse = 0.0
            self.precision = 0.0
            self.dernier_detail = {
                "score": 0,
                "vitesse": 0.0,
                "precision": 0.0,
                "caracteres_corrects": 0,
                "caracteres_saisis": 0,
                "caracteres_reference": longueur_reference,
                "erreurs": 0,
                "progression": 0.0,
                "texte_complet": False,
                "duree_effective": round(min(duree_val, float(self.duree)), 2),
            }
            return 0

        # Détection serveur anti copier-coller (RG03)
        duree_reelle = max(duree_val, 0.1)
        vitesse_brute_mpm = (total_saisis / 5.0) / (duree_reelle / 60.0)
        if total_saisis >= 30 and (
            duree_val < 2.0 or vitesse_brute_mpm > self.VITESSE_MAX_HUMAINE_MPM
        ):
            raise SaisieInvalideError(
                "Vitesse de saisie anormale détectée : le copier-coller n'est pas autorisé."
            )

        caracteres_corrects = sum(
            1 for a, b in zip(typed_norm, ref_norm) if a == b
        )
        erreurs = total_saisis - caracteres_corrects
        precision_ratio = caracteres_corrects / total_saisis
        precision_pct = round(precision_ratio * 100.0, 1)

        texte_complet = total_saisis >= longueur_reference
        duree_effective = min(max(duree_val, 1.0), float(self.duree))
        duree_calcul = (
            max(3.0, duree_effective) if texte_complet else float(self.duree)
        )

        vitesse_mpm = round(
            (caracteres_corrects / 5.0) / (duree_calcul / 60.0), 1
        )
        progression = round(
            min(100.0, (min(total_saisis, longueur_reference) / longueur_reference) * 100.0),
            1,
        )

        score_brut = (
            (vitesse_mpm / self.VITESSE_CIBLE_MPM)
            * self.SCORE_MAX
            * precision_ratio
        )
        score = max(0, min(self.SCORE_MAX, round(score_brut)))

        self.vitesse = vitesse_mpm
        self.precision = precision_pct
        self.dernier_detail = {
            "score": score,
            "vitesse": vitesse_mpm,
            "precision": precision_pct,
            "caracteres_corrects": caracteres_corrects,
            "caracteres_saisis": total_saisis,
            "caracteres_reference": longueur_reference,
            "erreurs": erreurs,
            "progression": progression,
            "texte_complet": texte_complet,
            "duree_effective": round(duree_effective, 2),
        }
        return score


class QuizChallenge(Jeu):
    """Mini-jeu Quiz Challenge (F09, F10, T05)."""

    JEU_ID = 3
    NOM = "Quiz Challenge"
    CODE_JEU = "quiz"
    DUREE_PAR_DEFAUT = 0
    NB_QUESTIONS = 10
    POINTS_BONNE_REPONSE = 10
    PENALITE_MAUVAISE_REPONSE = -5
    SCORE_MIN = 0
    SCORE_MAX = 100

    def __init__(
        self,
        questions: Optional[list[Question]] = None,
        jeu_id: int = JEU_ID,
        nom: str = NOM,
        duree: int = DUREE_PAR_DEFAUT,
    ) -> None:
        super().__init__(jeu_id=jeu_id, nom=nom, duree=duree)
        self.questions: list[Question] = list(questions or [])
        self.dernier_detail: dict[str, Any] = {}

    def demarrer(
        self,
        utilisateur_id: str,
        questions: Optional[list[Question]] = None,
    ) -> Partie:
        """Démarre une partie de Quiz avec la liste ordonnée de questions."""
        if questions is not None:
            self.questions = list(questions)
        if not self.questions:
            raise SaisieInvalideError("Aucune question disponible pour le quiz.")
        metadata = {
            "question_ids": [q.id for q in self.questions],
            "nb_questions": len(self.questions),
        }
        return super().demarrer(utilisateur_id=utilisateur_id, metadata=metadata)

    def _normaliser_reponses(self, reponses: Any) -> dict[int, Any]:
        """Accepte un dict {question_id: val}, une liste d'objets ou une liste positionnelle."""
        if reponses is None:
            raise SaisieInvalideError("Le champ 'reponses' est obligatoire.")

        mapping: dict[int, Any] = {}

        if isinstance(reponses, dict):
            for key, value in reponses.items():
                try:
                    q_id = int(key)
                except (TypeError, ValueError) as exc:
                    raise SaisieInvalideError(
                        f"Identifiant de question invalide : {key!r}"
                    ) from exc
                mapping[q_id] = value
            return mapping

        if isinstance(reponses, list):
            if not reponses:
                return mapping
            if all(isinstance(item, dict) for item in reponses):
                for item in reponses:
                    if "question_id" not in item:
                        raise SaisieInvalideError(
                            "Chaque entrée doit contenir 'question_id'."
                        )
                    try:
                        q_id = int(item["question_id"])
                    except (TypeError, ValueError) as exc:
                        raise SaisieInvalideError(
                            f"Identifiant de question invalide : {item['question_id']!r}"
                        ) from exc
                    mapping[q_id] = item.get("reponse", item.get("answer"))
                return mapping

            if len(reponses) > len(self.questions):
                raise SaisieInvalideError(
                    "Trop de réponses fournies pour cette partie."
                )
            for idx, value in enumerate(reponses):
                mapping[self.questions[idx].id] = value
            return mapping

        raise SaisieInvalideError(
            "Format de réponses invalide (objet ou liste attendu)."
        )

    def calculerScore(self, reponses: Any) -> int:
        """Calcule le score côté serveur : +10 bonne réponse, -5 mauvaise, min 0.

        Barème (Section 3.1 / F10 / T05 / RG08) :
          - 10 questions
          - +10 points par bonne réponse
          - -5 points par mauvaise réponse
          - 0 point si sans réponse
          - Minimum par partie : 0 point (jamais négatif)
        """
        if not self.questions:
            raise SaisieInvalideError("Aucune question associée à cette partie.")

        reponses_map = self._normaliser_reponses(reponses)
        ids_attendus = {q.id for q in self.questions}
        ids_inconnus = set(reponses_map.keys()) - ids_attendus
        if ids_inconnus:
            raise SaisieInvalideError(
                f"Questions inconnues pour cette partie : {sorted(ids_inconnus)}"
            )

        bonnes_reponses = 0
        mauvaises_reponses = 0
        sans_reponse = 0
        corrections: list[dict[str, Any]] = []

        for question in self.questions:
            soumise = reponses_map.get(question.id)
            est_vide = soumise is None or (
                isinstance(soumise, str) and not soumise.strip()
            )
            if est_vide:
                sans_reponse += 1
                est_correcte = False
                points_question = 0
            elif question.verifierReponse(soumise):
                bonnes_reponses += 1
                est_correcte = True
                points_question = self.POINTS_BONNE_REPONSE
            else:
                mauvaises_reponses += 1
                est_correcte = False
                points_question = self.PENALITE_MAUVAISE_REPONSE

            corrections.append(
                {
                    "question_id": question.id,
                    "enonce": question.enonce,
                    "categorie": question.categorie,
                    "propositions": list(question.propositions),
                    "reponse_joueur": question.resoudre_libelle_reponse(soumise),
                    "bonne_reponse": question.bonneReponse,
                    "bonne_reponse_index": question.bonne_reponse_index,
                    "est_correcte": est_correcte,
                    "sans_reponse": est_vide,
                    "points": points_question,
                    "explication": question.explication,
                }
            )

        points_positifs = bonnes_reponses * self.POINTS_BONNE_REPONSE
        penalites = mauvaises_reponses * self.PENALITE_MAUVAISE_REPONSE
        score_brut = points_positifs + penalites
        score_max_possible = len(self.questions) * self.POINTS_BONNE_REPONSE
        score_final = max(self.SCORE_MIN, min(score_max_possible, score_brut))

        self.dernier_detail = {
            "score": score_final,
            "score_brut": score_brut,
            "score_plancher_applique": score_brut < self.SCORE_MIN,
            "nb_questions": len(self.questions),
            "bonnes_reponses": bonnes_reponses,
            "mauvaises_reponses": mauvaises_reponses,
            "sans_reponse": sans_reponse,
            "points_positifs": points_positifs,
            "penalites": penalites,
            "corrections": corrections,
        }
        return score_final
