from flask import Flask, jsonify, render_template

from config import Config
from extensions import init_redis, redis_client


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

    @app.route("/health")
    def health():
        try:
            redis_ok = bool(redis_client.ping())
        except Exception:
            redis_ok = False
        return jsonify(status="ok", redis=redis_ok)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
