"""Banque de textes de référence pour le Typing Challenge (F07-F08).

Chaque texte fait entre 220 et 300 caractères afin d'offrir un défi équilibré
sur 60 secondes (barème 0 à 100 points selon la vitesse et la précision).
"""
from __future__ import annotations

import random
from typing import Any, Optional

TYPING_TEXTS: list[dict[str, Any]] = [
    {
        "id": 1,
        "titre": "Précision et régularité",
        "categorie": "Général",
        "texte": (
            "Chaque partie est une nouvelle occasion de progresser. Concentrez-vous sur le texte, "
            "gardez un rythme régulier et privilégiez la précision. Avec un peu de pratique, vous "
            "irez plus vite tout en faisant moins d'erreurs. Le score récompense votre vitesse et "
            "votre exactitude."
        ),
    },
    {
        "id": 2,
        "titre": "Redis et les ensembles triés",
        "categorie": "Redis & Big Data",
        "texte": (
            "Redis stocke les données directement en mémoire vive afin d'offrir des temps de réponse "
            "de l'ordre de la microseconde. Grâce aux ensembles triés, chaque joueur possède un score "
            "numérique qui met automatiquement à jour sa position dans le classement général."
        ),
    },
    {
        "id": 3,
        "titre": "Architecture monothread",
        "categorie": "Redis & Big Data",
        "texte": (
            "La boucle d'événements de Redis traite les commandes les unes après les autres sur un "
            "fil d'exécution principal. Cette approche évite la plupart des verrous complexes et "
            "garantit des opérations rapides, simples et prévisibles sur les structures en mémoire."
        ),
    },
    {
        "id": 4,
        "titre": "Persistance RDB et AOF",
        "categorie": "Redis & Big Data",
        "texte": (
            "Pour protéger les données contre une panne, Redis combine les instantanés RDB et le "
            "journal AOF. Tandis que RDB sauvegarde une image compacte à intervalles réguliers, "
            "AOF enregistre chaque commande d'écriture afin de limiter toute perte d'information."
        ),
    },
    {
        "id": 5,
        "titre": "Sécurité côté serveur",
        "categorie": "Informatique & Web",
        "texte": (
            "Dans une application web fiable, le navigateur affiche l'interface mais ne décide jamais "
            "seul des points attribués. Le serveur Flask vérifie les données reçues, calcule le "
            "résultat officiel puis met à jour le classement de manière atomique dans Redis."
        ),
    },
    {
        "id": 6,
        "titre": "L'esprit du développement",
        "categorie": "Informatique & Web",
        "texte": (
            "Écrire un code propre demande de la méthode, des tests réguliers et une communication "
            "claire au sein de l'équipe. Un bon module reste lisible, facile à intégrer et résiste "
            "aux erreurs de saisie comme aux tentatives de double soumission."
        ),
    },
    {
        "id": 7,
        "titre": "Énergie de Lomé",
        "categorie": "Culture & Togo",
        "texte": (
            "Entre la brise de l'océan Atlantique et l'animation de ses boulevards, Lomé incarne "
            "un carrefour dynamique d'échanges et d'innovation. Les étudiants en génie logiciel "
            "y imaginent chaque jour des solutions numériques utiles, rapides et accessibles à tous."
        ),
    },
    {
        "id": 8,
        "titre": "Haute disponibilité et Cluster",
        "categorie": "Redis & Big Data",
        "texte": (
            "Lorsque le trafic augmente fortement, Redis Sentinel assure le basculement automatique "
            "vers une réplique disponible, tandis que Redis Cluster répartit les clés sur seize mille "
            "trois cent quatre-vingt-quatre emplacements de hachage entre plusieurs serveurs."
        ),
    },
    {
        "id": 9,
        "titre": "Maîtriser le clavier",
        "categorie": "Général",
        "texte": (
            "Une saisie fluide repose sur la posture, le calme et l'anticipation du mot suivant. "
            "Inutile de précipiter les frappes si les fautes s'accumulent : corriger un caractère "
            "coûte souvent plus de temps que maintenir une cadence stable et maîtrisée."
        ),
    },
    {
        "id": 10,
        "titre": "Les Hashes dans TriPlay",
        "categorie": "Redis & Big Data",
        "texte": (
            "Dans TriPlay, chaque profil utilisateur est conservé sous forme de Hash Redis contenant "
            "ses scores par jeu. Une seule transaction met ensuite à jour son total cumulé et son "
            "rang dans le classement global sans risque d'incohérence entre les deux structures."
        ),
    },
]

_TEXTS_BY_ID: dict[int, dict[str, Any]] = {item["id"]: item for item in TYPING_TEXTS}


def get_all_texts() -> list[dict[str, Any]]:
    """Retourne tous les textes disponibles pour le Typing Challenge."""
    return [dict(item) for item in TYPING_TEXTS]


def get_text_by_id(text_id: int) -> Optional[dict[str, Any]]:
    """Retourne un texte précis par son identifiant."""
    item = _TEXTS_BY_ID.get(int(text_id))
    return dict(item) if item else None


def get_categories() -> list[dict[str, Any]]:
    """Retourne la liste des catégories de textes disponibles et leur effectif."""
    counts: dict[str, int] = {}
    for item in TYPING_TEXTS:
        cat = item["categorie"]
        counts[cat] = counts.get(cat, 0) + 1
    return [{"nom": nom, "nombre": nb} for nom, nb in sorted(counts.items())]


def get_random_text(categorie: Optional[str] = None) -> dict[str, Any]:
    """Sélectionne aléatoirement un texte, éventuellement filtré par catégorie."""
    pool = TYPING_TEXTS
    if categorie and categorie.strip().lower() not in ("toutes", "all", ""):
        target = categorie.strip().lower()
        filtered = [t for t in TYPING_TEXTS if t["categorie"].lower() == target]
        if filtered:
            pool = filtered
    return dict(random.choice(pool))
