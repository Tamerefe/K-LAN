# trustnoone_game.py
# Trust No One - Social Deduction Game

import asyncio
import os
import random
import sys

# LAN server modülünü ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import (
    create_app, run_server, broadcast, build_payload, 
    players, player_by_ws, clients
)

# --- Oyun Ayarları ---
TASK_TIME = 15
VOTE_TIME = 20
WIN_PROGRESS = 100
SABOTAGE_PENALTY = -5
TASK_REWARD = 8
MIN_PLAYERS = 3

TASK_CARDS = [
    "Yönlendiriciyi sıfırla",
    "Güvenlik duvarını denetle",
    "Veritabanı yedeği al",
    "Kamera kayıtlarını doğrula",
    "Yamaları yükle",
    "Kayıt dosyalarını tara",
    "Jeneratörü yeniden başlat",
    "Güvenlik denetimi yap",
    "Ağ hattına ping at",
    "Sistem tanılamasını çalıştır"
]

# --- Oyun Durumu ---
game_state = {
    "started": False,
    "phase": "lobby",
    "roles": {},
    "alive": set(),
    "progress": 0,
    "round": 0,
    "current_task": None,
    "choices": {},
    "votes": {},
    "saboteur": None,
    "timer": 0,
    "eliminated": []
}
game_task = None  # çalışan oyun döngüsü (asyncio.Task)

async def send_state():
    """Oyun durumunu tüm oyunculara gönder"""
    state = {
        # Lobide (oyun başlamadan) herkes hayatta sayılır
        "players": [{"id": pid, "name": p["name"], "score": p["score"],
                     "alive": pid in game_state["alive"] or not game_state["started"]}
                    for pid, p in players.items()],
        "started": game_state["started"],
        "phase": game_state["phase"],
        "progress": game_state["progress"],
        "round": game_state["round"],
        "current_task": game_state["current_task"],
        "timer": game_state["timer"],
        "alive_count": len(game_state["alive"]) if game_state["started"] else len(players),
        "eliminated": game_state["eliminated"]
    }
    await broadcast(build_payload("state", **state))

async def handle_game_message(ws, data):
    """Oyundan gelen mesajları işle"""
    global game_task
    typ = data.get("type")
    # ("join" mesajını lan_server karşılar; isim orada temizlenir)

    pid = player_by_ws.get(ws)
    if not pid:
        return
    
    if typ == "start_game":
        game_running = game_task is not None and not game_task.done()
        if not game_state["started"] and not game_running and len(players) >= MIN_PLAYERS:
            # Oyun döngüsü arka planda çalışır; aksi halde "Başlat"a basan
            # oyuncunun bağlantısı oyun bitene kadar kilitlenir.
            game_task = asyncio.create_task(start_game())
    
    elif typ == "submit_action":
        if game_state["phase"] == "task" and pid in game_state["alive"]:
            action = data.get("action")
            if action in ["DO", "SKIP", "SABOTAGE"]:
                if action == "SABOTAGE" and game_state["roles"].get(pid) != "saboteur":
                    return
                game_state["choices"][pid] = action
                await send_state()
    
    elif typ == "vote":
        if game_state["phase"] == "meeting" and pid in game_state["alive"]:
            target = data.get("target")
            if target != "skip" and target not in game_state["alive"]:
                return
            game_state["votes"][pid] = target
            await send_state()
    
    elif typ == "reset_game":
        if game_task is not None and not game_task.done():
            game_task.cancel()
        await reset_game()

async def start_game():
    """Oyunu başlat"""
    if len(players) < MIN_PLAYERS:
        await broadcast(build_payload("error", message=f"En az {MIN_PLAYERS} oyuncu gerekli!"))
        return
    
    game_state["started"] = True
    game_state["phase"] = "lobby"
    game_state["alive"] = set(players.keys())
    game_state["progress"] = 0
    game_state["round"] = 0
    game_state["eliminated"] = []
    game_state["roles"] = {}
    
    player_ids = list(players.keys())
    saboteur_id = random.choice(player_ids)
    game_state["saboteur"] = saboteur_id
    
    for pid in player_ids:
        role = "saboteur" if pid == saboteur_id else "crew"
        game_state["roles"][pid] = role
        
        ws = [w for w, p in player_by_ws.items() if p == pid][0] if pid in player_by_ws.values() else None
        if ws:
            try:
                await ws.send_str(build_payload("your_role", role=role, is_saboteur=(role == "saboteur")))
            except:
                pass
    
    await send_state()
    await broadcast(build_payload("game_started"))
    await asyncio.sleep(2)
    await start_task_round()

async def start_task_round():
    """Yeni görev turu başlat"""
    if game_state["progress"] >= WIN_PROGRESS:
        await end_game("crew")
        return
    
    crew_count = sum(1 for pid in game_state["alive"] if game_state["roles"].get(pid) == "crew")
    if crew_count <= 1:
        await end_game("saboteur")
        return
    
    game_state["round"] += 1
    game_state["phase"] = "task"
    game_state["current_task"] = random.choice(TASK_CARDS)
    game_state["choices"] = {}
    game_state["timer"] = TASK_TIME
    
    await send_state()
    await broadcast(build_payload("task_started", task=game_state["current_task"], time=TASK_TIME))
    
    for i in range(TASK_TIME, 0, -1):
        game_state["timer"] = i
        await send_state()
        await asyncio.sleep(1)
    
    await end_task_round()

async def end_task_round():
    """Görev turunu bitir"""
    sabotaged = False
    task_done_count = 0
    
    for pid in game_state["alive"]:
        choice = game_state["choices"].get(pid, "SKIP")
        if choice == "SABOTAGE":
            sabotaged = True
        elif choice == "DO":
            task_done_count += 1
    
    if sabotaged:
        game_state["progress"] += SABOTAGE_PENALTY
        result = "sabotaged"
    else:
        game_state["progress"] += TASK_REWARD
        result = "success"
    
    game_state["progress"] = max(0, min(WIN_PROGRESS, game_state["progress"]))
    
    await send_state()
    await broadcast(build_payload("task_result", result=result, progress=game_state["progress"], sabotaged=sabotaged))
    
    if game_state["progress"] >= WIN_PROGRESS:
        await end_game("crew")
        return
    
    await asyncio.sleep(3)
    await start_meeting()

async def start_meeting():
    """Oylama toplantısı başlat"""
    game_state["phase"] = "meeting"
    game_state["votes"] = {}
    game_state["timer"] = VOTE_TIME
    
    await send_state()
    await broadcast(build_payload("meeting_started", time=VOTE_TIME))
    
    for i in range(VOTE_TIME, 0, -1):
        game_state["timer"] = i
        await send_state()
        await asyncio.sleep(1)
    
    await end_meeting()

async def end_meeting():
    """Oylamayı bitir ve sonucu değerlendir"""
    vote_counts = {}
    for pid in game_state["alive"]:
        target = game_state["votes"].get(pid, "skip")
        if target != "skip":
            vote_counts[target] = vote_counts.get(target, 0) + 1
    
    if vote_counts:
        max_votes = max(vote_counts.values())
        top_voted = [pid for pid, count in vote_counts.items() if count == max_votes]
        
        if len(top_voted) == 1:
            eliminated_pid = top_voted[0]
            game_state["alive"].discard(eliminated_pid)
            game_state["eliminated"].append(eliminated_pid)
            
            eliminated_name = players.get(eliminated_pid, {}).get("name", "Ayrılan oyuncu")
            was_saboteur = game_state["roles"][eliminated_pid] == "saboteur"
            
            await broadcast(build_payload("player_eliminated", pid=eliminated_pid, name=eliminated_name, was_saboteur=was_saboteur))
            
            if was_saboteur:
                await asyncio.sleep(3)
                await end_game("crew")
                return
        else:
            await broadcast(build_payload("vote_tie"))
    else:
        await broadcast(build_payload("no_elimination"))
    
    await send_state()
    
    crew_count = sum(1 for pid in game_state["alive"] if game_state["roles"].get(pid) == "crew")
    if crew_count <= 1:
        await asyncio.sleep(3)
        await end_game("saboteur")
        return
    
    await asyncio.sleep(3)
    await start_task_round()

async def end_game(winner):
    """Oyunu bitir"""
    game_state["phase"] = "ended"
    
    if winner == "crew":
        for pid in players:
            if game_state["roles"].get(pid) == "crew" and pid in game_state["alive"]:
                players[pid]["score"] += 100
    else:
        saboteur_pid = game_state["saboteur"]
        if saboteur_pid in players:
            players[saboteur_pid]["score"] += 200
    
    await send_state()
    await broadcast(build_payload("game_ended", winner=winner, saboteur_pid=game_state["saboteur"], 
                                  saboteur_name=players.get(game_state["saboteur"], {}).get("name", "Unknown")))

async def on_player_joined(ws, pid):
    """Oyun sürerken sayfası yenilenen oyuncuya rolünü ve o anki aşamayı yeniden gönder"""
    if not game_state["started"] or pid not in game_state["roles"]:
        return
    role = game_state["roles"][pid]
    await ws.send_str(build_payload("your_role", role=role, is_saboteur=(role == "saboteur")))
    await ws.send_str(build_payload("game_started"))
    if game_state["phase"] == "task":
        await ws.send_str(build_payload("task_started", task=game_state["current_task"], time=game_state["timer"]))
    elif game_state["phase"] == "meeting":
        await ws.send_str(build_payload("meeting_started", time=game_state["timer"]))

async def reset_game():
    """Oyunu sıfırla"""
    game_state["started"] = False
    game_state["phase"] = "lobby"
    game_state["roles"] = {}
    game_state["alive"] = set()
    game_state["progress"] = 0
    game_state["round"] = 0
    game_state["current_task"] = None
    game_state["choices"] = {}
    game_state["votes"] = {}
    game_state["saboteur"] = None
    game_state["eliminated"] = []
    await send_state()
    await broadcast(build_payload("game_reset"))

# --- HTML Arayüzü ---
INDEX_HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Trust No One</title>
<style>
/* Tesis kontrol odası: çelik panel, amber göstergeler, Dymo etiketler, kapaklı şalter */
:root {
  --steel: #3a3f3b;
  --steel-2: #2f3431;
  --steel-3: #4a504b;
  --edge: #1d201e;
  --amber: #ffb43a;
  --amber-dim: #5a3d10;
  --led-bg: #140d04;
  --green: #4fae5a;
  --red: #c8342c;
  --red-dark: #7d1d18;
  --yellow: #e9b923;
  --label: #c9cdc6;
  --ind: Bahnschrift, "DIN Alternate", "Arial Narrow", "Roboto Condensed", sans-serif;
  --mono: Consolas, "Lucida Console", "Courier New", monospace;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: var(--ind);
  color: var(--label);
  min-height: 100vh;
  padding: 16px 12px 90px;
  background-color: #222623;
  background-image: repeating-linear-gradient(0deg, rgba(255,255,255,.018) 0 1px, transparent 1px 3px);
}
.container { max-width: 900px; margin: 0 auto; }
.hidden { display: none !important; }

/* Üst levha: perçinli çelik plaka */
.plate {
  background: var(--steel);
  background-image: linear-gradient(180deg, rgba(255,255,255,.06), rgba(0,0,0,.08));
  border: 1px solid var(--edge);
  box-shadow: inset 0 1px 0 rgba(255,255,255,.08), 0 4px 0 #161917, 0 10px 18px rgba(0,0,0,.5);
  padding: 18px 20px;
  margin-bottom: 16px;
  position: relative;
}
.plate::before, .plate::after {
  content: '';
  position: absolute;
  top: 7px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 35%, #8c918b, #3c403c 70%);
  box-shadow: 0 0 0 1px #1d201e;
}
.plate::before { left: 7px; }
.plate::after { right: 7px; }
.plate-title {
  flex-wrap: wrap;
  font: 600 12px var(--ind);
  letter-spacing: .28em;
  text-transform: uppercase;
  color: #9aa096;
  margin-bottom: 12px;
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
}

.masthead { display: flex; align-items: stretch; justify-content: space-between; gap: 12px; }
.masthead h1 {
  font: 700 clamp(1.5rem, 6vw, 2.3rem)/1 var(--ind);
  letter-spacing: .12em;
  color: #e5e8e1;
  text-transform: uppercase;
}
.masthead .sub { font: 12px var(--mono); color: #8d938a; letter-spacing: .14em; margin-top: 6px; text-transform: uppercase; }
.hazard {
  width: 64px;
  flex: none;
  background: repeating-linear-gradient(-45deg, var(--yellow) 0 9px, #1b1b1b 9px 18px);
  border: 2px solid var(--edge);
}

/* Amber gösterge penceresi */
.led {
  background: var(--led-bg);
  border: 2px solid var(--edge);
  box-shadow: inset 0 2px 8px rgba(0,0,0,.8);
  color: var(--amber);
  font-family: var(--mono);
  text-shadow: 0 0 6px rgba(255,180,58,.45);
  padding: 10px 14px;
  text-transform: uppercase;
  letter-spacing: .08em;
}

/* Dymo etiket: siyah bant, kabartma beyaz harf */
.dymo {
  display: inline-block;
  background: #151515;
  color: #f2f2ee;
  font: 700 13px/1 var(--mono);
  letter-spacing: .14em;
  text-transform: uppercase;
  padding: 5px 8px 4px;
  border-radius: 2px;
  box-shadow: 0 1px 0 rgba(255,255,255,.12), inset 0 -1px 0 rgba(255,255,255,.08);
  text-shadow: 0 1px 0 #000, 0 -1px 0 rgba(255,255,255,.25);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Katılma */
#join-screen { max-width: 420px; margin: 30px auto; }
#join-screen .led { font-size: 15px; margin-bottom: 14px; }
#join-screen input {
  width: 100%;
  font: 1.3rem var(--mono);
  color: var(--amber);
  background: var(--led-bg);
  border: 2px solid var(--edge);
  box-shadow: inset 0 2px 8px rgba(0,0,0,.8);
  padding: 12px 14px;
  outline: none;
  margin-bottom: 14px;
  text-transform: uppercase;
}
#join-screen input::placeholder { color: var(--amber-dim); }
#join-screen input:focus { border-color: var(--amber-dim); }
#game-screen { display: none; }

/* Fiziksel düğmeler */
button { font-family: var(--ind); cursor: pointer; }
.push {
  border: 0;
  border-radius: 4px;
  padding: 16px 22px;
  min-width: 110px;
  font: 700 1.05rem var(--ind);
  letter-spacing: .16em;
  text-transform: uppercase;
  color: #111;
  background: #c9cdc6;
  border-bottom: 5px solid #8e928b;
  box-shadow: 0 0 0 3px var(--edge), 0 6px 10px rgba(0,0,0,.45);
  transition: transform .06s, border-bottom-width .06s;
}
.push:active, .push.latched { transform: translateY(3px); border-bottom-width: 2px; }
.push.latched { box-shadow: 0 0 0 3px var(--edge), 0 0 0 6px var(--amber-dim), 0 3px 6px rgba(0,0,0,.45); }
.push:disabled { opacity: .45; cursor: not-allowed; transform: none; border-bottom-width: 5px; }
.push.go { background: var(--green); border-bottom-color: #2d6b34; color: #0d1a0f; }
.push.gray { background: #7d827b; border-bottom-color: #4e524c; color: #111; }
.push.amber { background: var(--amber); border-bottom-color: #a86e16; color: #2a1800; }
.push.wide { width: 100%; padding: 18px; font-size: 1.15rem; }

/* Rol kartı: tesis kimlik kartı */
#roleCard { display: flex; align-items: center; gap: 16px; }
.id-photo {
  width: 58px;
  height: 70px;
  flex: none;
  background: #1d201e;
  border: 2px solid #5b615a;
  position: relative;
  overflow: hidden;
}
.id-photo::before { content: ''; position: absolute; left: 50%; top: 12px; width: 24px; height: 24px; margin-left: -12px; border-radius: 50%; background: #5b615a; }
.id-photo::after { content: ''; position: absolute; left: 50%; bottom: -14px; width: 44px; height: 34px; margin-left: -22px; border-radius: 50% 50% 0 0; background: #5b615a; }
.role-badge {
  display: inline-block;
  font: 700 1.5rem/1 var(--ind);
  letter-spacing: .2em;
  text-transform: uppercase;
  padding: 6px 12px;
  border: 3px solid currentColor;
}
.role-crew { color: var(--green); }
.role-saboteur { color: var(--red); transform: rotate(-2deg); }
#roleDesc { font: 13px var(--mono); color: #9aa096; margin-top: 8px; }

/* Durum satırı: ilerleme + tur + sayaç */
.status { display: grid; grid-template-columns: 1fr auto auto; gap: 12px; align-items: stretch; }
.meter { display: flex; flex-direction: column; justify-content: center; }
.segments { display: grid; grid-template-columns: repeat(20, 1fr); gap: 3px; height: 26px; }
.seg { background: var(--amber-dim); opacity: .45; }
.seg.on { background: var(--amber); opacity: 1; box-shadow: 0 0 6px rgba(255,180,58,.5); }
.meter-read { display: flex; justify-content: space-between; font-size: 13px; margin-top: 8px; }
.counter { text-align: center; min-width: 88px; display: flex; flex-direction: column; justify-content: center; }
.counter small { font: 10px var(--ind); letter-spacing: .2em; color: #8b6a33; text-shadow: none; display: block; margin-bottom: 4px; }
.counter b { font: 700 2rem/1 var(--mono); }
.timer.low b { color: #ff6a4a; text-shadow: 0 0 8px rgba(255,106,74,.6); }

/* Görev */
.task-window { font-size: clamp(1.2rem, 5vw, 1.9rem); text-align: center; padding: 22px 14px; margin-bottom: 18px; }
.task-window small { display: block; font-size: 11px; color: #8b6a33; letter-spacing: .25em; margin-bottom: 8px; text-shadow: none; }
.action-buttons { display: flex; gap: 16px; justify-content: center; align-items: flex-end; flex-wrap: wrap; }
.cluster { display: flex; flex-direction: column; align-items: center; gap: 8px; }
.choice-line { text-align: center; margin-top: 16px; font-size: 14px; min-height: 1.4em; }

/* Kapaklı sabotaj şalteri: önce kapak kalkar, sonra basılır */
.guard {
  position: relative;
  width: 118px;
  height: 74px;
  background: #1a1c1b;
  box-shadow: 0 0 0 3px var(--edge), 0 6px 10px rgba(0,0,0,.45);
  padding: 0;
  perspective: 300px;
  border: 5px solid transparent;
  border-image: repeating-linear-gradient(-45deg, var(--yellow) 0 6px, #111 6px 12px) 5;
}
.guard .btn-core {
  position: absolute;
  inset: 10px 14px;
  border-radius: 4px;
  background: var(--red);
  border-bottom: 5px solid var(--red-dark);
  color: #fff;
  font: 700 .82rem var(--ind);
  letter-spacing: .16em;
  display: flex;
  align-items: center;
  justify-content: center;
}
.guard .cover {
  position: absolute;
  inset: 2px;
  border-radius: 3px;
  background: linear-gradient(180deg, rgba(220,60,50,.55), rgba(140,30,25,.7));
  border: 1px solid rgba(255,255,255,.25);
  transform-origin: top center;
  transition: transform .25s ease;
  display: flex;
  align-items: center;
  justify-content: center;
  font: 700 10px var(--ind);
  letter-spacing: .25em;
  color: rgba(255,255,255,.85);
}
.guard.open .cover { transform: rotateX(-112deg); }
.guard.open .cover { color: transparent; }
.guard.open.latched .btn-core { border-bottom-width: 2px; transform: translateY(3px); }

/* Oylama düğmeleri */
.vote-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 16px 14px; margin-top: 14px; }
.vote-grid .cluster .push { width: 100%; }
.vote-grid .cluster .dymo { max-width: 140px; }

/* Lobi */
#lobbyMessage { font-size: 1.1rem; margin-bottom: 16px; }
.note { font: 12px var(--mono); color: #8d938a; margin-top: 12px; text-transform: uppercase; letter-spacing: .1em; }

/* Personel lambaları */
.players-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 16px 12px; }
.player-card { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; min-width: 0; }
.lamp {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: 3px solid #1d201e;
  background: radial-gradient(circle at 38% 32%, #b8f0b9, var(--green) 45%, #285c2e);
  box-shadow: 0 0 10px rgba(79,174,90,.55), 0 0 0 4px #595f58;
}
.player-card.dead .lamp { background: radial-gradient(circle at 38% 32%, #6d3431, #3b1715 60%); box-shadow: 0 0 0 4px #595f58; }
.player-card.dead .dymo { text-decoration: line-through; opacity: .6; }
.player-card .score { font: 12px var(--mono); color: #8d938a; }
.player-card.me .dymo { background: var(--amber); color: #2a1800; text-shadow: none; }

/* Duyuru: alarm paneli */
.announcement {
  position: fixed;
  top: 50%;
  left: 50%;
  width: min(480px, 90vw);
  transform: translate(-50%, -50%);
  z-index: 1000;
  display: none;
  padding: 14px;
  background: repeating-linear-gradient(-45deg, var(--yellow) 0 14px, #161616 14px 28px);
  box-shadow: 0 0 0 3px var(--edge), 0 30px 60px rgba(0,0,0,.7);
}
.announcement .led { font-size: clamp(1.1rem, 4.6vw, 1.6rem); text-align: center; padding: 26px 16px; white-space: pre-line; line-height: 1.35; }
.announcement.alarm .led { color: #ff6a4a; text-shadow: 0 0 8px rgba(255,106,74,.6); animation: blink .5s steps(2) 3; }
@keyframes blink { 50% { opacity: .35; } }

/* Ortak lobi katmanını panele uydur */
#klan-lobby { background: var(--steel-2); color: var(--label); border: 2px solid var(--edge); border-radius: 2px; font-family: var(--ind);
              box-shadow: 0 4px 0 #161917, 0 8px 16px rgba(0,0,0,.5); }
#klan-lobby small { color: #8d938a; font: 12px var(--mono); }
#klan-lobby select { background: var(--led-bg); color: var(--amber); border: 1px solid var(--edge); border-radius: 0; font: 12px var(--mono); }
#klan-lobby .klan-icon, #klan-toast .klan-icon { display: none; }
#klan-toast { border-radius: 0; background: var(--led-bg); color: var(--amber); font: 700 13px var(--mono); letter-spacing: .08em; text-transform: uppercase;
              box-shadow: 0 0 0 2px var(--edge); }
#klan-toast.klan-ok { color: #8fe39a; background: var(--led-bg); }
#klan-toast.klan-wait { color: #ff6a4a; background: var(--led-bg); }

@media (max-width: 600px) {
  .status { grid-template-columns: 1fr 1fr; }
  .meter { grid-column: 1 / -1; }
  .segments { height: 20px; gap: 2px; }
  .push { padding: 14px 14px; min-width: 92px; font-size: .95rem; }
  .hazard { width: 36px; }
  .plate-title span + span { font-size: 10px; letter-spacing: .14em; }
  .action-buttons { gap: 10px; }
  .guard { width: 100px; }
  .guard .btn-core { inset: 9px 10px; }
  .plate { padding: 16px 14px; }
}
</style>
</head>
<body>
<div class="container">
<div class="plate masthead">
  <div><h1>Trust No One</h1><div class="sub">Tesis kontrol odası &middot; vardiya 3</div></div>
  <div class="hazard"></div>
</div>

<div id="join-screen" class="plate">
  <div class="plate-title"><span>Personel girişi</span><span>Kart okut</span></div>
  <div class="led">Sicil adını gir_</div>
  <input type="text" id="playerName" data-klan-name placeholder="AD" maxlength="24" autocomplete="off">
  <button id="joinBtn" class="push go wide" data-klan-join>Vardiyaya gir</button>
</div>

<div id="game-screen">
  <div id="roleCard" class="plate hidden">
    <div class="id-photo"></div>
    <div><div class="plate-title" style="margin-bottom:8px"><span>Görev kartın</span></div><div id="roleBadge" class="role-badge"></div><p id="roleDesc"></p></div>
  </div>

  <div class="plate">
    <div class="plate-title"><span>Tesis durumu</span><span id="aliveLabel"><span id="aliveCount">0</span> personel aktif</span></div>
    <div class="status">
      <div class="led meter">
        <div class="segments" id="progressBar"></div>
        <div class="meter-read"><span>Sistem onarımı</span><span id="progressText">0%</span></div>
      </div>
      <div class="led counter"><small>TUR</small><b id="roundNumber">0</b></div>
      <div class="led counter timer" id="timerBox"><small>SÜRE</small><b id="timerDisplay">--</b></div>
    </div>
  </div>

  <div id="taskPhase" class="plate hidden">
    <div class="plate-title"><span>Aktif görev</span><span>Gizli seçim</span></div>
    <div class="led task-window"><small>İş emri</small><span id="taskCard">Görev bekleniyor...</span></div>
    <div class="action-buttons">
      <div class="cluster"><button class="push go" id="doBtn">Yap</button><span class="dymo">görevi yap</span></div>
      <div class="cluster"><button class="push gray" id="skipBtn">Pas</button><span class="dymo">bu tur pas</span></div>
      <div class="cluster" id="sabotageCluster" style="display:none;">
        <button class="guard" id="sabotageBtn" aria-label="Sabotaj"><span class="btn-core">SABOTAJ</span><span class="cover">KAPAK</span></button>
        <span class="dymo">kapağı kaldır</span>
      </div>
    </div>
    <p id="yourChoice" class="led choice-line"></p>
  </div>

  <div id="meetingPhase" class="plate hidden">
    <div class="plate-title"><span>Acil toplantı</span><span>Kim sabotajcı?</span></div>
    <div class="led" style="text-align:center">Şüpheliyi seç &middot; çoğunluk elenir</div>
    <div id="voteButtons" class="vote-grid"></div>
    <p id="yourVote" class="led choice-line"></p>
  </div>

  <div id="lobbyPhase" class="plate hidden">
    <div class="plate-title"><span>Vardiya başlangıcı</span><span>En az 3 personel</span></div>
    <div class="led" id="lobbyMessage">Diğer oyuncular bekleniyor...</div>
    <button class="push amber wide" id="startGameBtn" data-host-only disabled>Vardiyayı başlat</button>
    <p class="note" data-guest-only>Vardiyayı ev sahibi başlatacak</p>
  </div>

  <div class="plate">
    <div class="plate-title"><span>Personel</span><span>Yeşil: aktif &middot; söndü: elendi</span></div>
    <div class="players-grid" id="playersList"></div>
  </div>

  <div class="plate" data-host-only style="text-align:right">
    <button class="push gray" id="resetBtn">Sıfırla</button>
  </div>
</div>
</div>
<div class="announcement" id="announcement"><div class="led" id="announcementText"></div></div>
<script>
var ws = null; var myPid = null; var myRole = null; var gameState = {};
var myChoice = null; var myVote = null; var annTimer = null;
var ACTION_TR = { DO: 'YAP', SKIP: 'PAS', SABOTAGE: 'SABOTAJ' };

function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

function joinGame() {
  var name = document.getElementById('playerName').value.trim() || 'Misafir';
  var protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(protocol + '//' + window.location.host + '/ws');
  ws.onopen = function () { ws.send(JSON.stringify({ type: 'join', name: name })); };
  ws.onmessage = function (event) { handleMessage(JSON.parse(event.data)); };
}

function handleMessage(data) {
  if (data.type === 'joined') {
    myPid = data.pid;
    document.getElementById('join-screen').style.display = 'none';
    document.getElementById('game-screen').style.display = 'block';
    if (!gameState.started) document.getElementById('lobbyPhase').classList.remove('hidden');
    if (gameState.players) { updateUI(); updateLobbyButton(); }
  } else if (data.type === 'state') {
    gameState = data; updateUI(); updateLobbyButton();
  } else if (data.type === 'your_role') {
    myRole = data.role; showRole(data.is_saboteur);
  } else if (data.type === 'game_started') {
    document.getElementById('lobbyPhase').classList.add('hidden');
  } else if (data.type === 'task_started') {
    document.getElementById('taskCard').textContent = data.task;
    setChoice(null);
  } else if (data.type === 'task_result') {
    showAnnouncement(data.sabotaged ? 'SABOTAJ!\nGörev başarısız' : 'Görev tamamlandı\nSistem %' + data.progress, 2000, data.sabotaged);
  } else if (data.type === 'meeting_started') {
    myVote = null; updateVoteButtons(); document.getElementById('yourVote').textContent = 'Oy bekleniyor';
  } else if (data.type === 'player_eliminated') {
    showAnnouncement(data.name + ' elendi\n' + (data.was_saboteur ? 'Sabotajcı yakalandı!' : 'Masum biriydi...'), 3000, !data.was_saboteur);
  } else if (data.type === 'vote_tie') {
    showAnnouncement('Oylar eşit\nKimse elenmedi', 2000);
  } else if (data.type === 'no_elimination') {
    showAnnouncement('Pas kazandı\nKimse elenmedi', 2000);
  } else if (data.type === 'game_ended') {
    var crew = data.winner === 'crew';
    showAnnouncement((crew ? 'Personel kazandı' : 'Sabotajcı kazandı') + '\n\nSabotajcı: ' + data.saboteur_name, 5000, !crew);
  } else if (data.type === 'error') {
    showAnnouncement(data.message || 'Hata', 2500, true);
  } else if (data.type === 'game_reset') {
    location.reload();
  }
}

function buildSegments() {
  var box = document.getElementById('progressBar');
  if (box.children.length) return;
  for (var i = 0; i < 20; i++) box.appendChild(el('div', 'seg'));
}

function updateUI() {
  buildSegments();
  var progress = Math.max(0, Math.min(100, gameState.progress || 0));
  var lit = Math.round(progress / 5);
  var segs = document.getElementById('progressBar').children;
  for (var i = 0; i < segs.length; i++) segs[i].classList.toggle('on', i < lit);
  document.getElementById('progressText').textContent = progress + '%';
  document.getElementById('roundNumber').textContent = String(gameState.round || 0).padStart(2, '0');
  var t = gameState.timer || 0;
  document.getElementById('timerDisplay').textContent = t > 0 ? String(t).padStart(2, '0') : '--';
  document.getElementById('timerBox').classList.toggle('low', t > 0 && t <= 5);
  document.getElementById('taskPhase').classList.toggle('hidden', gameState.phase !== 'task');
  document.getElementById('meetingPhase').classList.toggle('hidden', gameState.phase !== 'meeting');
  updatePlayersList();
  document.getElementById('aliveCount').textContent = gameState.alive_count || 0;
}

function showRole(isSaboteur) {
  var badge = document.getElementById('roleBadge');
  var desc = document.getElementById('roleDesc');
  document.getElementById('roleCard').classList.remove('hidden');
  if (isSaboteur) {
    badge.className = 'role-badge role-saboteur'; badge.textContent = 'Sabotajcı';
    desc.textContent = 'Görevleri baltala, yakalanma. Kapağı kaldırıp kırmızıya bas.';
    document.getElementById('sabotageCluster').style.display = '';
  } else {
    badge.className = 'role-badge role-crew'; badge.textContent = 'Teknisyen';
    desc.textContent = 'Görevleri tamamla, aradaki sabotajcıyı bul.';
    document.getElementById('sabotageCluster').style.display = 'none';
  }
}

function amAlive() {
  if (!gameState.players) return true;
  for (var i = 0; i < gameState.players.length; i++) if (gameState.players[i].id === myPid) return gameState.players[i].alive;
  return true;
}

function updatePlayersList() {
  var list = document.getElementById('playersList');
  if (!gameState.players) return;
  list.textContent = '';
  gameState.players.forEach(function (p) {
    var card = el('div', 'player-card ' + (p.alive ? 'alive' : 'dead') + (p.id === myPid ? ' me' : ''));
    card.appendChild(el('div', 'lamp'));
    card.appendChild(el('span', 'dymo', p.name));
    card.appendChild(el('span', 'score', (p.alive ? '' : 'ELENDİ · ') + p.score + ' puan'));
    list.appendChild(card);
  });
}

function updateVoteButtons() {
  var container = document.getElementById('voteButtons');
  container.textContent = '';
  if (!gameState.players) return;
  var targets = gameState.players.filter(function (p) { return p.alive && p.id !== myPid; });
  targets.forEach(function (p, i) {
    var c = el('div', 'cluster');
    var b = el('button', 'push amber', 'Ş-' + (i + 1));
    b.setAttribute('data-id', p.id);
    b.onclick = function () { vote(p.id, p.name); };
    c.appendChild(b); c.appendChild(el('span', 'dymo', p.name));
    container.appendChild(c);
  });
  var c = el('div', 'cluster');
  var s = el('button', 'push gray', 'Pas');
  s.setAttribute('data-id', 'skip');
  s.onclick = function () { vote('skip', 'PAS'); };
  c.appendChild(s); c.appendChild(el('span', 'dymo', 'kimseyi atma'));
  container.appendChild(c);
  if (!amAlive()) container.querySelectorAll('button').forEach(function (b) { b.disabled = true; });
}

function setChoice(action) {
  myChoice = action;
  document.getElementById('doBtn').classList.toggle('latched', action === 'DO');
  document.getElementById('skipBtn').classList.toggle('latched', action === 'SKIP');
  var g = document.getElementById('sabotageBtn');
  g.classList.toggle('latched', action === 'SABOTAGE');
  if (!action) g.classList.remove('open');
  var line = document.getElementById('yourChoice');
  if (!amAlive()) line.textContent = 'Elendin · izleyicisin';
  else line.textContent = action ? 'Seçimin: ' + ACTION_TR[action] : 'Seçim bekleniyor';
  ['doBtn', 'skipBtn', 'sabotageBtn'].forEach(function (id) { document.getElementById(id).disabled = !amAlive(); });
}

function startGame() { ws.send(JSON.stringify({ type: 'start_game' })); }
function submitAction(action) { ws.send(JSON.stringify({ type: 'submit_action', action: action })); setChoice(action); }

function vote(target, name) {
  ws.send(JSON.stringify({ type: 'vote', target: target }));
  myVote = target;
  document.getElementById('voteButtons').querySelectorAll('button').forEach(function (b) { b.classList.toggle('latched', b.getAttribute('data-id') === target); });
  document.getElementById('yourVote').textContent = 'Oyun: ' + name;
}

function resetGame() { ws.send(JSON.stringify({ type: 'reset_game' })); }

function showAnnouncement(msg, duration, alarm) {
  var ann = document.getElementById('announcement');
  document.getElementById('announcementText').textContent = msg;
  ann.classList.toggle('alarm', !!alarm);
  ann.style.display = 'block';
  clearTimeout(annTimer);
  annTimer = setTimeout(function () { ann.style.display = 'none'; }, duration);
}

function updateLobbyButton() {
  if (gameState.started || !gameState.players) return;
  var n = gameState.players.length;
  var msg = document.getElementById('lobbyMessage');
  var btn = document.getElementById('startGameBtn');
  if (n < 3) { msg.textContent = 'Personel bekleniyor ' + n + '/3'; btn.disabled = true; }
  else { msg.textContent = 'Hazır · ' + n + ' personel bağlı'; btn.disabled = false; }
}

document.getElementById('joinBtn').onclick = joinGame;
document.getElementById('startGameBtn').onclick = startGame;
document.getElementById('doBtn').onclick = function () { submitAction('DO'); };
document.getElementById('skipBtn').onclick = function () { submitAction('SKIP'); };
document.getElementById('sabotageBtn').onclick = function () {
  var g = this;
  if (!g.classList.contains('open')) { g.classList.add('open'); return; }
  submitAction('SABOTAGE');
};
document.getElementById('resetBtn').onclick = resetGame;
buildSegments();
</script>
</body>
</html>
"""

# Sunucu mesaj yöneticisini override et
import lan.lan_server as server
server.handle_game_message = handle_game_message
server.send_state = send_state
server.on_player_joined = on_player_joined
server.HOST_ONLY_MESSAGES = {"start_game", "reset_game"}

def main():
    print("Trust No One - LAN Edition")
    print("=" * 50)
    app = create_app(INDEX_HTML)
    run_server(app)

if __name__ == "__main__":
    main()
