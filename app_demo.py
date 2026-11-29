"""Serveur de DÉMO (données fictives) pour voir le frontend sans backend.
Lancer : pip install flask && python app_demo.py  -> http://127.0.0.1:5000
Le membre 1 remplacera ces routes par les vraies (mêmes noms d'endpoints et même JSON)."""
import random
from flask import Flask, render_template, jsonify, request, redirect, url_for, flash
app = Flask(__name__); app.secret_key = "demo"
PLAYERS = [dict(id=i, nom=n, email=f"{n.lower()}@mail.tg", role="joueur", score=s)
           for i, (n, s) in enumerate([("Ama",320),("Kofi",250),("Yao",180),("Esi",140),("Koku",90)], 1)]
ME = dict(nom="Ama", role="admin")
@app.context_processor
def inject(): return dict(user=ME)
@app.route("/")
def index(): return render_template("index.html")
@app.route("/login", methods=["GET","POST"])
def login(): return redirect(url_for("dashboard")) if request.method=="POST" else render_template("login.html")
@app.route("/register", methods=["GET","POST"])
def register(): return redirect(url_for("dashboard")) if request.method=="POST" else render_template("register.html")
@app.route("/logout")
def logout(): return redirect(url_for("index"))
@app.route("/dashboard")
def dashboard(): return render_template("dashboard.html", stats=dict(total=320,rank=1,click=100,typing=90,quiz=130))
GAMES = dict(click=("Click Challenge","Cliquez sur la cible : 1 point par clic pendant 30 secondes, jusqu’à 100 points.",30),
             typing=("Typing Challenge","Recopiez le texte pendant 60 secondes. Le score dépend des caractères justes et de votre précision.",60),
             quiz=("Quiz Challenge","Répondez à 10 questions : +10 par bonne réponse, −5 par erreur.",0))
@app.route("/play/<game>")
def play(game):
    if game not in GAMES:
        return "Jeu introuvable", 404
    t, r, d = GAMES[game]; return render_template("game.html", game=game, title=t, rules=r, duration=d)
@app.route("/leaderboard")
def leaderboard(): return render_template("leaderboard.html")
@app.route("/api/leaderboard")
def api_lb():
    for p in PLAYERS[:]: p["score"] += random.choice([0,0,5])
    top = sorted(PLAYERS, key=lambda p: -p["score"])[:int(request.args.get("limit",20))]
    return jsonify(players=[dict(rank=i,name=p["nom"],score=p["score"]) for i,p in enumerate(top,1)], me=ME["nom"])
@app.route("/admin", methods=["GET","POST"])
def admin():
    if request.method=="POST": flash("Ajustement enregistré.","success"); return redirect(url_for("admin"))
    return render_template("admin.html", players=PLAYERS)
if __name__ == "__main__": app.run(debug=True)
