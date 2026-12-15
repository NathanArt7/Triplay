"""Lanceur local autonome pour tester le Typing Challenge et le Quiz Challenge (Membre 4).

Fonctionnement :
  1. Instancie la véritable application Flask (`create_app()` depuis `app.py`).
  2. Tente de se connecter à Redis (`REDIS_URL`). Si Redis n'est pas lancé localement,
     bascule automatiquement sur `InMemoryRedis` pré-rempli avec un jeu de démonstration.
  3. Ajoute un espace de test `/dev` permettant de changer de joueur actif (sans attendre
     le module auth du Membre 2), de jouer aux deux mini-jeux et d'observer le classement
     Redis se mettre à jour en temps réel.

Utilisation :
    python run_typing_quiz_dev.py
Puis ouvrir : http://127.0.0.1:5000/dev
"""
from __future__ import annotations

import os
import socket
from flask import redirect, render_template, session, url_for

import app as app_module
import extensions
import leaderboard.routes as leaderboard_routes
import services.scores as scores_service
from app import create_app
from games.memory_redis import InMemoryRedis
from services.scores import LEADERBOARD_KEY

DEMO_USERS = [
    {"id": "1", "nom": "Ama", "email": "ama@triplay.tg", "role": "joueur", "click": 95, "typing": 80, "quiz": 85},
    {"id": "2", "nom": "Kofi", "email": "kofi@triplay.tg", "role": "joueur", "click": 70, "typing": 65, "quiz": 75},
    {"id": "3", "nom": "Yao", "email": "yao@triplay.tg", "role": "joueur", "click": 60, "typing": 50, "quiz": 60},
    {"id": "4", "nom": "Otniel", "email": "otniel@triplay.tg", "role": "joueur", "click": 50, "typing": 0, "quiz": 0},
]


def _seed_demo_players(client) -> None:
    """Initialise quelques joueurs de démonstration si le classement est vide."""
    if client.zcard(LEADERBOARD_KEY) > 0:
        return
    pipe = client.pipeline(transaction=True)
    for u in DEMO_USERS:
        key = f"user:{u['id']}"
        total = u["click"] + u["typing"] + u["quiz"]
        pipe.hset(
            key,
            mapping={
                "id": u["id"],
                "nom": u["nom"],
                "email": u["email"],
                "role": u["role"],
                "click_score": str(u["click"]),
                "typing_score": str(u["typing"]),
                "quiz_score": str(u["quiz"]),
            },
        )
        pipe.zadd(LEADERBOARD_KEY, {key: total})
    pipe.execute()


def build_dev_app(force_memory_redis: bool = False):
    """Construit l'application Flask configurée pour le test local du Membre 4."""
    app = create_app()
    app.config["DEV_AUTO_USER_ID"] = "4"

    using_memory = force_memory_redis
    if not using_memory:
        try:
            extensions.redis_client.ping()
        except Exception:
            using_memory = True

    if using_memory:
        mem_redis = InMemoryRedis()
        extensions.redis_client = mem_redis
        app_module.redis_client = mem_redis
        scores_service.redis_client = mem_redis
        leaderboard_routes.redis_client = mem_redis
        _seed_demo_players(mem_redis)
    else:
        _seed_demo_players(extensions.redis_client)

    app.config["TRIPLAY_REDIS_MODE"] = (
        "Mémoire locale" if using_memory else f"Redis ({app.config['REDIS_URL']})"
    )

    @app.context_processor
    def inject_dev_flag():
        return {"is_dev_mode": True}

    @app.route("/dev")
    def dev_hub():
        active_id = str(session.get("user_id") or app.config["DEV_AUTO_USER_ID"])
        players_info = []
        for u in DEMO_USERS:
            key = f"user:{u['id']}"
            data = extensions.redis_client.hgetall(key) or {}
            zscore = extensions.redis_client.zscore(LEADERBOARD_KEY, key)
            players_info.append(
                {
                    "id": u["id"],
                    "nom": data.get("nom", u["nom"]),
                    "click": int(data.get("click_score", 0)),
                    "typing": int(data.get("typing_score", 0)),
                    "quiz": int(data.get("quiz_score", 0)),
                    "total": int(zscore) if zscore is not None else 0,
                    "active": u["id"] == active_id,
                }
            )
        active_player = next((p for p in players_info if p["active"]), players_info[-1])
        player_name_map = {f"user:{p['id']}": p["nom"] for p in players_info}
        return render_template(
            "games/dev_hub.html",
            redis_mode=app.config["TRIPLAY_REDIS_MODE"],
            players=players_info,
            active_id=active_id,
            active_player=active_player,
            player_name_map=player_name_map,
        )

    @app.route("/dev/switch/<user_id>")
    def dev_switch_user(user_id):
        known = {u["id"]: u for u in DEMO_USERS}
        chosen = known.get(str(user_id), DEMO_USERS[-1])
        session["user_id"] = chosen["id"]
        session["user_name"] = chosen["nom"]
        session["role"] = chosen["role"]
        return redirect(url_for("dev_hub"))

    return app


def _find_available_port(host: str, preferred_port: int) -> int:
    """Retourne un port TCP libre (évite l'erreur Windows WinError 10013 sur les ports réservés)."""
    candidates = [preferred_port, 5050, 8000, 8080, 8888, 0]
    seen: set[int] = set()
    for port in candidates:
        if port in seen and port != 0:
            continue
        seen.add(port)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return int(sock.getsockname()[1])
            except OSError:
                continue
    return preferred_port


if __name__ == "__main__":
    force_mem = os.getenv("TRIPLAY_USE_MEMORY_REDIS", "0") == "1"
    dev_app = build_dev_app(force_memory_redis=force_mem)
    host = "127.0.0.1"
    requested_port = int(os.getenv("PORT", "5050"))
    port = _find_available_port(host, requested_port)
    print("=" * 68)
    print(" TriPlay — Mode de test local Membre 4 (Typing & Quiz Challenge)")
    print(f" Backend stockage : {dev_app.config['TRIPLAY_REDIS_MODE']}")
    print(f" Hub de test      : http://{host}:{port}/dev")
    print(f" Typing Challenge : http://{host}:{port}/games/typing/")
    print(f" Quiz Challenge   : http://{host}:{port}/games/quiz/")
    print(f" API Classement   : http://{host}:{port}/api/leaderboard")
    print("=" * 68)
    dev_app.run(host=host, port=port, debug=True, use_reloader=False)
