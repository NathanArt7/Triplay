from flask import Flask, jsonify, render_template, session

from config import Config
from extensions import init_redis, redis_client
from responses import error_response, success_response
from auth.decorators import login_required
from auth.commands import create_admin


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_redis(app)

    # --- Blueprints (un par module / par membre) ---
    from auth import bp as auth_bp
    from games import blueprints as game_blueprints
    from leaderboard import bp as leaderboard_bp
    from admin import bp as admin_bp

    app.register_blueprint(auth_bp)
    for game_bp in game_blueprints:
        app.register_blueprint(game_bp)
    app.register_blueprint(leaderboard_bp)
    app.register_blueprint(admin_bp)

    # --- Routes générales ---
    @app.route("/")
    def index():
        return render_template("index.html")
    
    @app.route("/connexion")
    def connexion():
        return render_template("connexion.html")

    @app.route("/classement")
    def classement():
        return render_template("classement.html")

    @app.route("/health")
    def health():
        try:
            redis_ok = bool(redis_client.ping())
        except Exception:
            redis_ok = False
        return jsonify(status="ok", redis=redis_ok)

    @app.route("/api/me")
    @login_required
    def api_me():
        """Profil de l'utilisateur connecté (URL exacte, sans préfixe /auth)."""
        user_id = session.get("user_id")
        raw_user = redis_client.hgetall(f"user:{user_id}")
        if not raw_user:
            return error_response("Utilisateur introuvable", 404)
        from auth.routes import _user_public_data
        return success_response(_user_public_data(user_id, raw_user))

    # --- Gestionnaires d'erreurs JSON (sans détails internes) ---
    @app.errorhandler(400)
    def bad_request(e):
        return error_response("Requête invalide", 400)

    @app.errorhandler(401)
    def unauthorized(e):
        return error_response("Non authentifié", 401)

    @app.errorhandler(403)
    def forbidden(e):
        return error_response("Accès interdit", 403)

    @app.errorhandler(404)
    def not_found(e):
        return error_response("Ressource introuvable", 404)

    @app.errorhandler(500)
    def internal_error(e):
        return error_response("Erreur interne du serveur", 500)

    # --- Commande CLI ---
    app.cli.add_command(create_admin)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
