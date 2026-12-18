"""Fonction commune appelée par les 3 jeux.

Noms de clés Redis :
  user:<id>           Hash  -> click_score, typing_score, quiz_score, admin_adjust, role, ...
  leaderboard:global  ZSET  -> membre = user:<id>, score = score global
  game:<id>           String -> marque un game_id comme déjà utilisé
  history:games       Stream -> historique des parties
"""
import redis

from extensions import redis_client

LEADERBOARD_KEY = "leaderboard:global"
HISTORY_KEY = "history:games"
GAME_FIELDS = {"click": "click_score", "typing": "typing_score", "quiz": "quiz_score"}

LUA_SUBMIT_SCORE = """
local user_key = "user:" .. ARGV[1]
local game = ARGV[2]
local points = tonumber(ARGV[3])
local game_id = ARGV[4]
local leaderboard_key = KEYS[1]
local history_key = KEYS[2]
local game_used_key = "game:" .. game_id

-- Vérifier que le joueur existe
if redis.call("EXISTS", user_key) == 0 then
    return "Joueur inexistant"
end

-- Vérifier que le jeu est valide
if game ~= "click" and game ~= "typing" and game ~= "quiz" then
    return "Jeu inconnu"
end

-- Vérifier que le game_id n'a pas déjà été utilisé (anti double soumission)
if redis.call("EXISTS", game_used_key) == 1 then
    return "Déjà utilisé"
end

local field_map = {click = "click_score", typing = "typing_score", quiz = "quiz_score"}
local field = field_map[game]

local current_game_score = tonumber(redis.call("HGET", user_key, field) or "0")
local current_global = tonumber(redis.call("ZSCORE", leaderboard_key, user_key) or "0")

-- Montant réellement appliqué (même pour le jeu et le global)
local applied = points
if applied < 0 then
    -- Aucune des deux ne passe sous 0 : borne par le score du jeu ET par le global
    local limit_game = 0 - current_game_score
    local limit_global = 0 - current_global
    applied = math.max(applied, limit_game, limit_global)
end

local new_game_score = current_game_score + applied
local new_global = current_global + applied

-- Marquer le game_id comme utilisé
redis.call("SET", game_used_key, "1")

-- Mettre à jour le Hash joueur
redis.call("HSET", user_key, field, tostring(new_game_score))

-- Mettre à jour le Sorted Set du classement
redis.call("ZADD", leaderboard_key, new_global, user_key)

-- Ajouter à la Stream d'historique
redis.call("XADD", history_key, "*",
    "user_id", ARGV[1],
    "game", game,
    "points", tostring(applied),
    "game_id", game_id,
    "new_game_score", tostring(new_game_score),
    "new_global", tostring(new_global))

return {new_game_score, new_global, applied}
"""


def submit_score(user_id, game, points, game_id):
    """Ajoute `points` au score du jeu ET au score global, de façon atomique (Lua).

    Règles :
      - refuse un game_id déjà utilisé (double soumission)
      - refuse un joueur inexistant ou un jeu inconnu
      - le score global ne descend jamais sous 0
      - le score du jeu diminue du même montant réellement appliqué
      - met à jour le Hash, leaderboard:global et la Stream d'historique

    Règle : global = click_score + typing_score + quiz_score + admin_adjust

    Retourne un dict : {"new_game_score": int, "new_global": int, "applied": int}
    Lève ValueError en cas d'erreur métier.
    """
    # Validation des arguments Python (avant tout appel Redis)
    if isinstance(points, bool) or not isinstance(points, int):
        raise ValueError("points doit être un entier")
    if not isinstance(game_id, str) or game_id == "":
        raise ValueError("game_id requis")

    try:
        result = redis_client.eval(
            LUA_SUBMIT_SCORE,
            2,
            LEADERBOARD_KEY,
            HISTORY_KEY,
            str(user_id),
            game,
            str(points),
            str(game_id),
        )
    except redis.ResponseError as e:
        raise ValueError(str(e))

    # Le script Lua retourne soit une chaîne d'erreur, soit une table {a, b, c}
    if isinstance(result, str):
        raise ValueError(result)

    new_game_score, new_global, applied = result
    return {
        "new_game_score": int(new_game_score),
        "new_global": int(new_global),
        "applied": int(applied),
    }
