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

# --- Game State ---
game_state = {
    "round": 0,
    "hider_id": None,
    "guesser_id": None,
    "money_bag": None,  # 0-9, which bag has the money
    "removed_bags": set(),  # set of bag indices that have been removed
    "bag_positions": {},  # {"0": {"x": 100, "y": 200}, ...}
    "game_status": "waiting",  # waiting, playing, round_finished
    "last_guess_result": None,  # "correct", "wrong", or None
    "wrong_count": 0,  # number of wrong guesses in current round
}

def reset_game_state():
    """Reset for new round"""
    global game_state
    game_state["round"] += 1
    game_state["money_bag"] = random.randint(0, 9)
    game_state["removed_bags"] = set()
    game_state["game_status"] = "playing"
    game_state["last_guess_result"] = None
    game_state["wrong_count"] = 0
    
    # Reset bag positions to grid
    game_state["bag_positions"] = {}
    for i in range(10):
        game_state["bag_positions"][str(i)] = {
            "x": 10 + (i % 5) * 180,
            "y": 10 + (i // 5) * 180
        }

def all_players_present():
    """Check if we have at least 2 players"""
    return len(players) >= 2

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
    player_ids = list(players.keys())
    game_state["hider_id"] = player_ids[0]
    game_state["guesser_id"] = player_ids[1]
    
    reset_game_state()
    
    await broadcast(build_payload("round_start", 
                                 hider_name=players[game_state["hider_id"]]["name"],
                                 guesser_name=players[game_state["guesser_id"]]["name"],
                                 round=game_state["round"]))
    await send_state()

async def handle_guess(pid, data):
    """Handle a guess from the guesser"""
    global game_state
    
    if game_state["game_status"] != "playing":
        return
    
    if pid != game_state["guesser_id"]:
        return
    
    bag_index = data.get("bag")
    if bag_index is None or bag_index < 0 or bag_index > 9:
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
        await asyncio.sleep(2)
        await swap_roles()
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
            await asyncio.sleep(2)
            await swap_roles()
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
    
    game_state["hider_id"], game_state["guesser_id"] = \
        game_state["guesser_id"], game_state["hider_id"]
    
    reset_game_state()
    
    await broadcast(build_payload("roles_swapped",
                                 hider_name=players[game_state["hider_id"]]["name"],
                                 guesser_name=players[game_state["guesser_id"]]["name"]))
    await send_state()

async def handle_bag_move(pid, data):
    """Handle bag position update (dragging)"""
    bag_id = data.get("bag")
    x = data.get("x")
    y = data.get("y")
    
    if bag_id is not None and isinstance(x, (int, float)) and isinstance(y, (int, float)):
        if str(bag_id) in game_state["bag_positions"]:
            game_state["bag_positions"][str(bag_id)] = {"x": x, "y": y}
            await broadcast(build_payload("bag_moved", bag=bag_id, x=x, y=y))

async def handle_game_message(ws, data):
    """Handle game-specific WebSocket messages"""
    typ = data.get("type")
    pid = player_by_ws.get(ws)
    
    if typ == "start_game":
        await start_game()
    
    elif typ == "guess":
        if pid:
            await handle_guess(pid, data.get("data") or {})
    
    elif typ == "bag_move":
        if pid:
            await handle_bag_move(pid, data.get("data") or {})

# Override lan_server functions
import lan.lan_server as lan_module
lan_module.handle_game_message = handle_game_message
lan_module.send_state = send_state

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
      position: relative;
      width: 100%;
      height: 100%;
      min-height: 400px;
      background: linear-gradient(135deg, #0d0d11 0%, #15151d 100%);
      border-radius: 8px;
      border: 1px solid #24242d;
      box-shadow: inset 0 1px 4px rgba(0,0,0,0.5);
    }
    
    .bag {
      position: absolute;
      width: 85px;
      height: 95px;
      background: linear-gradient(135deg, #d4a860 0%, #c99644 50%, #b8860b 100%);
      border-radius: 16px;
      cursor: grab;
      user-select: none;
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
    
    .bag:active {
      cursor: grabbing;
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
            <input id="playerName" type="text" placeholder="Your name" value="Player" />
            <button class="btn" id="joinBtn">Join</button>
          </div>
          <div class="url-info" id="urlInfo"></div>
        </div>
        
        <div class="card">
          <h3>Players</h3>
          <div id="playersList"></div>
          <button class="btn btn-full" id="startBtn" style="display:none; margin-top: 8px;">Start Game</button>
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
    
    let draggedBag = null;
    let dragOffset = { x: 0, y: 0 };
    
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
        setTimeout(connectWebSocket, 3000);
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
        $("resultMessage").style.display = "none";
        updateStatus("Round started!");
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
        showResult("Roles swapped! New round starting...", "wrong");
      }
      
      else if (type === "bag_moved") {
        const bag = String(msg.bag);
        if (gameState.bag_positions[bag]) {
          gameState.bag_positions[bag] = { x: msg.x, y: msg.y };
          renderBags();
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
      if (gameState.game_status === "waiting" && gameState.players.length >= 2 && isJoined) {
        const startBtn = $("startBtn");
        startBtn.style.display = "block";
      }
    }
    
    function renderBags() {
      const container = $("bagsContainer");
      container.innerHTML = "";
      
      for (let i = 0; i < 10; i++) {
        const pos = gameState.bag_positions[String(i)] || { x: 10 + (i % 5) * 180, y: 10 + Math.floor(i / 5) * 180 };
        const bag = document.createElement("div");
        bag.className = "bag";
        if (gameState.removed_bags.includes(i)) bag.classList.add("removed");
        
        bag.textContent = i + 1;
        bag.style.left = pos.x + "px";
        bag.style.top = pos.y + "px";
        bag.dataset.index = i;
        
        // Drag handlers
        bag.addEventListener("mousedown", onBagDragStart);
        
        container.appendChild(bag);
      }
      
      // Document-level drag handlers
      document.addEventListener("mousemove", onBagDragMove);
      document.addEventListener("mouseup", onBagDragEnd);
    }
    
    function onBagDragStart(e) {
      if (gameState.removed_bags.includes(parseInt(e.target.dataset.index))) return;
      
      draggedBag = e.target;
      const rect = draggedBag.getBoundingClientRect();
      const containerRect = $("bagsContainer").getBoundingClientRect();
      
      dragOffset.x = e.clientX - rect.left;
      dragOffset.y = e.clientY - rect.top;
      
      draggedBag.style.opacity = "0.8";
    }
    
    function onBagDragMove(e) {
      if (!draggedBag) return;
      
      const container = $("bagsContainer");
      const containerRect = container.getBoundingClientRect();
      
      let x = e.clientX - containerRect.left - dragOffset.x;
      let y = e.clientY - containerRect.top - dragOffset.y;
      
      // Clamp to container
      x = Math.max(0, Math.min(x, containerRect.width - 70));
      y = Math.max(0, Math.min(y, containerRect.height - 80));
      
      draggedBag.style.left = x + "px";
      draggedBag.style.top = y + "px";
    }
    
    function onBagDragEnd(e) {
      if (!draggedBag) return;
      
      draggedBag.style.opacity = "1";
      
      const bagIndex = parseInt(draggedBag.dataset.index);
      const x = parseInt(draggedBag.style.left);
      const y = parseInt(draggedBag.style.top);
      
      // Send to server
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
          type: "bag_move",
          data: { bag: bagIndex, x: x, y: y }
        }));
      }
      
      draggedBag = null;
    }
    
    function onBagClick(e) {
      if (e.target.classList.contains("bag") && !e.target.classList.contains("removed")) {
        const bagIndex = parseInt(e.target.dataset.index);
        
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
if __name__ == "__main__":
    app = create_app(INDEX_HTML)
    run_server(app)
