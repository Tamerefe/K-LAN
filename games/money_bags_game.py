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
        await broadcast(build_payload("error", msg="Need 2 players to start"))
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
        await broadcast(build_payload("player_left", msg="A player left - starting a new round"))
        await start_game()
    else:
        game_state["hider_id"] = None
        game_state["guesser_id"] = None
        game_state["money_bag"] = None
        game_state["removed_bags"] = set()
        game_state["game_status"] = "waiting"
        await broadcast(build_payload("player_left", msg="A player left - waiting for 2 players"))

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
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Money Bags - LAN Game</title>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;700&display=swap" rel="stylesheet">
  <style>
    * { box-sizing: border-box; }
    
    body {
      font-family: 'Segoe UI', 'Poppins', Roboto, Helvetica, Arial, sans-serif;
      margin: 0;
      padding: 0;
      background: linear-gradient(135deg, #1a1a22 0%, #0f0f14 100%);
      color: #e0e0e0;
      min-height: 100vh;
      overflow: hidden;
    }
    
    .container {
      width: 100%;
      height: 100vh;
      display: flex;
      flex-direction: column;
    }
    
    .header {
      background: linear-gradient(180deg, #1a1a24, #0f0f14);
      color: #d4af37;
      padding: 16px 20px;
      text-align: center;
      box-shadow: 0 2px 8px rgba(0,0,0,0.3);
      border-bottom: 1px solid #333;
    }
    
    .header h1 {
      margin: 0;
      font-size: 28px;
      font-weight: 600;
    }
    
    .status-line {
      font-size: 12px;
      opacity: 0.8;
      margin-top: 5px;
      color: #a89f6e;
    }
    
    .game-area {
      flex: 1;
      display: flex;
      gap: 12px;
      padding: 12px;
      overflow: hidden;
    }
    
    .canvas-section {
      flex: 1;
      background: linear-gradient(135deg, #0f0f14 0%, #1a1a22 100%);
      border-radius: 12px;
      padding: 12px;
      overflow: auto;
      position: relative;
      border: 1px solid #2a2a3a;
      box-shadow: 0 2px 12px rgba(0,0,0,0.4);
    }
    
    .canvas-title {
      color: #d4af37;
      font-weight: 500;
      font-size: 12px;
      margin-bottom: 10px;
      opacity: 0.85;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }
    
    .bags-container {
      --bag-w: 85px;
      --bag-h: 95px;
      position: relative;
      width: 100%;
      height: 100%;
      min-height: 400px;
      overflow: hidden;
      background: linear-gradient(135deg, #0d0d11 0%, #15151d 100%);
      border-radius: 8px;
      border: 1px solid #24242d;
      box-shadow: inset 0 1px 4px rgba(0,0,0,0.5);
    }
    
    .bag {
      position: absolute;
      width: var(--bag-w);
      height: var(--bag-h);
      background: linear-gradient(135deg, #d4a860 0%, #c99644 50%, #b8860b 100%);
      border-radius: 16px;
      cursor: pointer;
      user-select: none;
      -webkit-user-select: none;
      -webkit-touch-callout: none;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 600;
      color: #2a2410;
      font-size: 20px;
      transition: all 0.25s ease;
      box-shadow:
        0 8px 20px rgba(0,0,0,0.4),
        inset 0 2px 4px rgba(255,255,255,0.15),
        0 0 1px rgba(212,175,55,0.3);
      border: 1px solid #9d7b2b;
    }
    
    .bag:hover {
      transform: scale(1.08) translateY(-4px);
      box-shadow:
        0 10px 28px rgba(0,0,0,0.5),
        inset 0 2px 4px rgba(255,255,255,0.2),
        0 0 8px rgba(212,175,55,0.4);
    }
    
    .bag.removed {
      opacity: 0.15;
      cursor: not-allowed;
      transform: scale(0.8);
      filter: grayscale(100%) brightness(0.6);
    }
    
    /* only the hider can shuffle: a drag on a bag must not scroll the page */
    .bags-container.can-drag .bag { cursor: grab; touch-action: none; }
    .bag.dragging {
      cursor: grabbing;
      transition: none;
      transform: scale(1.12);
      opacity: 0.85;
      z-index: 10;
    }
    
    @keyframes bagWin {
      0% { transform: scale(1) rotate(0deg); }
      25% { transform: scale(1.15) rotate(-4deg); }
      50% { transform: scale(1.1) rotate(4deg); }
      75% { transform: scale(1.18) rotate(-3deg); }
      100% { transform: scale(1.12) rotate(0deg); }
    }
    
    .bag.correct {
      animation: bagWin 0.5s ease-out;
      box-shadow:
        0 10px 30px rgba(212,175,55,0.5),
        inset 0 2px 4px rgba(255,255,255,0.25),
        0 0 15px rgba(212,175,55,0.5);
    }
    
    .sidebar {
      width: 260px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      overflow-y: auto;
    }
    
    .card {
      background: linear-gradient(135deg, #1a1a24 0%, #0f0f14 100%);
      border-radius: 10px;
      padding: 14px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.3);
      border: 1px solid #2a2a3a;
      color: #d4af37;
    }
    
    .card h3 {
      margin: 0 0 10px 0;
      font-size: 11px;
      color: #d4af37;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      opacity: 0.8;
    }
    
    .player-pill {
      background: linear-gradient(135deg, #1a1a24, #0f0f14);
      border-radius: 8px;
      padding: 8px 11px;
      margin: 4px 0;
      font-size: 12px;
      border-left: 3px solid #d4af37;
      display: flex;
      justify-content: space-between;
      color: #e0e0e0;
      border: 1px solid #2a2a3a;
    }
    
    .player-pill.hider {
      border-left-color: #e86c6c;
      background: linear-gradient(135deg, #2a1a18, #0f0a08);
    }
    
    .player-pill.guesser {
      border-left-color: #6ce8d4;
      background: linear-gradient(135deg, #1a2a28, #0a0f0d);
    }
    
    .score {
      font-weight: 600;
      color: #d4af37;
    }
    
    .btn {
      padding: 9px 14px;
      border: none;
      border-radius: 8px;
      background: linear-gradient(135deg, #d4a860, #c99644);
      color: #1a1a1a;
      font-weight: 600;
      cursor: pointer;
      font-size: 12px;
      transition: all 0.25s ease;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      box-shadow: 0 4px 12px rgba(0,0,0,0.2);
      border: 1px solid #9d7b2b;
    }
    
    .btn:hover {
      transform: translateY(-2px);
      box-shadow: 0 6px 16px rgba(0,0,0,0.3);
    }
    
    .btn:active {
      transform: translateY(0);
    }
    
    .btn-full {
      width: 100%;
      margin: 6px 0;
    }
    
    .join-section input {
      width: 100%;
      padding: 8px 10px;
      border: 1px solid #2a2a3a;
      border-radius: 8px;
      margin-bottom: 6px;
      font-size: 12px;
      background: #0f0f14;
      color: #d4af37;
    }
    
    .join-section input::placeholder {
      color: #555;
    }
    
    .status-badge {
      display: inline-block;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 10px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.3px;
    }
    
    .status-waiting {
      background: #3a3a2a;
      color: #d4a860;
    }
    
    .status-hiding {
      background: #3a2a3a;
      color: #e0a0ff;
    }

    .bag.money-here {
      outline: 3px solid #FFD700;
      outline-offset: 3px;
    }

    .status-playing {
      background: #2a3a38;
      color: #6ce8d4;
    }
    
    .status-finished {
      background: #3a2a2a;
      color: #e86c6c;
    }
    
    .result-message {
      background: linear-gradient(135deg, #1a1a24, #0f0f14);
      border-radius: 8px;
      padding: 10px;
      text-align: center;
      font-weight: 600;
      font-size: 12px;
      margin-top: 8px;
      min-height: 30px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: #d4af37;
      border: 1px solid #2a2a3a;
    }
    
    .result-correct {
      background: linear-gradient(135deg, #2a3a2a, #0a1a0a);
      color: #90ee90;
      border: 1px solid #6cc86c;
    }
    
    .result-wrong {
      background: linear-gradient(135deg, #3a2a2a, #1a0a0a);
      color: #e86c6c;
      border: 1px solid #c86c6c;
    }
    
    .join-section {
      display: flex;
      gap: 6px;
    }
    
    .join-section input {
      flex: 1;
      margin: 0;
    }
    
    .url-info {
      font-size: 10px;
      color: #a89f6e;
      margin-top: 6px;
      word-break: break-all;
      line-height: 1.4;
    }
    
    @media (max-width: 600px) {
      .bags-container { --bag-w: 56px; --bag-h: 64px; }
      .bag { font-size: 17px; border-radius: 12px; }
    }

    @media (max-width: 1024px) {
      .game-area {
        flex-direction: column;
      }
      
      .sidebar {
        width: 100%;
        flex-direction: row;
        flex-wrap: wrap;
        max-height: 140px;
      }
      
      .card {
        flex: 1;
        min-width: 180px;
      }
    }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>💰 Money Bags</h1>
      <div class="status-line">
        <span id="statusText">Waiting to connect...</span>
      </div>
    </div>
    
    <div class="game-area">
      <div class="canvas-section">
        <div class="canvas-title">Game Board - Drag bags to shuffle!</div>
        <div class="bags-container" id="bagsContainer"></div>
      </div>
      
      <div class="sidebar">
        <div class="card">
          <h3>Join Game</h3>
          <div class="join-section">
            <input id="playerName" data-klan-name type="text" placeholder="Your name" value="Player" />
            <button class="btn" id="joinBtn" data-klan-join>Join</button>
          </div>
          <div class="url-info" id="urlInfo"></div>
        </div>
        
        <div class="card">
          <h3>Players</h3>
          <div id="playersList"></div>
          <button class="btn btn-full" id="startBtn" data-host-only style="display:none; margin-top: 8px;">Start Game</button>
        </div>
        
        <div class="card">
          <h3>Round Info</h3>
          <div style="font-size: 13px; line-height: 1.6; color: #FFD700;">
            Round: <strong id="roundNum">0</strong><br>
            Status: <span id="statusBadge" class="status-badge status-waiting">Waiting</span><br>
            <span id="guesserInfo" style="display: none; margin-top: 8px; display: block; font-size: 12px; color: #FFB800;">
              Wrong guesses: <strong id="wrongCount">0</strong>
            </span>
          </div>
        </div>
        
        <div class="card">
          <div id="resultMessage" class="result-message" style="display:none;"></div>
        </div>
      </div>
    </div>
  </div>

  <script>
    let ws, pid = null, isJoined = false;
    let gameState = {
      round: 0,
      hider_id: null,
      guesser_id: null,
      removed_bags: [],
      bag_positions: {},
      game_status: "waiting",
      players: [],
      last_guess_result: null,
      wrong_count: 0
    };
    
    let drag = null;          // bag being shuffled by the hider: {bag, id, startX, startY, offX, offY, moved, lastSent}
    let dragEndedAt = 0;      // a drag ends with a click event; it must not count as hide/guess
    let renderPending = false; // state arrived mid-drag: redraw once the bag is dropped
    let myHiddenBag = null;   // only known to the hider
    const DRAG_THRESHOLD = 6;  // px: less than this is a tap (hide / guess), more is a shuffle
    
    function $(id) { return document.getElementById(id); }
    
    function getHostURL() {
      const protocol = window.location.protocol;
      const host = window.location.hostname;
      const port = window.location.port;
      return `${protocol}//${host}${port ? ':' + port : ''}`;
    }
    
    function showURL() {
      $("urlInfo").textContent = "Share this URL on LAN: " + getHostURL();
    }
    
    function connectWebSocket() {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = protocol + '//' + window.location.host + '/ws';
      ws = new WebSocket(url);
      
      ws.onopen = () => {
        console.log('Connected to server');
        updateStatus("Connected");
      };
      
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          handleMessage(msg);
        } catch (e) {
          console.error('Failed to parse message:', e);
        }
      };
      
      ws.onerror = (err) => {
        console.error('WebSocket error:', err);
        updateStatus("Connection error");
      };
      
      ws.onclose = () => {
        console.log('WebSocket closed');
        updateStatus("Disconnected");
        // the shared lobby layer reloads the page and rejoins as the same player
      };
    }
    
    function handleMessage(msg) {
      const type = msg.type;
      
      if (type === "hello") {
        showURL();
      }
      
      else if (type === "joined") {
        pid = msg.pid;
        isJoined = true;
        $("joinBtn").textContent = "Joined ✓";
        $("joinBtn").disabled = true;
        $("playerName").disabled = true;
        updateStatus("Joined!");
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
        
        renderPlayers();
        renderBags();
        updateStatusBadge();
        updateRoundInfo();
        
        if (gameState.players.length >= 2 && !isJoined) {
          // Auto-show start button for first player
        }
      }
      
      else if (type === "round_start") {
        myHiddenBag = null;
        $("resultMessage").style.display = "none";
        updateStatus("Round started! " + msg.hider_name + " is hiding the money...");
      }

      else if (type === "you_hid") {
        myHiddenBag = msg.bag;
        renderBags();
        updateStatus("Money hidden in bag " + (msg.bag + 1) + ". Now shuffle!");
      }

      else if (type === "money_hidden") {
        if (pid !== gameState.hider_id) {   // the hider keeps the "hidden in bag N" message
          updateStatus("Money is hidden! " + msg.guesser_name + ", find it!");
        }
      }

      else if (type === "player_left") {
        myHiddenBag = null;
        showResult(msg.msg, "wrong");
      }
      
      else if (type === "guess_result") {
        if (msg.result === "correct") {
          showResult("✓ Correct! +" + msg.score + " points", "correct");
          // Animate the correct bag
          const correctBag = document.querySelector(`.bag[data-index="${msg.bag}"]`);
          if (correctBag) {
            correctBag.classList.add("correct");
            setTimeout(() => correctBag.classList.remove("correct"), 600);
          }
        } else if (msg.result === "wrong") {
          showResult("✗ Wrong guess! " + msg.remaining + " bags left", "wrong");
        } else if (msg.result === "lose") {
          showResult("Game Over! Money was in bag " + (msg.correct_bag + 1), "wrong");
        }
      }
      
      else if (type === "roles_swapped") {
        myHiddenBag = null;
        showResult("Roles swapped! New round starting...", "wrong");
      }
      
      else if (type === "bag_moved") {
        const bag = String(msg.bag);
        if (gameState.bag_positions[bag]) {
          gameState.bag_positions[bag] = { x: msg.x, y: msg.y };
          // move just that bag (a full re-render would drop the bag the hider is dragging)
          const el = document.querySelector(`.bag[data-index="${bag}"]`);
          if (el && !(drag && drag.bag === el)) placeBag(el, gameState.bag_positions[bag]);
        }
      }
    }
    
    function renderPlayers() {
      const list = $("playersList");
      list.innerHTML = "";
      
      for (const p of gameState.players) {
        const div = document.createElement("div");
        div.className = "player-pill";
        
        if (p.id === gameState.hider_id) div.classList.add("hider");
        if (p.id === gameState.guesser_id) div.classList.add("guesser");
        
        const role = p.id === gameState.hider_id ? "(H)" : 
                    p.id === gameState.guesser_id ? "(G)" : "";
        
        div.innerHTML = `
          <span>${p.name} ${role}</span>
          <span class="score">${p.score} pts</span>
        `;
        list.appendChild(div);
      }
      
      // Show start button only if not started and we have 2+ players
      const canStart = gameState.game_status === "waiting" && gameState.players.length >= 2 && isJoined;
      $("startBtn").style.display = canStart ? "block" : "none";
    }
    
    function renderBags() {
      if (drag) { renderPending = true; return; }   // don't pull the bag out from under the finger
      const container = $("bagsContainer");
      container.innerHTML = "";
      
      for (let i = 0; i < 10; i++) {
        const pos = gameState.bag_positions[String(i)] || { x: 10 + (i % 5) * 180, y: 10 + Math.floor(i / 5) * 180 };
        const bag = document.createElement("div");
        bag.className = "bag";
        if (gameState.removed_bags.includes(i)) bag.classList.add("removed");
        if (i === myHiddenBag && pid === gameState.hider_id) bag.classList.add("money-here");
        
        bag.textContent = i + 1;
        placeBag(bag, pos);
        bag.dataset.index = i;
        
        // Pointer events: mouse, touch and pen
        bag.addEventListener("pointerdown", onBagDragStart);
        bag.addEventListener("pointermove", onBagDragMove);
        bag.addEventListener("pointerup", onBagDragEnd);
        bag.addEventListener("pointercancel", onBagDragEnd);
        
        container.appendChild(bag);
      }
      container.classList.toggle("can-drag", canShuffle());
    }

    // Positions are fractions of the free board area, so every screen shows the whole board
    function placeBag(bag, pos) {
      bag.style.left = `calc((100% - var(--bag-w)) * ${pos.x})`;
      bag.style.top = `calc((100% - var(--bag-h)) * ${pos.y})`;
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
      const container = $("bagsContainer").getBoundingClientRect();
      const freeW = container.width - drag.bag.offsetWidth;
      const freeH = container.height - drag.bag.offsetHeight;
      const clamp = (v) => Math.max(0, Math.min(1, v));
      return {
        x: freeW > 0 ? clamp((e.clientX - container.left - drag.offX) / freeW) : 0,
        y: freeH > 0 ? clamp((e.clientY - container.top - drag.offY) / freeH) : 0,
      };
    }

    function sendBagMove(pos) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
          type: "bag_move",
          data: { bag: parseInt(drag.bag.dataset.index), x: pos.x, y: pos.y }
        }));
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
      if (e.target.classList.contains("bag") && !e.target.classList.contains("removed")) {
        const bagIndex = parseInt(e.target.dataset.index);
        
        // Hider picks the bag for the money
        if (pid === gameState.hider_id && gameState.game_status === "hiding") {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "hide", data: { bag: bagIndex } }));
          }
          return;
        }

        // Only guesser can guess
        if (pid === gameState.guesser_id && gameState.game_status === "playing") {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
              type: "guess",
              data: { bag: bagIndex }
            }));
          }
        }
      }
    }
    
    function showResult(msg, type) {
      const div = $("resultMessage");
      div.textContent = msg;
      div.style.display = "flex";
      div.className = "result-message result-" + type;
    }
    
    function updateStatusBadge() {
      const badge = $("statusBadge");
      badge.className = "status-badge status-" + gameState.game_status;
      badge.textContent = gameState.game_status;
    }
    
    function updateRoundInfo() {
      $("roundNum").textContent = gameState.round;
      $("wrongCount").textContent = gameState.wrong_count;
      
      if (pid === gameState.guesser_id && gameState.game_status === "playing") {
        $("guesserInfo").style.display = "block";
      } else {
        $("guesserInfo").style.display = "none";
      }

      if (gameState.game_status === "hiding") {
        updateStatus(pid === gameState.hider_id
          ? "You are the hider: click a bag to hide the money"
          : "Waiting for the hider to hide the money...");
      }
    }
    
    function updateStatus(text) {
      $("statusText").textContent = text;
    }
    
    // Event listeners
    $("joinBtn").addEventListener("click", () => {
      const name = ($("playerName").value || "Player").trim();
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "join", name: name }));
      }
    });
    
    $("startBtn").addEventListener("click", () => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "start_game" }));
      }
    });
    
    $("bagsContainer").addEventListener("click", onBagClick);
    
    // Initialize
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
