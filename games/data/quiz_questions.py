"""Banque de questions pour le Quiz Challenge (F09-F10).

32 questions variées en français réparties en 4 thèmes :
  - Redis & Big Data (en lien direct avec l'exposé et le projet TriPlay)
  - Informatique & Web
  - Culture & Togo
  - Sciences & Logique

Les bonnes réponses ne sont jamais exposées avant la soumission serveur (RG03).
"""
from __future__ import annotations

import random
from typing import Optional

from games.models import Question

QUIZ_QUESTIONS: list[Question] = [
    # --- Redis & Big Data (12 questions) ---
    Question(
        id=1,
        enonce="Quelle structure de données Redis est idéale pour gérer le classement global de TriPlay ?",
        propositions=["List", "Sorted Set (ZSET)", "HyperLogLog", "Bitmap"],
        bonneReponse="Sorted Set (ZSET)",
        categorie="Redis & Big Data",
        explication="Les Sorted Sets associent chaque membre à un score numérique et maintiennent automatiquement le tri.",
    ),
    Question(
        id=2,
        enonce="Quelle commande Redis permet d'augmenter ou de diminuer le score d'un joueur dans un Sorted Set ?",
        propositions=["HINCRBY", "ZINCRBY", "LPUSH", "SADD"],
        bonneReponse="ZINCRBY",
        categorie="Redis & Big Data",
        explication="ZINCRBY accepte une valeur positive pour ajouter des points ou négative pour en retirer.",
    ),
    Question(
        id=3,
        enonce="Quelle commande récupère les meilleurs joueurs du classement du score le plus élevé au plus faible ?",
        propositions=["ZREVRANGE", "ZRANGEBYLEX", "HGETALL", "LRANGE"],
        bonneReponse="ZREVRANGE",
        categorie="Redis & Big Data",
        explication="ZREVRANGE retourne les membres d'un Sorted Set par ordre décroissant de score.",
    ),
    Question(
        id=4,
        enonce="Quelle commande permet de connaître la position (le rang) d'un joueur dans l'ordre décroissant ?",
        propositions=["ZCARD", "ZSCORE", "ZREVRANK", "ZREM"],
        bonneReponse="ZREVRANK",
        categorie="Redis & Big Data",
        explication="ZREVRANK renvoie le rang (indexé à partir de 0) du membre dans l'ordre décroissant.",
    ),
    Question(
        id=5,
        enonce="Quelle structure Redis est utilisée dans TriPlay pour stocker les champs d'un profil joueur (user:<id>) ?",
        propositions=["Hash", "Stream", "Set", "String simple"],
        bonneReponse="Hash",
        categorie="Redis & Big Data",
        explication="Un Hash regroupe plusieurs couples champ-valeur (nom, email, click_score, typing_score, quiz_score) sous une même clé.",
    ),
    Question(
        id=6,
        enonce="Que signifie le sigle TTL dans Redis ?",
        propositions=[
            "Total Transaction Limit",
            "Time To Live",
            "Transfer Table Log",
            "Thread Task Loop",
        ],
        bonneReponse="Time To Live",
        categorie="Redis & Big Data",
        explication="Le TTL définit la durée de vie d'une clé avant sa suppression automatique.",
    ),
    Question(
        id=7,
        enonce="Quelle est la principale différence entre la persistance RDB et la persistance AOF ?",
        propositions=[
            "RDB sauvegarde des instantanés, AOF journalise chaque commande d'écriture",
            "RDB fonctionne uniquement dans le cloud, AOF uniquement en local",
            "AOF ne peut pas restaurer la base après un redémarrage",
            "RDB stocke uniquement les Sorted Sets",
        ],
        bonneReponse="RDB sauvegarde des instantanés, AOF journalise chaque commande d'écriture",
        categorie="Redis & Big Data",
        explication="RDB crée un fichier binaire dump.rdb périodique, alors qu'AOF enregistre les opérations d'écriture dans appendonly.aof.",
    ),
    Question(
        id=8,
        enonce="Combien d'emplacements de hachage (Hash Slots) utilise Redis Cluster pour répartir les données ?",
        propositions=["1 024", "4 096", "16 384", "65 536"],
        bonneReponse="16 384",
        categorie="Redis & Big Data",
        explication="Redis Cluster partitionne l'espace des clés en exactement 16 384 hash slots.",
    ),
    Question(
        id=9,
        enonce="Quel composant Redis surveille le serveur maître et déclenche un basculement automatique (Failover) en cas de panne ?",
        propositions=["Redis Sentinel", "Redis Pipeline", "Redis Pub/Sub", "Redis Streams"],
        bonneReponse="Redis Sentinel",
        categorie="Redis & Big Data",
        explication="Redis Sentinel détecte la panne du nœud maître et promeut automatiquement une réplique.",
    ),
    Question(
        id=10,
        enonce="Quelle structure probabiliste de Redis estime le nombre d'éléments uniques avec environ 12 Ko de mémoire ?",
        propositions=["Bitmap", "HyperLogLog", "Sorted Set", "Hash"],
        bonneReponse="HyperLogLog",
        categorie="Redis & Big Data",
        explication="HyperLogLog estime la cardinalité d'ensembles très volumineux avec une erreur standard d'environ 0,81 %.",
    ),
    Question(
        id=11,
        enonce="Quelle politique d'éviction Redis refuse les nouvelles écritures par défaut lorsque la mémoire maximale est atteinte ?",
        propositions=["allkeys-lru", "volatile-ttl", "noeviction", "allkeys-random"],
        bonneReponse="noeviction",
        categorie="Redis & Big Data",
        explication="Par défaut, la politique noeviction renvoie une erreur plutôt que de supprimer des clés existantes.",
    ),
    Question(
        id=12,
        enonce="Quelle option AOF offre le meilleur compromis courant entre performances et durabilité ?",
        propositions=[
            "appendfsync everysec",
            "appendfsync never",
            "appendfsync hourly",
            "appendfsync none",
        ],
        bonneReponse="appendfsync everysec",
        categorie="Redis & Big Data",
        explication="appendfsync everysec synchronise le journal sur disque environ une fois par seconde.",
    ),
    # --- Informatique & Web (8 questions) ---
    Question(
        id=13,
        enonce="Pourquoi les scores doivent-ils toujours être calculés côté serveur selon la règle RG03 ?",
        propositions=[
            "Parce que JavaScript ne sait pas faire d'additions",
            "Pour empêcher la triche par modification des données dans le navigateur",
            "Pour ralentir volontairement l'affichage",
            "Pour éviter d'utiliser le protocole HTTP",
        ],
        bonneReponse="Pour empêcher la triche par modification des données dans le navigateur",
        categorie="Informatique & Web",
        explication="Tout code côté client peut être inspecté ou altéré ; seule la validation serveur garantit l'intégrité des scores.",
    ),
    Question(
        id=14,
        enonce="Quel code HTTP indique un conflit, par exemple lors d'une tentative de double validation d'une même partie ?",
        propositions=["200 OK", "201 Created", "409 Conflict", "503 Service Unavailable"],
        bonneReponse="409 Conflict",
        categorie="Informatique & Web",
        explication="Le statut 409 Conflict signale que la requête entre en conflit avec l'état actuel de la ressource.",
    ),
    Question(
        id=15,
        enonce="Dans Flask, quel objet permet d'organiser une application en modules indépendants (auth, games, leaderboard) ?",
        propositions=["Blueprint", "Decorator", "Middleware", "Serializer"],
        bonneReponse="Blueprint",
        categorie="Informatique & Web",
        explication="Les Blueprints Flask regroupent des routes et des vues modulaires ensuite enregistrées sur l'application.",
    ),
    Question(
        id=16,
        enonce="Comment doivent être stockés les mots de passe des utilisateurs dans une application web sécurisée ?",
        propositions=[
            "En texte clair dans le Hash Redis",
            "Sous forme d'un hachage sécurisé avec sel",
            "Dans un commentaire HTML caché",
            "Dans l'URL de connexion",
        ],
        bonneReponse="Sous forme d'un hachage sécurisé avec sel",
        categorie="Informatique & Web",
        explication="Un hachage cryptographique salé (bcrypt, scrypt, Argon2, PBKDF2) protège les mots de passe même en cas de fuite.",
    ),
    Question(
        id=17,
        enonce="Quelle commande Git permet de fusionner une branche de travail dans la branche courante ?",
        propositions=["git clone", "git merge", "git status", "git init"],
        bonneReponse="git merge",
        categorie="Informatique & Web",
        explication="git merge intègre l'historique d'une autre branche dans la branche actuellement active.",
    ),
    Question(
        id=18,
        enonce="Que permet le mécanisme de transaction Redis (MULTI / EXEC) via un pipeline redis-py ?",
        propositions=[
            "Exécuter plusieurs commandes de manière atomique pour préserver la cohérence",
            "Compresser les images PNG du site web",
            "Remplacer complètement HTTPS",
            "Traduire du Python en JavaScript",
        ],
        bonneReponse="Exécuter plusieurs commandes de manière atomique pour préserver la cohérence",
        categorie="Informatique & Web",
        explication="MULTI/EXEC garantit que la mise à jour du score du jeu et celle du classement global restent cohérentes.",
    ),
    Question(
        id=19,
        enonce="Quel format léger d'échange de données est utilisé entre le navigateur et les routes API de TriPlay ?",
        propositions=["JSON", "BMP", "MP3", "PDF"],
        bonneReponse="JSON",
        categorie="Informatique & Web",
        explication="JSON (JavaScript Object Notation) est le format standard des échanges REST avec Flask.",
    ),
    Question(
        id=20,
        enonce="Où doivent être stockées les informations sensibles comme REDIS_URL et SECRET_KEY ?",
        propositions=[
            "En dur dans le code JavaScript public",
            "Dans des variables d'environnement (.env hors Git)",
            "Dans le titre de la page HTML",
            "Dans un fichier README public",
        ],
        bonneReponse="Dans des variables d'environnement (.env hors Git)",
        categorie="Informatique & Web",
        explication="Stocker les secrets dans des variables d'environnement évite de les exposer dans le dépôt Git.",
    ),
    # --- Culture & Togo (6 questions) ---
    Question(
        id=21,
        enonce="Quelle est la capitale du Togo ?",
        propositions=["Lomé", "Kara", "Atakpamé", "Sokodé"],
        bonneReponse="Lomé",
        categorie="Culture & Togo",
        explication="Lomé est la capitale politique, économique et portuaire du Togo.",
    ),
    Question(
        id=22,
        enonce="Que signifie le sigle IAI-TOGO ?",
        propositions=[
            "Institut Africain d'Informatique – Représentation du Togo",
            "Institut des Algorithmes Internationaux du Togo",
            "Initiative Académique pour l'Internet au Togo",
            "Institut d'Architecture Industrielle du Togo",
        ],
        bonneReponse="Institut Africain d'Informatique – Représentation du Togo",
        categorie="Culture & Togo",
        explication="L'IAI-TOGO forme des ingénieurs et techniciens supérieurs en informatique à Lomé.",
    ),
    Question(
        id=23,
        enonce="Quel océan borde la côte sud du Togo ?",
        propositions=["Océan Indien", "Océan Atlantique", "Océan Pacifique", "Océan Arctique"],
        bonneReponse="Océan Atlantique",
        categorie="Culture & Togo",
        explication="Le Togo possède une façade maritime sur le golfe de Guinée, dans l'océan Atlantique.",
    ),
    Question(
        id=24,
        enonce="Quelle est la devise nationale de la République Togolaise ?",
        propositions=[
            "Union – Discipline – Travail",
            "Travail – Liberté – Patrie",
            "Fraternité – Justice – Travail",
            "Unité – Progrès – Justice",
        ],
        bonneReponse="Travail – Liberté – Patrie",
        categorie="Culture & Togo",
        explication="La devise officielle du Togo est « Travail – Liberté – Patrie ».",
    ),
    Question(
        id=25,
        enonce="Dans quelle région du Togo se situe le mont Agou, point culminant du pays ?",
        propositions=["Région des Plateaux", "Région des Savanes", "Région de la Kara", "Région Centrale"],
        bonneReponse="Région des Plateaux",
        categorie="Culture & Togo",
        explication="Le mont Agou culmine à 986 mètres dans la région des Plateaux, près de Kpalimé.",
    ),
    Question(
        id=26,
        enonce="Combien de régions administratives compte le Togo ?",
        propositions=["3", "5", "7", "10"],
        bonneReponse="5",
        categorie="Culture & Togo",
        explication="Le Togo est divisé en 5 régions : Maritime, Plateaux, Centrale, Kara et Savanes.",
    ),
    # --- Sciences & Logique (6 questions) ---
    Question(
        id=27,
        enonce="Combien font 7 × 8 ?",
        propositions=["54", "56", "64", "48"],
        bonneReponse="56",
        categorie="Sciences & Logique",
        explication="7 multiplié par 8 est égal à 56.",
    ),
    Question(
        id=28,
        enonce="Quelle planète du système solaire est surnommée la planète rouge ?",
        propositions=["Vénus", "Jupiter", "Mars", "Mercure"],
        bonneReponse="Mars",
        categorie="Sciences & Logique",
        explication="La couleur rougeâtre de Mars provient de l'oxyde de fer présent à sa surface.",
    ),
    Question(
        id=29,
        enonce="Combien de côtés possède un hexagone ?",
        propositions=["5", "6", "7", "8"],
        bonneReponse="6",
        categorie="Sciences & Logique",
        explication="Un hexagone est un polygone à 6 côtés et 6 sommets.",
    ),
    Question(
        id=30,
        enonce="Quel gaz les plantes absorbent-elles principalement lors de la photosynthèse ?",
        propositions=["Oxygène", "Azote", "Dioxyde de carbone", "Hélium"],
        bonneReponse="Dioxyde de carbone",
        categorie="Sciences & Logique",
        explication="Les plantes absorbent le CO₂ et l'eau grâce à la lumière pour produire du glucose et libérer de l'oxygène.",
    ),
    Question(
        id=31,
        enonce="En informatique, combien d'états distincts un octet (8 bits) permet-il de coder ?",
        propositions=["64", "128", "256", "512"],
        bonneReponse="256",
        categorie="Sciences & Logique",
        explication="Avec 8 bits, on peut représenter 2⁸ = 256 valeurs distinctes (de 0 à 255).",
    ),
    Question(
        id=32,
        enonce="Quel est le résultat de 100 ÷ 4 ?",
        propositions=["20", "25", "40", "24"],
        bonneReponse="25",
        categorie="Sciences & Logique",
        explication="100 divisé par 4 vaut 25.",
    ),
]

_QUESTIONS_BY_ID: dict[int, Question] = {q.id: q for q in QUIZ_QUESTIONS}


def get_all_questions() -> list[Question]:
    """Retourne toutes les questions disponibles."""
    return list(QUIZ_QUESTIONS)


def get_question_by_id(question_id: int) -> Optional[Question]:
    """Retourne une question par son identifiant."""
    return _QUESTIONS_BY_ID.get(int(question_id))


def get_questions_by_ids(question_ids: list[int]) -> list[Question]:
    """Reconstitue dans l'ordre les objets Question à partir de leurs IDs."""
    result: list[Question] = []
    for q_id in question_ids:
        question = _QUESTIONS_BY_ID.get(int(q_id))
        if question is not None:
            result.append(question)
    return result


def get_categories() -> list[dict[str, object]]:
    """Retourne la liste des catégories de questions avec leurs effectifs."""
    counts: dict[str, int] = {}
    for question in QUIZ_QUESTIONS:
        counts[question.categorie] = counts.get(question.categorie, 0) + 1
    return [{"nom": nom, "nombre": nb} for nom, nb in sorted(counts.items())]


def select_random_questions(
    count: int = 10,
    categorie: Optional[str] = None,
) -> list[Question]:
    """Sélectionne `count` questions distinctes aléatoirement (mélangées)."""
    pool = list(QUIZ_QUESTIONS)
    if categorie and categorie.strip().lower() not in ("toutes", "all", ""):
        target = categorie.strip().lower()
        filtered = [q for q in QUIZ_QUESTIONS if q.categorie.lower() == target]
        if len(filtered) >= count:
            pool = filtered
        elif filtered:
            # Complète jusqu'à `count` avec d'autres questions si la catégorie en a moins de 10
            others = [q for q in QUIZ_QUESTIONS if q.categorie.lower() != target]
            needed = max(0, count - len(filtered))
            chosen = list(filtered) + random.sample(others, min(needed, len(others)))
            random.shuffle(chosen)
            return chosen

    sample_size = min(count, len(pool))
    return random.sample(pool, sample_size)
