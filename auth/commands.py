"""Commandes CLI du module auth.

Usage :
    flask create-admin
"""
import click
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from extensions import redis_client


def _create_user(nom, email, password, role):
    """Crée un utilisateur dans Redis. Retourne (user_id, message_erreur)."""
    email = email.strip().lower()
    # Réservation atomique de l'email (SET NX)
    reserved = redis_client.set(f"email:{email}", "", nx=True)
    if not reserved:
        return None, "Email déjà utilisé"

    user_id = redis_client.incr("next_user_id")
    redis_client.set(f"email:{email}", user_id)
    member = f"user:{user_id}"
    password_hash = generate_password_hash(password)

    pipe = redis_client.pipeline(transaction=True)
    pipe.hset(member, mapping={
        "id": str(user_id),
        "nom": nom,
        "email": email,
        "password_hash": password_hash,
        "click_score": 0,
        "typing_score": 0,
        "quiz_score": 0,
        "admin_adjust": 0,
        "role": role,
    })
    pipe.zadd("leaderboard:global", {member: 0})
    pipe.execute()
    return user_id, None


@click.command("create-admin")
@with_appcontext
def create_admin():
    """Crée un compte administrateur (mot de passe saisi de manière interactive)."""
    email = click.prompt("Email de l'administrateur").strip().lower()
    password = click.prompt("Mot de passe de l'administrateur", hide_input=True, confirmation_prompt=True)
    nom = click.prompt("Nom complet", default="Administrateur")

    user_id, err = _create_user(nom, email, password, "administrateur")
    if err:
        click.echo(f"Erreur : {err}")
        return
    click.echo(f"Compte administrateur créé (id={user_id}, email={email}).")