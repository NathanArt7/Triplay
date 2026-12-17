import os
import redis

from redis_classement import Classement, ErreurClassement

# connexion à Redis
r = redis.Redis.from_url(
    os.environ.get("REDIS_TEST_URL", "redis://localhost:6379/15"),
    decode_responses=True
)

# nettoyage de la base avant les tests
r.flushdb()

# création du gestionnaire de classement
c = Classement(r)


# permet de vérifier qu'une erreur est bien levée
def doit_echouer(fonction, *args):
    try:
        fonction(*args)
    except ErreurClassement as e:
        return str(e)

    raise AssertionError("une erreur était attendue")


# ---------------- création des joueurs ----------------

# création d'un administrateur
admin = c.creer_joueur("Admin", "admin@triplay.tg", role="admin")

# création des joueurs
awa = c.creer_joueur("Awa", "awa@mail.tg")
kofi = c.creer_joueur("Kofi", "kofi@mail.tg")
yao = c.creer_joueur("Yao", "yao@mail.tg")

# vérification du nombre de joueurs
print("joueurs créés :", c.nombre_joueurs())
assert c.nombre_joueurs() == 4

# test d'un email déjà utilisé
print("email en double ->",
      doit_echouer(c.creer_joueur, "Autre", "AWA@mail.tg"))


# ---------------- enregistrement des parties ----------------

# parties de Awa
c.enregistrer_partie(awa, "click", 80, "partie-001")
c.enregistrer_partie(awa, "typing", 70, "partie-002")
c.enregistrer_partie(awa, "quiz", 60, "partie-003")  # total = 210

# parties de Kofi
c.enregistrer_partie(kofi, "click", 90, "partie-004")
c.enregistrer_partie(kofi, "quiz", 100, "partie-005")  # total = 190

# partie de Yao
c.enregistrer_partie(yao, "click", 190, "partie-006")  # total = 190

# vérification des scores et rangs
assert c.score_global(awa) == 210
assert c.rang(awa) == 1

# Kofi et Yao ont le même score
assert c.rang(kofi) == 2 and c.rang(yao) == 2

print("\nclassement :")
for l in c.top(10):
    print(" ", l)


# ---------------- test de double soumission ----------------

# tentative de rejouer une partie déjà enregistrée
print(
    "\ndouble soumission ->",
    doit_echouer(c.enregistrer_partie, awa, "click", 80, "partie-001")
)

# le score doit rester inchangé
assert c.score_global(awa) == 210


# ---------------- mise à jour du classement ----------------

# Kofi gagne une nouvelle partie
c.enregistrer_partie(kofi, "typing", 40, "partie-007")

# Kofi passe premier
assert c.rang(kofi) == 1
assert c.rang(awa) == 2
assert c.rang(yao) == 3

print(
    "après la partie de Kofi, rangs :",
    c.rang(kofi),
    c.rang(awa),
    c.rang(yao)
)


# ---------------- ajustement des scores ----------------

# ajout de points par l'administrateur
c.ajuster_points(
    awa,
    "click",
    15,
    "Bonus de démonstration",
    admin
)

assert c.score_global(awa) == 225

# retrait important de points
res = c.ajuster_points(
    awa,
    "click",
    -500,
    "Pénalité pour triche",
    admin
)

# le score du jeu ne peut pas devenir négatif
assert res["score_jeu"] == 0

# vérification du nouveau score global
assert c.score_global(awa) == 225 - 95

print(
    "après pénalité énorme : score_global Awa =",
    c.score_global(awa)
)

# motif obligatoire
print(
    "sans motif ->",
    doit_echouer(c.ajuster_points, awa, "click", 5, " ", admin)
)

# seul un admin peut ajuster les points
print(
    "pas admin ->",
    doit_echouer(c.ajuster_points, awa, "click", 5, "test", kofi)
)


# ---------------- vérification de cohérence ----------------

# le score global doit être égal à la somme des scores des jeux
for jid in (awa, kofi, yao):
    p = c.profil(jid)

    somme = (
        int(p["click_score"])
        + int(p["typing_score"])
        + int(p["quiz_score"])
    )

    assert somme == c.score_global(jid), p


# ---------------- reconstruction du classement ----------------

# sauvegarde du classement actuel
avant = c.top(10)

# suppression du classement global
r.delete("leaderboard:global")

# reconstruction à partir des données
c.reconstruire_classement()

# le classement doit être identique
assert c.top(10) == avant

print("\nreconstruction du classement : ok")


# ---------------- historique ----------------

# affichage des 3 dernières opérations
print("\nhistorique (3 derniers) :")

for h in c.historique(3):
    print(
        " ",
        h["date"],
        h["joueur"],
        h["jeu"],
        h["applique"],
        h["type"],
        h["motif"]
    )

print("\nTous les tests sont passés.")

# nettoyage final
r.flushdb()