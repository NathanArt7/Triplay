import os
import time

import redis

# Les clés utilisées dans Redis
CLE_CLASSEMENT = "leaderboard:global"   # Classement des joueurs avec leurs scores
CLE_EMAILS = "users:emails"             # Permet de retrouver un joueur avec son email
CLE_PARTIES = "games:validated"         # Garde les parties déjà comptées
CLE_HISTORIQUE = "history:scores"       # Enregistre les changements de scores
CLE_COMPTEUR_ID = "users:next_id"       # Permet de générer les identifiants

# Les jeux disponibles et leurs champs de score
JEUX = {
    "click": "click_score",
    "typing": "typing_score",
    "quiz": "quiz_score",
}


def cle_user(joueur_id):
    # Retourne la clé Redis du joueur
    return f"user:{joueur_id}"


def membre(joueur_id):
    # Retourne le nom du joueur dans le classement
    return f"joueur:{joueur_id}"


# Connexion à Redis
def connexion():
    url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    # Permet de récupérer directement les données sous forme de texte
    return redis.Redis.from_url(url, decode_responses=True)


# Script Redis pour mettre à jour le score
SCRIPT_MAJ_SCORE = """
if redis.call('EXISTS', KEYS[1]) == 0 then
    return {-1, 0, 0}
end

if ARGV[4] ~= '' then
    -- Vérifie si la partie a déjà été comptée
    if redis.call('SADD', KEYS[3], ARGV[4]) == 0 then
        return {0, 0, 0}
    end
end

-- Récupère l'ancien score du joueur
local ancien = tonumber(redis.call('HGET', KEYS[1], ARGV[2])) or 0
local nouveau = ancien + tonumber(ARGV[3])

-- Le score ne peut pas être négatif
if nouveau < 0 then
    nouveau = 0
end

-- Calcule la différence réelle entre les deux scores
local reel = nouveau - ancien

-- Met à jour le score du jeu
redis.call('HSET', KEYS[1], ARGV[2], nouveau)

-- Met à jour le score total du joueur
local global = redis.call('ZINCRBY', KEYS[2], reel, ARGV[1])

-- Ajoute la modification dans l'historique
redis.call('XADD', KEYS[4], '*',
    'joueur', ARGV[1], 'jeu', ARGV[2], 'demande', ARGV[3], 'applique', reel,
    'type', ARGV[5], 'partie', ARGV[4], 'motif', ARGV[6], 'auteur', ARGV[7])

return {1, nouveau, tonumber(global)}
"""


class ErreurClassement(Exception):
    """Erreur liée au classement."""


class Classement:
    def __init__(self, r=None):
        self.r = r or connexion()
        # Prépare le script pour pouvoir l'utiliser plusieurs fois
        self._maj_score = self.r.register_script(SCRIPT_MAJ_SCORE)

    # Gestion des joueurs

    def creer_joueur(self, nom, email, mot_de_passe_hache="", role="joueur"):
        """
        Crée un joueur et l'ajoute au classement avec un score de 0.
        Retourne son identifiant.
        """
        email = email.strip().lower()
        nouvel_id = self.r.incr(CLE_COMPTEUR_ID)

        # Vérifie que l'email n'est pas déjà utilisé
        if not self.r.hsetnx(CLE_EMAILS, email, nouvel_id):
            raise ErreurClassement("Cette adresse e-mail est déjà utilisée.")

        pipe = self.r.pipeline()  # Prépare plusieurs opérations Redis
        pipe.hset(cle_user(nouvel_id), mapping={
            "id": nouvel_id,
            "nom": nom,
            "email": email,
            "password": mot_de_passe_hache,
            "click_score": 0,
            "typing_score": 0,
            "quiz_score": 0,
            "role": role,
        })
        pipe.zadd(CLE_CLASSEMENT, {membre(nouvel_id): 0}, nx=True)
        pipe.execute()
        return nouvel_id

    def trouver_par_email(self, email):
        """Retourne l'identifiant du joueur à partir de son email."""
        valeur = self.r.hget(CLE_EMAILS, email.strip().lower())
        return int(valeur) if valeur else None

    def profil(self, joueur_id):
        """Retourne les informations du joueur sans son mot de passe."""
        donnees = self.r.hgetall(cle_user(joueur_id))
        if not donnees:
            return None
        donnees.pop("password", None)
        return donnees

    def liste_joueurs(self):
        """Retourne la liste des joueurs."""
        resultat = []
        for m in self.r.zrange(CLE_CLASSEMENT, 0, -1):
            p = self.profil(int(m.split(":")[1]))
            if p:
                resultat.append(p)
        return resultat

    # Gestion des scores

    def _appliquer(self, joueur_id, jeu, delta, partie_id, type_op, motif, auteur):
        if jeu not in JEUX:
            raise ErreurClassement(f"Jeu inconnu : {jeu}")

        # Envoie les informations au script Redis
        code, score_jeu, score_global = self._maj_score(
            keys=[cle_user(joueur_id), CLE_CLASSEMENT, CLE_PARTIES, CLE_HISTORIQUE],
            args=[membre(joueur_id), JEUX[jeu], delta, partie_id or "",
                  type_op, motif, auteur],
        )

        if code == -1:
            raise ErreurClassement("Joueur introuvable.")
        if code == 0:
            raise ErreurClassement("Cette partie a déjà été comptabilisée.")

        return {"score_jeu": int(score_jeu), "score_global": int(score_global)}

    def enregistrer_partie(self, joueur_id, jeu, points, partie_id):
        """
        Ajoute les points d'une partie terminée.
        Les points sont calculés par le serveur.
        """
        if points < 0:
            raise ErreurClassement("Les points d'une partie ne peuvent pas être négatifs.")
        if not partie_id:
            raise ErreurClassement("Identifiant de partie obligatoire.")
        return self._appliquer(joueur_id, jeu, int(points), partie_id,
                               "partie", "", joueur_id)

    def ajuster_points(self, joueur_id, jeu, delta, motif, admin_id):
        """
        Permet à un administrateur de modifier le score d'un joueur.
        Un motif doit être fourni.
        """
        if not motif or not motif.strip():
            raise ErreurClassement("Un motif est obligatoire pour un ajustement.")
        admin = self.profil(admin_id)
        if not admin or admin.get("role") != "admin":
            raise ErreurClassement("Opération réservée à l'administrateur.")
        return self._appliquer(joueur_id, jeu, int(delta), None,
                               "admin", motif.strip(), admin_id)

    # Affichage du classement

    def score_global(self, joueur_id):
        # Récupère le score total du joueur
        s = self.r.zscore(CLE_CLASSEMENT, membre(joueur_id))
        return None if s is None else int(s)

    def rang(self, joueur_id):
        """
        Calcule le rang du joueur.
        Le premier joueur a le rang 1.
        """
        s = self.r.zscore(CLE_CLASSEMENT, membre(joueur_id))
        if s is None:
            return None

        # Compte les joueurs qui ont un score supérieur
        meilleurs = self.r.zcount(CLE_CLASSEMENT, f"({s}", "+inf")
        return meilleurs + 1

    def top(self, n=10):
        """Retourne les meilleurs joueurs du classement."""
        lignes = self.r.zrevrange(CLE_CLASSEMENT, 0, n - 1, withscores=True)
        resultat = []
        rang_courant = 0
        score_precedent = None

        for position, (m, score) in enumerate(lignes, start=1):
            if score != score_precedent:
                rang_courant = position
                score_precedent = score

            jid = int(m.split(":")[1])
            resultat.append({
                "rang": rang_courant,
                "id": jid,
                "nom": self.r.hget(cle_user(jid), "nom"),
                "score": int(score),
            })

        return resultat

    def nombre_joueurs(self):
        # Retourne le nombre de joueurs dans le classement
        return self.r.zcard(CLE_CLASSEMENT)

    def stats_joueur(self, joueur_id):
        """Retourne les informations et les statistiques du joueur."""
        p = self.profil(joueur_id)
        if p is None:
            return None

        p["score_global"] = self.score_global(joueur_id)
        p["rang"] = self.rang(joueur_id)
        p["nb_joueurs"] = self.nombre_joueurs()
        return p

    def retirer_du_classement(self, joueur_id):
        # Retire le joueur du classement sans supprimer son profil
        return self.r.zrem(CLE_CLASSEMENT, membre(joueur_id)) == 1

    # Historique et maintenance

    def historique(self, n=20):
        """Retourne les dernières modifications de scores."""
        sortie = []
        for entree_id, champs in self.r.xrevrange(CLE_HISTORIQUE, count=n):
            # Convertit la date de Redis en date lisible
            champs["date"] = time.strftime(
                "%Y-%m-%d %H:%M:%S", time.localtime(int(entree_id.split("-")[0]) / 1000))
            sortie.append(champs)
        return sortie

    def reconstruire_classement(self):
        """
        Recalcule le classement à partir des scores enregistrés
        dans les profils des joueurs.
        """
        pipe = self.r.pipeline()
        for cle in self.r.scan_iter(match="user:[0-9]*"):
            d = self.r.hmget(cle, "id", "click_score", "typing_score", "quiz_score")

            # Additionne les scores des trois jeux
            total = sum(int(x or 0) for x in d[1:])
            pipe.zadd(CLE_CLASSEMENT, {membre(d[0]): total})

        pipe.execute()