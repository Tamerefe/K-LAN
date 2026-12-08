# money_bags_game.py
# Money Bags Guessing Game - LAN Edition

import asyncio
import os
import random
import sys
import json

# Add LAN server module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import (
    create_app, run_server, broadcast, build_payload, 
    players, player_by_ws, clients, send_state
)
import lan.lan_server as lan_module

# --- Game State ---
game_state = {
    "round": 0,
    "hider_id": None,
    "guesser_id": None,
    "money_bag": None,  # 0-9, which bag has the money (chosen by the hider)
    "removed_bags": set(),  # set of bag indices that have been removed
    "bag_positions": {},  # {"0": {"x": 100, "y": 200}, ...}
    "game_status": "waiting",  # waiting, hiding, playing, round_finished
    "last_guess_result": None,  # "correct", "wrong", or None
    "wrong_count": 0,  # number of wrong guesses in current round
}

def reset_game_state():
    """Reset for new round"""
    global game_state
    game_state["round"] += 1
    game_state["money_bag"] = None          # hider picks it with a "hide" message
    game_state["removed_bags"] = set()
    game_state["game_status"] = "hiding"
    game_state["last_guess_result"] = None
    game_state["wrong_count"] = 0
    
    game_state["bag_positions"] = default_bag_positions()

def default_bag_positions():
    """Two rows of five. Positions are fractions (0..1) of the free board area,
    so the board fits any screen - phones included."""
    return {str(i): {"x": (i % 5) / 4, "y": 0.1 + (i // 5) * 0.8} for i in range(10)}

def all_players_present():
    """Check if we have at least 2 connected players"""
    return len(online_players()) >= 2

def online_players():
    """Players whose connection is up (a dropped player keeps their seat for a while)"""
    return [pid for pid in players if lan_module.is_online(pid)]

async def send_state():
    """Broadcast game state to all players"""
    player_list = [{"id": pid, "name": p["name"], "score": p["score"]} 
                   for pid, p in players.items()]
    
    state = {
        "players": player_list,
        "round": game_state["round"],
        "hider_id": game_state["hider_id"],
        "guesser_id": game_state["guesser_id"],
        "game_status": game_state["game_status"],
        "removed_bags": list(game_state["removed_bags"]),
        "bag_positions": game_state["bag_positions"],
        "last_guess_result": game_state["last_guess_result"],
        "wrong_count": game_state["wrong_count"],
    }
    await broadcast(build_payload("state", **state))

async def start_game():
    """Start a new round of the game"""
    global game_state
    
    if not all_players_present():
        await broadcast(build_payload("error", msg="Başlamak için en az 2 oyuncu gerekli"))
        return
    
    # Assign roles
    player_ids = online_players()
    game_state["hider_id"] = player_ids[0]
    game_state["guesser_id"] = player_ids[1]
    
    reset_game_state()
    
    await broadcast(build_payload("round_start", 
                                 hider_name=players[game_state["hider_id"]]["name"],
                                 guesser_name=players[game_state["guesser_id"]]["name"],
                                 round=game_state["round"]))
    await send_state()

_background_tasks = set()

def schedule(coro):
    """Run a coroutine in the background and keep a reference until it finishes"""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

def valid_bag(value):
    """Return value if it is a bag index 0-9, else None"""
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 9:
        return value
    return None

async def handle_hide(ws, pid, data):
    """The hider chooses which bag holds the money"""
    if game_state["game_status"] != "hiding" or pid != game_state["hider_id"]:
        return
    bag_index = valid_bag(data.get("bag"))
    if bag_index is None:
        return
    game_state["money_bag"] = bag_index
    game_state["game_status"] = "playing"
    await ws.send_str(build_payload("you_hid", bag=bag_index))   # only the hider learns it
    await broadcast(build_payload("money_hidden",
                                 hider_name=players[pid]["name"],
                                 guesser_name=players[game_state["guesser_id"]]["name"]))
    await send_state()

async def finish_round_then_swap(round_no):
    """Short pause so everyone sees the result, then swap roles - unless the round changed meanwhile"""
    await asyncio.sleep(2)
    if game_state["round"] == round_no and game_state["game_status"] == "round_finished":
        await swap_roles()

async def handle_guess(pid, data):
    """Handle a guess from the guesser"""
    global game_state
    
    if game_state["game_status"] != "playing":
        return
    
    if pid != game_state["guesser_id"]:
        return
    
    bag_index = valid_bag(data.get("bag"))
    if bag_index is None:
        return
    
    if bag_index in game_state["removed_bags"]:
        return
    
    game_state["wrong_count"] += 1
    
    # Check if correct
    if bag_index == game_state["money_bag"]:
        # Correct guess!
        game_state["game_status"] = "round_finished"
        game_state["last_guess_result"] = "correct"
        players[pid]["score"] += 10
        
        await broadcast(build_payload("guess_result", 
                                     result="correct",
                                     guesser_name=players[pid]["name"],
                                     bag=bag_index,
                                     score=10))
        await send_state()
        schedule(finish_round_then_swap(game_state["round"]))
        return
    else:
        # Wrong guess
        game_state["removed_bags"].add(bag_index)
        game_state["last_guess_result"] = "wrong"
        
        remaining = 10 - len(game_state["removed_bags"])
        
        if remaining <= 1:
            # Only 1 bag left, guesser loses
            game_state["game_status"] = "round_finished"
            game_state["last_guess_result"] = "lose"
            players[game_state["hider_id"]]["score"] += 5
            
            await broadcast(build_payload("guess_result",
                                         result="lose",
                                         hider_name=players[game_state["hider_id"]]["name"],
                                         correct_bag=game_state["money_bag"],
                                         score=5))
            await send_state()
            schedule(finish_round_then_swap(game_state["round"]))
            return
        else:
            # Continue playing
            await broadcast(build_payload("guess_result",
                                         result="wrong",
                                         bag=bag_index,
                                         remaining=remaining,
                                         wrong_count=game_state["wrong_count"]))
    
    await send_state()

async def swap_roles():
    """Swap hider and guesser roles"""
    global game_state

    if game_state["hider_id"] not in players or game_state["guesser_id"] not in players:
        return  # someone left; on_player_left already handled it
    
    game_state["hider_id"], game_state["guesser_id"] = \
        game_state["guesser_id"], game_state["hider_id"]
    
    reset_game_state()
    
    await broadcast(build_payload("roles_swapped",
                                 hider_name=players[game_state["hider_id"]]["name"],
                                 guesser_name=players[game_state["guesser_id"]]["name"]))
    await send_state()

def board_fraction(value):
    """A finite number clamped to 0..1, else None"""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return round(min(1.0, max(0.0, float(value))), 4)

async def handle_bag_move(pid, data):
    """Only the hider may shuffle the bags, and only while the round is on"""
    if pid != game_state["hider_id"] or game_state["game_status"] not in ("hiding", "playing"):
        return
    bag = valid_bag(data.get("bag"))
    x, y = board_fraction(data.get("x")), board_fraction(data.get("y"))
    if bag is None or x is None or y is None or bag in game_state["removed_bags"]:
        return
    game_state["bag_positions"][str(bag)] = {"x": x, "y": y}
    await broadcast(build_payload("bag_moved", bag=bag, x=x, y=y))

async def handle_game_message(ws, data):
    """Handle game-specific WebSocket messages"""
    typ = data.get("type")
    pid = player_by_ws.get(ws)
    payload = data.get("data")
    if not isinstance(payload, dict):
        payload = {}   # malformed message: ignore its contents, keep the player connected
    
    if typ == "start_game":
        await start_game()
    
    elif typ == "hide":
        if pid:
            await handle_hide(ws, pid, payload)
    
    elif typ == "guess":
        if pid:
            await handle_guess(pid, payload)
    
    elif typ == "bag_move":
        if pid:
            await handle_bag_move(pid, payload)

async def on_player_left(pid):
    """If the hider or guesser leaves, restart with the remaining players or go back to waiting"""
    if pid not in (game_state["hider_id"], game_state["guesser_id"]):
        return
    if game_state["game_status"] == "waiting":
        return
    if all_players_present():
        await broadcast(build_payload("player_left", msg="Bir oyuncu ayrıldı, yeni tur başlıyor"))
        await start_game()
    else:
        game_state["hider_id"] = None
        game_state["guesser_id"] = None
        game_state["money_bag"] = None
        game_state["removed_bags"] = set()
        game_state["game_status"] = "waiting"
        await broadcast(build_payload("player_left", msg="Bir oyuncu ayrıldı, ikinci oyuncu bekleniyor"))

async def on_player_joined(ws, pid):
    """A hider who reloaded the page needs to know again where the money is"""
    if (pid == game_state["hider_id"] and game_state["money_bag"] is not None
            and game_state["game_status"] == "playing"):
        await ws.send_str(build_payload("you_hid", bag=game_state["money_bag"]))

# Override lan_server functions
lan_module.handle_game_message = handle_game_message
lan_module.on_player_joined = on_player_joined
lan_module.send_state = send_state
lan_module.on_player_left = on_player_left
lan_module.HOST_ONLY_MESSAGES = {"start_game"}

# --- HTML Interface ---
INDEX_HTML = r"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <title>Money Bags</title>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <style>
    /* Kapalıçarşı: kilim halı, çuval keseler, pirinç ve esnaf defteri */
    :root {
      --madder: #8a2c20;
      --madder-dark: #5e1c14;
      --indigo: #1f2d4a;
      --indigo-dark: #141e33;
      --saffron: #d9a441;
      --cream: #f1e6cc;
      --cream-2: #e3d3ae;
      --ink: #3a2414;
      --ink-soft: #7a5a3c;
      --brass: #b8892f;
      --burlap: #b48a56;
      --burlap-dark: #7d5a31;
      --teal: #2f6f68;
      --serif: "Palatino Linotype", "Book Antiqua", Palatino, Georgia, serif;
      --sans: "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      font-family: var(--sans);
      margin: 0;
      color: var(--cream);
      min-height: 100vh;
      overflow: hidden;
      background-color: var(--indigo-dark);
      background-image:
        linear-gradient(45deg, rgba(217,164,65,.06) 25%, transparent 25%, transparent 75%, rgba(217,164,65,.06) 75%),
        linear-gradient(45deg, rgba(217,164,65,.06) 25%, transparent 25%, transparent 75%, rgba(217,164,65,.06) 75%);
      background-size: 28px 28px;
      background-position: 0 0, 14px 14px;
    }
    .container { width: 100%; height: 100vh; display: flex; flex-direction: column; }

    /* Tabela: lacivert pano, altında kilim saçağı */
    .header { background: var(--indigo); padding: 14px 20px 18px; text-align: center; position: relative; }
    .header::after {
      content: ""; position: absolute; left: 0; right: 0; bottom: -8px; height: 8px;
      background:
        linear-gradient(135deg, var(--madder) 33%, transparent 34%) 0 0 / 16px 8px repeat-x,
        linear-gradient(225deg, var(--madder) 33%, transparent 34%) 0 0 / 16px 8px repeat-x;
      z-index: 2;
    }
    .header h1 {
      margin: 0; font: 700 28px/1.1 var(--serif); letter-spacing: .08em; color: var(--saffron);
      display: inline-flex; align-items: center; gap: 14px;
    }
    .header h1::before, .header h1::after {
      content: ""; width: 12px; height: 12px; background: var(--saffron); transform: rotate(45deg);
    }
    .status-line { font: 14px var(--serif); font-style: italic; margin-top: 6px; color: var(--cream-2); }

    .game-area { flex: 1; display: flex; gap: 14px; padding: 20px 14px 14px; overflow: hidden; min-height: 0; }

    /* Halı: bordürlü kilim, ortası desenli zemin */
    .canvas-section {
      flex: 1; position: relative; display: flex; flex-direction: column; min-height: 0;
      padding: 14px;
      background-color: var(--indigo);
      background-image:
        linear-gradient(135deg, var(--saffron) 25%, transparent 25%),
        linear-gradient(225deg, var(--saffron) 25%, transparent 25%),
        linear-gradient(315deg, var(--saffron) 25%, transparent 25%),
        linear-gradient(45deg, var(--saffron) 25%, transparent 25%);
      background-size: 14px 14px;
      box-shadow: 0 10px 24px rgba(0,0,0,.5);
    }
    .canvas-title {
      position: absolute; top: -11px; left: 50%; transform: translateX(-50%); z-index: 3;
      background: var(--cream); color: var(--ink); font: 700 12px var(--sans); letter-spacing: .16em;
      text-transform: uppercase; padding: 4px 12px; white-space: nowrap; border: 1px solid var(--brass);
    }
    .bags-container {
      --bag-w: 82px;
      --bag-h: 92px;
      position: relative; flex: 1; width: 100%; min-height: 360px; overflow: hidden;
      border: 6px solid var(--madder-dark);
      outline: 3px solid var(--cream); outline-offset: -12px;
      background-color: var(--madder);
      background-image:
        radial-gradient(circle at 50% 50%, rgba(241,230,204,.18) 0 3px, transparent 4px),
        linear-gradient(45deg, rgba(0,0,0,.10) 25%, transparent 25%, transparent 75%, rgba(0,0,0,.10) 75%),
        linear-gradient(45deg, rgba(0,0,0,.10) 25%, transparent 25%, transparent 75%, rgba(0,0,0,.10) 75%);
      background-size: 44px 44px, 44px 44px, 44px 44px;
      background-position: 0 0, 0 0, 22px 22px;
    }

    /* Çuval kese */
    .bag {
      position: absolute; width: var(--bag-w); height: var(--bag-h);
      cursor: default; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none;
      display: flex; align-items: center; justify-content: center; padding-top: calc(var(--bag-h) * 0.18);
      font: 700 24px var(--serif); color: var(--ink);
      border-radius: 34% 34% 24% 24% / 26% 26% 22% 22%;
      background-color: var(--burlap);
      background-image:
        repeating-linear-gradient(0deg, rgba(60,35,10,.16) 0 1px, transparent 1px 4px),
        repeating-linear-gradient(90deg, rgba(60,35,10,.14) 0 1px, transparent 1px 4px),
        radial-gradient(ellipse at 40% 35%, rgba(255,240,200,.28), transparent 60%);
      box-shadow: inset 0 -8px 12px rgba(60,35,10,.35), 0 8px 10px rgba(0,0,0,.35);
      transition: transform .2s ease, opacity .25s ease, filter .25s ease;
    }
    /* büzülmüş ağız ve ip */
    .bag::before {
      content: ""; position: absolute; top: -9px; left: 30%; width: 40%; height: 18px;
      background: var(--burlap-dark); border-radius: 50% 50% 20% 20% / 70% 70% 30% 30%;
      box-shadow: inset 0 3px 4px rgba(255,230,180,.25);
    }
    .bag::after {
      content: ""; position: absolute; top: 7px; left: 26%; width: 48%; height: 5px;
      background: #5c3a18; border-radius: 3px; box-shadow: 0 1px 0 rgba(255,230,180,.25);
    }
    .bags-container.can-pick .bag:not(.removed) { cursor: pointer; }
    .bags-container.can-pick .bag:not(.removed):hover { transform: translateY(-4px) rotate(-2deg); }
    .bag.removed { opacity: .3; transform: scale(.82) translateY(8px); filter: saturate(.2) brightness(.7); cursor: not-allowed; }

    /* yalnızca saklayan karıştırabilir: keseyi sürüklemek sayfayı kaydırmasın */
    .bags-container.can-drag .bag { cursor: grab; touch-action: none; }
    .bag.dragging { cursor: grabbing; transition: none; transform: scale(1.1) rotate(4deg); z-index: 10; box-shadow: inset 0 -8px 12px rgba(60,35,10,.35), 0 18px 22px rgba(0,0,0,.45); }

    /* paranın olduğu kese (yalnızca saklayan görür): çuvalın üstüne altın damga */
    .bag.money-here {
      color: var(--ink);
      background-image:
        radial-gradient(circle at 50% 60%, #f2cd6a 0 30%, #b8892f 31% 35%, transparent 36%),
        repeating-linear-gradient(0deg, rgba(60,35,10,.16) 0 1px, transparent 1px 4px),
        repeating-linear-gradient(90deg, rgba(60,35,10,.14) 0 1px, transparent 1px 4px);
      outline: 2px dashed var(--saffron); outline-offset: 5px;
    }

    @keyframes bagWin {
      0% { transform: scale(1) rotate(0); }
      30% { transform: scale(1.18) rotate(-6deg); }
      60% { transform: scale(1.12) rotate(5deg); }
      100% { transform: scale(1.12) rotate(0); }
    }
    .bag.correct { animation: bagWin .55s ease-out; filter: drop-shadow(0 0 10px rgba(242,205,106,.9)); }

    /* Esnaf defteri */
    .sidebar { width: 270px; display: flex; flex-direction: column; gap: 12px; overflow-y: auto; }
    .card {
      background: var(--cream); color: var(--ink); padding: 14px 14px 12px; position: relative;
      border-top: 5px solid var(--madder);
      box-shadow: 0 6px 14px rgba(0,0,0,.35);
    }
    .card::before {
      content: ""; position: absolute; left: 0; right: 0; top: 0; height: 5px;
      background: linear-gradient(135deg, var(--saffron) 33%, transparent 34%) 0 0 / 10px 5px repeat-x;
    }
    .card h3 { margin: 2px 0 10px; font: 700 15px var(--serif); color: var(--madder-dark); letter-spacing: .04em; }

    .player-pill {
      display: flex; justify-content: space-between; align-items: baseline; gap: 8px;
      padding: 7px 0; border-bottom: 1px dotted var(--ink-soft); font-size: 14px;
    }
    .player-pill:last-child { border-bottom: 0; }
    .player-pill .who { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
    .player-pill .role { font: 11px var(--sans); letter-spacing: .08em; text-transform: uppercase; padding: 1px 6px; margin-left: 6px; border: 1px solid currentColor; }
    .player-pill.hider .role { color: var(--madder); }
    .player-pill.guesser .role { color: var(--teal); }
    .player-pill.me .who { text-decoration: underline; text-decoration-color: var(--saffron); text-decoration-thickness: 3px; text-underline-offset: 3px; }
    .score { font: 700 15px var(--serif); color: var(--ink); white-space: nowrap; }
    .score small { font-weight: 400; color: var(--ink-soft); }

    /* pirinç düğme */
    .btn {
      padding: 10px 16px; border: 0; border-radius: 3px; cursor: pointer;
      font: 700 14px var(--sans); letter-spacing: .06em; color: var(--ink);
      background: var(--saffron); border-bottom: 4px solid var(--brass);
      box-shadow: 0 2px 0 rgba(0,0,0,.25);
    }
    .btn:active { transform: translateY(2px); border-bottom-width: 2px; }
    .btn:disabled { cursor: default; background: var(--cream-2); border-bottom-color: #c8b68c; color: var(--ink-soft); }
    .btn-full { width: 100%; margin-top: 10px; padding: 12px; font-size: 15px; background: var(--madder); color: var(--cream); border-bottom-color: var(--madder-dark); }

    .join-section { display: flex; gap: 8px; }
    .join-section input {
      flex: 1; min-width: 0; padding: 8px 4px; font: 16px var(--serif); color: var(--ink);
      background: transparent; border: 0; border-bottom: 2px solid var(--ink); outline: none;
    }
    .join-section input:focus { border-bottom-color: var(--madder); }
    .join-section input:disabled { border-bottom-style: dotted; color: var(--ink-soft); }
    .url-info { font-size: 12px; color: var(--ink-soft); margin-top: 8px; word-break: break-all; line-height: 1.4; }

    .round-lines { font-size: 14px; line-height: 1.9; }
    .round-lines b { font-family: var(--serif); }
    .status-badge { display: inline-block; padding: 1px 8px; font: 700 11px var(--sans); letter-spacing: .1em; text-transform: uppercase; color: var(--cream); background: var(--ink-soft); }
    .status-hiding { background: var(--indigo); }
    .status-playing { background: var(--teal); }
    .status-round_finished { background: var(--madder); }

    /* sonuç: deftere düşülen not */
    .result-message {
      font: 600 16px/1.35 var(--serif); text-align: center; padding: 12px 8px;
      border: 2px solid currentColor; transform: rotate(-1.5deg); color: var(--ink);
    }
    .result-correct { color: var(--teal); }
    .result-wrong { color: var(--madder); }
    .result-info { color: var(--ink); border-style: dashed; }

    /* Ortak lobi katmanı */
    #klan-lobby { background: var(--cream); color: var(--ink); border: 0; border-top: 5px solid var(--madder); border-radius: 0; box-shadow: 0 6px 14px rgba(0,0,0,.4); }
    #klan-lobby small { color: var(--ink-soft); }
    #klan-lobby select { background: #fff; color: var(--ink); border: 1px solid var(--ink-soft); border-radius: 0; }
    #klan-lobby .klan-icon, #klan-toast .klan-icon { display: none; }
    #klan-toast { border-radius: 0; background: var(--indigo); color: var(--saffron); font: 600 14px var(--serif); border-bottom: 3px solid var(--saffron); }
    #klan-toast.klan-ok { background: var(--teal); color: var(--cream); }
    #klan-toast.klan-wait { background: var(--madder); color: var(--cream); }

    @media (max-width: 1024px) {
      body { overflow: auto; }
      .container { height: auto; min-height: 100vh; }
      .game-area { flex-direction: column; overflow: visible; padding-bottom: 90px; }
      .bags-container { height: 62vh; flex: none; }
      .sidebar { width: 100%; overflow: visible; }
    }
    @media (max-width: 600px) {
      .bags-container { --bag-w: 54px; --bag-h: 62px; min-height: 340px; outline-offset: -9px; border-width: 4px; }
      .bag { font-size: 17px; }
      .bag::before { top: -7px; height: 13px; }
      .bag::after { top: 5px; height: 4px; }
      .header h1 { font-size: 24px; }
      .canvas-section { padding: 10px; }
      .canvas-title { font-size: 10px; letter-spacing: .1em; }
    }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>Money Bags</h1>
      <div class="status-line"><span id="statusText">Bağlanılıyor...</span></div>
    </div>

    <div class="game-area">
      <div class="canvas-section">
        <div class="canvas-title" id="boardTitle">Kapalıçarşı &middot; keseyi bul</div>
        <div class="bags-container" id="bagsContainer"></div>
      </div>

      <div class="sidebar">
        <div class="card">
          <h3>Dükkâna gir</h3>
          <div class="join-section">
            <input id="playerName" data-klan-name type="text" placeholder="Adın" maxlength="24" autocomplete="off" />
            <button class="btn" id="joinBtn" data-klan-join>Gir</button>
          </div>
          <div class="url-info" id="urlInfo"></div>
        </div>

        <div class="card">
          <h3>Esnaf defteri</h3>
          <div id="playersList"></div>
          <button class="btn btn-full" id="startBtn" data-host-only style="display:none;">Pazarı aç</button>
        </div>

        <div class="card">
          <h3>Tur</h3>
          <div class="round-lines">
            Tur: <b id="roundNum">0</b><br>
            Durum: <span id="statusBadge" class="status-badge status-waiting">Bekleniyor</span><br>
            <span id="guesserInfo" style="display:none;">Yanlış tahmin: <b id="wrongCount">0</b></span>
          </div>
        </div>

        <div class="card" id="resultCard" style="display:none;">
          <div id="resultMessage" class="result-message"></div>
        </div>
      </div>
    </div>
  </div>

  <script>
    let ws, pid = null, isJoined = false;
    let gameState = {
      round: 0, hider_id: null, guesser_id: null, removed_bags: [], bag_positions: {},
      game_status: "waiting", players: [], last_guess_result: null, wrong_count: 0
    };

    let drag = null;          // hider's bag being shuffled: {bag, id, startX, startY, offX, offY, moved, lastSent}
    let dragEndedAt = 0;      // a drag ends with a click event; it must not count as hide/guess
    let renderPending = false; // state arrived mid-drag: redraw once the bag is dropped
    let myHiddenBag = null;   // only known to the hider
    const DRAG_THRESHOLD = 6;  // px: less is a tap (hide / guess), more is a shuffle
    const STATUS_TR = { waiting: "Bekleniyor", hiding: "Saklanıyor", playing: "Aranıyor", round_finished: "Tur bitti" };

    function $(id) { return document.getElementById(id); }
    function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

    function showURL() { $("urlInfo").textContent = "Aynı ağdakiler şu adresten girer: " + location.protocol + "//" + location.host; }

    function connectWebSocket() {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      ws = new WebSocket(protocol + '//' + window.location.host + '/ws');
      ws.onopen = () => { updateStatus("Bağlandın. Adını yazıp dükkâna gir."); };
      ws.onmessage = (event) => {
        try { handleMessage(JSON.parse(event.data)); }
        catch (e) { console.error('Failed to parse message:', e); }
      };
      ws.onerror = () => { updateStatus("Bağlantı hatası"); };
      ws.onclose = () => { updateStatus("Bağlantı koptu"); };
      // the shared lobby layer reloads the page and rejoins as the same player
    }

    function handleMessage(msg) {
      const type = msg.type;

      if (type === "joined") {
        pid = msg.pid; isJoined = true;
        $("joinBtn").textContent = "İçeride";
        $("joinBtn").disabled = true;
        $("playerName").value = msg.name || $("playerName").value;
        $("playerName").disabled = true;
        updateStatus("Hoş geldin, " + msg.name + ".");
        renderPlayers(); renderBags(); updateRoundInfo();
      }

      else if (type === "state") {
        gameState.players = msg.players || [];
        gameState.round = msg.round || 0;
        gameState.hider_id = msg.hider_id;
        gameState.guesser_id = msg.guesser_id;
        gameState.removed_bags = msg.removed_bags || [];
        gameState.bag_positions = msg.bag_positions || {};
        gameState.game_status = msg.game_status || "waiting";
        gameState.last_guess_result = msg.last_guess_result;
        gameState.wrong_count = msg.wrong_count || 0;
        renderPlayers(); renderBags(); updateStatusBadge(); updateRoundInfo();
      }

      else if (type === "round_start") {
        myHiddenBag = null;
        $("resultCard").style.display = "none";
        updateStatus("Tur başladı: " + msg.hider_name + " parayı saklıyor...");
      }

      else if (type === "you_hid") {
        myHiddenBag = msg.bag;
        renderBags();
        updateStatus("Para " + (msg.bag + 1) + " numaralı kesede. Şimdi keseleri karıştır!");
      }

      else if (type === "money_hidden") {
        if (pid !== gameState.hider_id) updateStatus("Para saklandı! " + msg.guesser_name + ", bul bakalım.");
      }

      else if (type === "player_left") {
        myHiddenBag = null;
        showResult(msg.msg, "info");
      }

      else if (type === "error") {
        showResult(msg.msg || msg.message || "Bir sorun oldu", "info");
      }

      else if (type === "guess_result") {
        if (msg.result === "correct") {
          showResult(msg.guesser_name + " buldu! +" + msg.score + " puan", "correct");
          const correctBag = document.querySelector('.bag[data-index="' + msg.bag + '"]');
          if (correctBag) { correctBag.classList.add("correct"); setTimeout(() => correctBag.classList.remove("correct"), 900); }
        } else if (msg.result === "wrong") {
          showResult("Boş kese! " + msg.remaining + " kese kaldı", "wrong");
        } else if (msg.result === "lose") {
          showResult("Bulamadı. Para " + (msg.correct_bag + 1) + " numaralı keseydi. " + msg.hider_name + " +" + msg.score + " puan", "wrong");
        }
      }

      else if (type === "roles_swapped") {
        myHiddenBag = null;
        showResult("Roller değişti: şimdi " + msg.hider_name + " saklıyor", "info");
      }

      else if (type === "bag_moved") {
        const bag = String(msg.bag);
        if (gameState.bag_positions[bag]) {
          gameState.bag_positions[bag] = { x: msg.x, y: msg.y };
          // move just that bag (a full re-render would drop the bag the hider is dragging)
          const node = document.querySelector('.bag[data-index="' + bag + '"]');
          if (node && !(drag && drag.bag === node)) placeBag(node, gameState.bag_positions[bag]);
        }
      }
    }

    function renderPlayers() {
      const list = $("playersList");
      list.textContent = "";
      for (const p of gameState.players) {
        const row = el("div", "player-pill");
        let role = "";
        if (p.id === gameState.hider_id) { row.classList.add("hider"); role = "saklayan"; }
        if (p.id === gameState.guesser_id) { row.classList.add("guesser"); role = "arayan"; }
        if (p.id === pid) row.classList.add("me");
        const who = el("span", "who", p.name);
        if (role) who.appendChild(el("span", "role", role));
        row.appendChild(who);
        const sc = el("span", "score", String(p.score));
        sc.appendChild(el("small", "", " akçe"));
        row.appendChild(sc);
        list.appendChild(row);
      }
      const canStart = gameState.game_status === "waiting" && gameState.players.length >= 2 && isJoined;
      $("startBtn").style.display = canStart ? "block" : "none";
    }

    function renderBags() {
      if (drag) { renderPending = true; return; }   // don't pull the bag out from under the finger
      const container = $("bagsContainer");
      container.textContent = "";
      for (let i = 0; i < 10; i++) {
        const pos = gameState.bag_positions[String(i)] || { x: (i % 5) / 4, y: 0.1 + Math.floor(i / 5) * 0.8 };
        const bag = el("div", "bag", String(i + 1));
        if (gameState.removed_bags.includes(i)) bag.classList.add("removed");
        if (i === myHiddenBag && pid === gameState.hider_id) bag.classList.add("money-here");
        placeBag(bag, pos);
        bag.dataset.index = i;
        bag.addEventListener("pointerdown", onBagDragStart);
        bag.addEventListener("pointermove", onBagDragMove);
        bag.addEventListener("pointerup", onBagDragEnd);
        bag.addEventListener("pointercancel", onBagDragEnd);
        container.appendChild(bag);
      }
      container.classList.toggle("can-drag", canShuffle());
      const picking = (pid === gameState.hider_id && gameState.game_status === "hiding") ||
                      (pid === gameState.guesser_id && gameState.game_status === "playing");
      container.classList.toggle("can-pick", isJoined && picking);
    }

    // Positions are fractions of the free board area, so every screen shows the whole board
    function placeBag(bag, pos) {
      bag.style.left = 'calc((100% - var(--bag-w)) * ' + pos.x + ')';
      bag.style.top = 'calc((100% - var(--bag-h)) * ' + pos.y + ')';
    }

    function canShuffle() {
      return isJoined && pid === gameState.hider_id &&
        (gameState.game_status === "hiding" || gameState.game_status === "playing");
    }

    function onBagDragStart(e) {
      const bag = e.currentTarget;
      if (!canShuffle() || bag.classList.contains("removed")) return;
      if (e.pointerType === "mouse" && e.button !== 0) return;
      const rect = bag.getBoundingClientRect();
      drag = { bag, id: e.pointerId, startX: e.clientX, startY: e.clientY,
               offX: e.clientX - rect.left, offY: e.clientY - rect.top, moved: false, lastSent: 0 };
      try { bag.setPointerCapture(e.pointerId); } catch (err) { /* pointer already gone */ }
    }

    function dragFraction(e) {
      const box = $("bagsContainer").getBoundingClientRect();
      const freeW = box.width - drag.bag.offsetWidth;
      const freeH = box.height - drag.bag.offsetHeight;
      const clamp = (v) => Math.max(0, Math.min(1, v));
      return {
        x: freeW > 0 ? clamp((e.clientX - box.left - drag.offX) / freeW) : 0,
        y: freeH > 0 ? clamp((e.clientY - box.top - drag.offY) / freeH) : 0,
      };
    }

    function sendBagMove(pos) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "bag_move", data: { bag: parseInt(drag.bag.dataset.index), x: pos.x, y: pos.y } }));
      }
    }

    function onBagDragMove(e) {
      if (!drag || e.pointerId !== drag.id) return;
      if (!drag.moved) {
        if (Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) < DRAG_THRESHOLD) return;
        drag.moved = true;
        drag.bag.classList.add("dragging");
      }
      e.preventDefault();
      const pos = dragFraction(e);
      placeBag(drag.bag, pos);
      // live updates (throttled) so the guesser can follow the shuffle
      const now = Date.now();
      if (now - drag.lastSent > 60) { drag.lastSent = now; sendBagMove(pos); }
    }

    function onBagDragEnd(e) {
      if (!drag || e.pointerId !== drag.id) return;
      const d = drag;
      if (d.moved) {
        const pos = dragFraction(e);
        placeBag(d.bag, pos);
        gameState.bag_positions[d.bag.dataset.index] = pos;
        sendBagMove(pos);
        d.bag.classList.remove("dragging");
        dragEndedAt = Date.now();          // the click that follows this drag is not a pick
      }
      drag = null;
      if (renderPending) { renderPending = false; renderBags(); }
    }

    function onBagClick(e) {
      if (Date.now() - dragEndedAt < 400) return;
      const target = e.target.closest ? e.target.closest(".bag") : e.target;
      if (!target || !target.classList.contains("bag") || target.classList.contains("removed")) return;
      const bagIndex = parseInt(target.dataset.index);
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      // the hider picks the bag for the money
      if (pid === gameState.hider_id && gameState.game_status === "hiding") {
        ws.send(JSON.stringify({ type: "hide", data: { bag: bagIndex } }));
        return;
      }
      // only the guesser can guess
      if (pid === gameState.guesser_id && gameState.game_status === "playing") {
        ws.send(JSON.stringify({ type: "guess", data: { bag: bagIndex } }));
      }
    }

    function showResult(text, kind) {
      const div = $("resultMessage");
      div.textContent = text;
      div.className = "result-message result-" + kind;
      $("resultCard").style.display = "block";
    }

    function updateStatusBadge() {
      const badge = $("statusBadge");
      badge.className = "status-badge status-" + gameState.game_status;
      badge.textContent = STATUS_TR[gameState.game_status] || gameState.game_status;
    }

    function updateRoundInfo() {
      $("roundNum").textContent = gameState.round;
      $("wrongCount").textContent = gameState.wrong_count;
      const st = gameState.game_status;
      $("guesserInfo").style.display = (st === "playing" || st === "round_finished") ? "inline" : "none";

      const title = $("boardTitle");
      if (st === "hiding" && pid === gameState.hider_id) {
        title.textContent = "Bir keseye dokun: para oraya";
        updateStatus("Saklayan sensin: parayı koyacağın keseye dokun.");
      } else if (st === "hiding") {
        title.textContent = "Para saklanıyor";
        updateStatus("Saklayanın parayı koymasını bekle...");
      } else if (st === "playing" && pid === gameState.hider_id) {
        title.textContent = "Keseleri sürükleyip karıştır";
      } else if (st === "playing" && pid === gameState.guesser_id) {
        title.textContent = "Paranın olduğu keseye dokun";
      } else if (st === "playing") {
        title.textContent = "Arayan seçiyor";
      } else if (st === "waiting") {
        title.textContent = "Kapalıçarşı · keseyi bul";
        if (isJoined) updateStatus(gameState.players.length >= 2 ? "Herkes hazır, ev sahibi pazarı açabilir." : "İkinci oyuncu bekleniyor...");
      }
    }

    function updateStatus(text) { $("statusText").textContent = text; }

    $("joinBtn").addEventListener("click", () => {
      const name = ($("playerName").value || "Misafir").trim();
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "join", name: name }));
    });
    $("startBtn").addEventListener("click", () => {
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "start_game" }));
    });
    $("bagsContainer").addEventListener("click", onBagClick);

    showURL();
    renderBags();
    connectWebSocket();
  </script>
</body>
</html>
"""

# --- Initialize and run ---
def main():
    print("💰 Money Bags - LAN Edition")
    print("=" * 50)
    app = create_app(INDEX_HTML)
    run_server(app)

if __name__ == "__main__":
    main()
