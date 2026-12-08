# tombala_game.py
# Tombala (Bingo) Oyunu - LAN Edition

import asyncio
import os
import random
import sys

# LAN server modülünü ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import (
    create_app, run_server, broadcast, build_payload,
    players, player_by_ws, clients, host_id
)

# --- Oyun Ayarları ---
NUMBERS_RANGE = (1, 90)  # Tombala 1-90 arası sayılar
AUTO_DRAW_INTERVAL = 3   # Otomatik çekim (saniye, None ise manuel)

# --- Oyun Durumu ---
game_state = {
    "started": False,
    "drawn_numbers": [],      # Çekilen sayılar
    "player_cards": {},       # pid -> kartlar
    "cinko1_winner": None,    # İlk çinko kazananı
    "cinko2_winner": None,    # İkinci çinko kazananı
    "tombala_winner": None,   # Tombala kazananı
    "game_id": 0,             # Her başlat/sıfırla'da artar; eski çekiliş döngülerini durdurur
}

def generate_tombala_card():
    """Klasik Türk tombala kartı oluştur (3 satır, 9 sütun, satır başına 5 sayı)"""
    card = [[None for _ in range(9)] for _ in range(3)]
    
    # Her sütun için sayı aralıkları
    # Sütun 0: 1-9, Sütun 1: 10-19, ..., Sütun 8: 80-90
    for col in range(9):
        if col == 0:
            pool = list(range(1, 10))
        elif col == 8:
            pool = list(range(80, 91))
        else:
            pool = list(range(col * 10, (col + 1) * 10))
        
        random.shuffle(pool)
        nums = pool[:3]  # Her sütundan 3 sayı seç
        
        # 3 satıra yerleştir
        for row in range(3):
            card[row][col] = nums[row]
    
    # Her satırda sadece 5 sayı olmalı, 4 boş olmalı
    for row in range(3):
        # 9 sütundan 4 tanesini boşalt
        cols_to_clear = random.sample(range(9), 4)
        for col in cols_to_clear:
            card[row][col] = None
    
    # Satırlardaki sayıları sırala (None'lar aynı yerde kalır)
    for row in range(3):
        row_nums = [(card[row][col], col) for col in range(9) if card[row][col] is not None]
        row_nums.sort(key=lambda x: x[0])
        
        # Temizle ve sıralı yerleştir
        non_none_cols = [col for col in range(9) if card[row][col] is not None]
        for i, col in enumerate(non_none_cols):
            card[row][col] = row_nums[i][0]
    
    return card

def check_line(card, drawn_numbers, line_idx):
    """Bir satırın tamamlanıp tamamlanmadığını kontrol et"""
    line = card[line_idx]
    for num in line:
        if num is not None and num not in drawn_numbers:
            return False
    return True

def check_card_lines(card, drawn_numbers):
    """Kaçtane satır tamamlandı?"""
    completed = 0
    for i in range(3):
        if check_line(card, drawn_numbers, i):
            completed += 1
    return completed

def check_tombala(card, drawn_numbers):
    """Tüm kart tamamlandı mı?"""
    for row in card:
        for num in row:
            if num is not None and num not in drawn_numbers:
                return False
    return True

async def send_state():
    """Oyun durumunu tüm oyunculara gönder"""
    state = {
        "players": [{"id": pid, "name": p["name"], "score": p["score"]} for pid, p in players.items()],
        "host_id": host_id(),
        "started": game_state["started"],
        "drawn_numbers": game_state["drawn_numbers"],
        "last_number": game_state["drawn_numbers"][-1] if game_state["drawn_numbers"] else None,
        "total_drawn": len(game_state["drawn_numbers"]),
        "cinko1_winner": game_state["cinko1_winner"],
        "cinko2_winner": game_state["cinko2_winner"],
        "tombala_winner": game_state["tombala_winner"],
    }
    await broadcast(build_payload("state", **state))

async def handle_game_message(ws, data):
    """Oyundan gelen mesajları işle"""
    pid = player_by_ws.get(ws)
    if not pid:
        return
    
    typ = data.get("type")
    # start_game / draw_number / reset_game yalnızca host'tan gelir (HOST_ONLY_MESSAGES)

    if typ == "start_game":
        if not game_state["started"]:
            await start_game()

    elif typ == "draw_number":
        if game_state["started"] and not game_state["tombala_winner"]:
            await draw_number()
    
    elif typ == "claim_cinko1":
        if game_state["started"] and not game_state["cinko1_winner"]:
            await check_cinko_claim(pid, 1)
    
    elif typ == "claim_cinko2":
        if game_state["started"] and not game_state["cinko2_winner"]:
            await check_cinko_claim(pid, 2)
    
    elif typ == "claim_tombala":
        if game_state["started"] and not game_state["tombala_winner"]:
            await check_tombala_claim(pid)
    
    elif typ == "reset_game":
        await reset_game()

async def start_game():
    """Oyunu başlat ve her oyuncuya kart ver"""
    game_state["game_id"] += 1
    game_state["started"] = True
    game_state["drawn_numbers"] = []
    game_state["player_cards"] = {}
    game_state["cinko1_winner"] = None
    game_state["cinko2_winner"] = None
    game_state["tombala_winner"] = None
    
    # Her oyuncuya kart oluştur
    for pid in players:
        card = generate_tombala_card()
        game_state["player_cards"][pid] = card
        
        # Oyuncuya kartını gönder
        ws = [w for w, p in player_by_ws.items() if p == pid][0] if pid in player_by_ws.values() else None
        if ws:
            try:
                await ws.send_str(build_payload("your_card", card=card))
            except:
                pass
    
    await send_state()
    await broadcast(build_payload("game_started"))
    
    # Otomatik çekim başlat
    if AUTO_DRAW_INTERVAL:
        asyncio.create_task(auto_draw_loop(game_state["game_id"]))

async def auto_draw_loop(game_id):
    """Otomatik sayı çekme döngüsü (yalnızca başlatıldığı oyun için çalışır)"""
    while game_state["started"] and not game_state["tombala_winner"]:
        await asyncio.sleep(AUTO_DRAW_INTERVAL)
        if game_state["game_id"] != game_id or not game_state["started"] or game_state["tombala_winner"]:
            break
        if len(game_state["drawn_numbers"]) < 90:
            await draw_number()
        else:
            break

async def draw_number():
    """Yeni bir sayı çek"""
    available = [n for n in range(NUMBERS_RANGE[0], NUMBERS_RANGE[1] + 1) 
                 if n not in game_state["drawn_numbers"]]
    
    if not available:
        await broadcast(build_payload("no_more_numbers"))
        return
    
    number = random.choice(available)
    game_state["drawn_numbers"].append(number)
    
    await broadcast(build_payload("number_drawn", number=number, total=len(game_state["drawn_numbers"])))
    await send_state()

async def check_cinko_claim(pid, cinko_level):
    """Çinko iddiasını kontrol et"""
    card = game_state["player_cards"].get(pid)
    if not card:
        return
    
    completed_lines = check_card_lines(card, game_state["drawn_numbers"])
    
    if cinko_level == 1 and completed_lines >= 1:
        game_state["cinko1_winner"] = pid
        players[pid]["score"] += 10
        winner_name = players[pid]["name"]
        await broadcast(build_payload("cinko1_won", winner=winner_name, pid=pid))
        await send_state()
    
    elif cinko_level == 2 and completed_lines >= 2:
        game_state["cinko2_winner"] = pid
        players[pid]["score"] += 20
        winner_name = players[pid]["name"]
        await broadcast(build_payload("cinko2_won", winner=winner_name, pid=pid))
        await send_state()
    
    else:
        # Yanlış iddia
        await broadcast(build_payload("wrong_claim", pid=pid, claim_type=f"cinko{cinko_level}"))

async def check_tombala_claim(pid):
    """Tombala iddiasını kontrol et"""
    card = game_state["player_cards"].get(pid)
    if not card:
        return
    
    if check_tombala(card, game_state["drawn_numbers"]):
        game_state["tombala_winner"] = pid
        players[pid]["score"] += 50
        winner_name = players[pid]["name"]
        await broadcast(build_payload("tombala_won", winner=winner_name, pid=pid))
        await send_state()
    else:
        # Yanlış iddia
        await broadcast(build_payload("wrong_claim", pid=pid, claim_type="tombala"))

async def on_player_joined(ws, pid):
    """Oyun sürerken katılana kart ver; bağlantısı kopup dönene kendi kartını yeniden gönder"""
    if not game_state["started"]:
        return
    finished = bool(game_state["tombala_winner"])
    if pid not in game_state["player_cards"]:
        if finished:
            return  # oyun bitti: yeni gelen bir sonraki oyunu bekler
        game_state["player_cards"][pid] = generate_tombala_card()
    await ws.send_str(build_payload("your_card", card=game_state["player_cards"][pid]))
    if not finished:
        await ws.send_str(build_payload("game_started"))

async def reset_game():
    """Oyunu sıfırla"""
    game_state["game_id"] += 1
    game_state["started"] = False
    game_state["drawn_numbers"] = []
    game_state["player_cards"] = {}
    game_state["cinko1_winner"] = None
    game_state["cinko2_winner"] = None
    game_state["tombala_winner"] = None
    await send_state()
    await broadcast(build_payload("game_reset"))

# --- HTML Arayüzü ---
INDEX_HTML = """
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Tombala</title>
    <style>
        /* Yılbaşı sofrası: ceviz masa, krem bilet, tahta pullar, kuru fasulye */
        :root {
            --table: #3a2416;
            --table-2: #33200f;
            --cream: #f5eddb;
            --cream-2: #ebdfc4;
            --kraft: #d6bf98;
            --kraft-dark: #b89c6e;
            --ink: #2b1d13;
            --ink-soft: #6b5340;
            --red: #9e2a2b;
            --red-dark: #761d1f;
            --wood: #c8955a;
            --wood-dark: #8d6034;
            --gold: #d8b25c;
            --serif: Georgia, "Times New Roman", serif;
            --mono: Consolas, "Courier New", monospace;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: var(--serif);
            font-variant-numeric: lining-nums;
            color: var(--cream);
            min-height: 100vh;
            padding: 18px 14px 90px;
            overflow-x: hidden;
            background-color: var(--table);
            background-image:
                repeating-linear-gradient(92deg, rgba(0,0,0,.10) 0 2px, transparent 2px 9px, rgba(255,255,255,.025) 9px 10px, transparent 10px 23px),
                repeating-linear-gradient(88deg, transparent 0 60px, rgba(0,0,0,.12) 60px 62px, transparent 62px 140px);
        }
        .container { max-width: 1180px; margin: 0 auto; }

        .masthead { text-align: center; margin: 4px 0 22px; }
        .masthead h1 {
            font: 700 clamp(2.2rem, 7vw, 3.6rem)/1 var(--serif);
            letter-spacing: .14em;
            color: var(--gold);
            text-shadow: 0 2px 0 rgba(0,0,0,.45);
        }
        .masthead p {
            font: 12px/1.4 var(--mono);
            letter-spacing: .3em;
            text-transform: uppercase;
            color: var(--kraft);
            opacity: .8;
            margin-top: 8px;
        }

        /* ---- Katılma: masaya konmuş bir bilet ---- */
        #join-screen {
            max-width: 400px;
            margin: 40px auto;
            background: var(--cream);
            color: var(--ink);
            padding: 30px 28px 26px;
            transform: rotate(-1.2deg);
            box-shadow: 0 14px 28px rgba(0,0,0,.45), 0 2px 0 var(--cream-2);
            border-top: 6px solid var(--red);
        }
        #join-screen h2 { font: 700 1.6rem var(--serif); margin-bottom: 4px; }
        #join-screen .hint { font: 13px/1.4 var(--mono); color: var(--ink-soft); margin-bottom: 20px; }
        #join-screen label { display: block; font: 11px var(--mono); letter-spacing: .2em; text-transform: uppercase; color: var(--ink-soft); }
        #join-screen input {
            width: 100%;
            font: 1.4rem var(--serif);
            color: var(--ink);
            background: transparent;
            border: 0;
            border-bottom: 2px solid var(--ink);
            padding: 6px 2px;
            margin: 4px 0 22px;
            outline: none;
        }
        #join-screen input:focus { border-bottom-color: var(--red); }
        #join-screen button { width: 100%; }

        #game-screen { display: none; }

        /* ---- Düğmeler: tahta blok ve kırmızı mühür ---- */
        button {
            font: 700 1rem var(--serif);
            letter-spacing: .04em;
            cursor: pointer;
            border: 0;
            border-radius: 3px;
            padding: 12px 22px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            transition: transform .08s;
        }
        button:active { transform: translateY(2px); }
        .btn-start, .btn-draw, .btn-reset, #join-screen button {
            background: var(--wood);
            color: var(--ink);
            border-bottom: 4px solid var(--wood-dark);
            box-shadow: 0 3px 6px rgba(0,0,0,.35);
        }
        .btn-start:active, .btn-draw:active, .btn-reset:active, #join-screen button:active { border-bottom-width: 2px; }
        .btn-draw { font-size: 1.15rem; padding: 14px 30px; }
        .btn-reset { background: var(--kraft); border-bottom-color: var(--kraft-dark); }
        .btn-claim {
            background: var(--cream);
            color: var(--red);
            border: 2px solid var(--red);
            outline: 1px solid var(--red);
            outline-offset: -6px;
            text-transform: uppercase;
            letter-spacing: .12em;
            padding: 13px 22px;
            box-shadow: 0 3px 6px rgba(0,0,0,.35);
        }
        #btnTombala { background: var(--red); color: var(--cream); outline-color: var(--cream); }

        .controls {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            justify-content: center;
            margin: 6px 0 22px;
        }

        /* ---- Skor şeridi: kraft kâğıt ---- */
        .info-bar {
            display: grid;
            grid-template-columns: 1.6fr 1fr 1fr 1fr;
            background: var(--kraft);
            color: var(--ink);
            margin-bottom: 18px;
            box-shadow: 0 6px 14px rgba(0,0,0,.4);
        }
        .info-card { padding: 12px 16px; border-left: 1px dashed var(--kraft-dark); min-width: 0; }
        .info-card:first-child { border-left: 0; }
        .info-card strong {
            display: block;
            font: 11px var(--mono);
            letter-spacing: .18em;
            text-transform: uppercase;
            color: var(--ink-soft);
            margin-bottom: 4px;
        }
        .info-card > span { font: 700 1.4rem var(--serif); display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .info-card .of { font-weight: 400; color: var(--ink-soft); font-size: 1rem; }
        .winner-badge.won { color: var(--red); }
        .progress-bar {
            height: 6px;
            margin-top: 8px;
            background: var(--kraft-dark);
            box-shadow: inset 0 1px 2px rgba(0,0,0,.35);
        }
        .progress-fill { height: 100%; background: var(--red); transition: width .5s; }

        /* ---- Lobi: masaya bırakılmış not ---- */
        .lobby-container {
            background: var(--cream);
            color: var(--ink);
            padding: 16px 20px;
            margin: 0 auto 18px;
            max-width: 560px;
            transform: rotate(.6deg);
            box-shadow: 0 8px 18px rgba(0,0,0,.4);
        }
        .lobby-title { font: 12px var(--mono); letter-spacing: .2em; text-transform: uppercase; color: var(--ink-soft); margin-bottom: 8px; }

        .countdown-timer {
            text-align: center;
            font: 13px var(--mono);
            letter-spacing: .2em;
            text-transform: uppercase;
            color: var(--kraft);
            margin-top: 14px;
            min-height: 1.2em;
        }

        /* ---- Yerleşim ---- */
        .game-layout {
            display: grid;
            grid-template-columns: 1.15fr 1fr;
            grid-template-areas: "card bag" "card board" "players board";
            gap: 22px;
            align-items: start;
        }
        .layout-left { grid-area: card; }
        .layout-right-top { grid-area: bag; }
        .layout-right-bottom { grid-area: board; }
        .layout-bottom { grid-area: players; }

        /* ---- Tombala kartı: krem bilet, kırmızı çizgiler ---- */
        .card-container {
            background: var(--cream);
            color: var(--ink);
            padding: 16px 16px 18px;
            box-shadow: 0 14px 26px rgba(0,0,0,.5);
            transform: rotate(-.5deg);
            position: relative;
        }
        .card-title {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            font: 11px var(--mono);
            letter-spacing: .2em;
            text-transform: uppercase;
            color: var(--red);
            border-bottom: 2px solid var(--red);
            padding-bottom: 6px;
            margin-bottom: 10px;
        }
        .card-title b { font: 700 1.05rem var(--serif); letter-spacing: .06em; color: var(--ink); text-transform: none; }
        .tombala-card {
            display: grid;
            grid-template-columns: repeat(9, 1fr);
            border-top: 1px solid var(--red);
            border-left: 1px solid var(--red);
        }
        .card-cell {
            aspect-ratio: 1 / 1.08;
            display: flex;
            align-items: center;
            justify-content: center;
            font: 700 clamp(1rem, 3.6vw, 1.7rem) var(--serif);
            border-right: 1px solid var(--red);
            border-bottom: 1px solid var(--red);
            position: relative;
        }
        .card-cell.empty {
            background: repeating-linear-gradient(135deg, transparent 0 5px, rgba(158,42,43,.16) 5px 6px);
        }
        /* çekilen sayının üstüne kuru fasulye */
        .card-cell.drawn { color: var(--ink-soft); }
        .card-cell.drawn::after {
            content: '';
            position: absolute;
            width: 62%;
            height: 38%;
            left: 19%;
            top: 31%;
            border-radius: 50% 46% 52% 44% / 60% 56% 48% 44%;
            background: radial-gradient(ellipse at 34% 30%, #d0605a 0 12%, var(--red) 34%, var(--red-dark) 100%);
            box-shadow: 1px 2px 2px rgba(0,0,0,.35);
            transform: rotate(var(--r, -18deg));
            animation: bean-drop .25s ease-out;
        }
        .card-cell.drawn::before {
            content: '';
            position: absolute;
            width: 10%;
            height: 6%;
            left: 45%;
            top: 47%;
            border-radius: 50%;
            background: #f3d9c9;
            z-index: 1;
            transform: rotate(var(--r, -18deg));
            opacity: .9;
        }
        @keyframes bean-drop {
            from { transform: rotate(var(--r, -18deg)) translateY(-12px) scale(1.25); opacity: 0; }
            to { transform: rotate(var(--r, -18deg)); opacity: 1; }
        }

        /* ---- Son çekilen: torbadan çıkan büyük tahta pul ---- */
        .last-number-container { text-align: center; padding: 6px 0 0; }
        .drawn-title { font: 11px var(--mono); letter-spacing: .3em; text-transform: uppercase; color: var(--kraft); margin-bottom: 12px; }
        .pul {
            border-radius: 50%;
            background: radial-gradient(circle at 36% 30%, #e6bd85 0, var(--wood) 48%, #a8733f 100%);
            color: var(--ink);
            box-shadow: inset 0 -3px 0 rgba(0,0,0,.18), inset 0 2px 0 rgba(255,255,255,.25), 0 3px 4px rgba(0,0,0,.4);
            position: relative;
        }
        .last-number {
            width: 150px;
            height: 150px;
            margin: 0 auto;
            display: flex;
            align-items: center;
            justify-content: center;
            font: 700 4.2rem/1 var(--serif);
            box-shadow: inset 0 -5px 0 rgba(0,0,0,.18), inset 0 3px 0 rgba(255,255,255,.25), 0 10px 18px rgba(0,0,0,.5);
        }
        .last-number::before {
            content: '';
            position: absolute;
            inset: 10px;
            border-radius: 50%;
            border: 2px solid rgba(90,55,25,.35);
        }
        .last-number.fresh { animation: pull .45s cubic-bezier(.2,.9,.3,1.2); }
        @keyframes pull {
            from { transform: translateY(-30px) rotate(-25deg) scale(.85); opacity: 0; }
            to { transform: none; opacity: 1; }
        }

        /* ---- Pul tahtası: 90 oyuk ---- */
        .drawn-numbers {
            background: var(--kraft);
            padding: 14px;
            box-shadow: 0 10px 20px rgba(0,0,0,.45);
        }
        .board-title { font: 11px var(--mono); letter-spacing: .2em; text-transform: uppercase; color: var(--ink-soft); margin-bottom: 10px; }
        .numbers-grid { display: grid; grid-template-columns: repeat(10, 1fr); gap: 5px; }
        .number-ball {
            aspect-ratio: 1;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font: 700 clamp(.7rem, 2.4vw, .95rem) var(--serif);
            color: rgba(43,29,19,.35);
            background: var(--kraft-dark);
            box-shadow: inset 0 2px 3px rgba(0,0,0,.35);
        }
        .number-ball.drawn {
            color: var(--ink);
            background: radial-gradient(circle at 36% 30%, #e6bd85 0, var(--wood) 50%, #a8733f 100%);
            box-shadow: inset 0 -2px 0 rgba(0,0,0,.18), 0 2px 3px rgba(0,0,0,.35);
        }
        .number-ball.latest { outline: 2px solid var(--red); outline-offset: 1px; }

        /* ---- Oyuncular: hesap pusulası ---- */
        .players-list {
            background: var(--cream);
            color: var(--ink);
            padding: 14px 18px;
            box-shadow: 0 10px 20px rgba(0,0,0,.45);
            transform: rotate(.4deg);
        }
        .players-list h3 { font: 11px var(--mono); letter-spacing: .2em; text-transform: uppercase; color: var(--ink-soft); font-weight: 400; margin-bottom: 6px; }
        .player-item {
            display: flex;
            align-items: baseline;
            gap: 8px;
            padding: 7px 0;
            border-bottom: 1px solid var(--cream-2);
        }
        .player-item:last-child { border-bottom: 0; }
        .player-item .rank { font: 12px var(--mono); color: var(--ink-soft); width: 1.6em; }
        .player-name { font-weight: 700; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .player-item.me .player-name { text-decoration: underline wavy var(--red); text-underline-offset: 4px; }
        .player-item .pts { font: 700 1rem var(--mono); }
        .player-item .pts small { font-weight: 400; color: var(--ink-soft); }
        .host-badge {
            font: 10px var(--mono);
            letter-spacing: .12em;
            color: var(--red);
            border: 1px solid var(--red);
            padding: 1px 5px;
            text-transform: uppercase;
        }
        .tag { font: 12px var(--mono); color: var(--ink-soft); }

        /* ---- Kazanan: masaya vurulan mühürlü bilet ---- */
        .winner-announcement {
            position: fixed;
            top: 50%;
            left: 50%;
            width: min(440px, 88vw);
            transform: translate(-50%, -50%) rotate(-2deg);
            background: var(--cream);
            color: var(--ink);
            padding: 30px 26px;
            text-align: center;
            z-index: 1000;
            display: none;
            box-shadow: 0 24px 50px rgba(0,0,0,.6);
            border-top: 8px solid var(--red);
            animation: slam .35s cubic-bezier(.2,.9,.3,1.3);
        }
        .winner-announcement .kind {
            display: inline-block;
            font: 700 1rem var(--mono);
            letter-spacing: .3em;
            text-transform: uppercase;
            color: var(--red);
            border: 3px double var(--red);
            padding: 6px 14px;
            transform: rotate(-4deg);
            margin-bottom: 14px;
        }
        .winner-announcement .who { font: 700 2rem/1.2 var(--serif); word-break: break-word; }
        @keyframes slam {
            from { transform: translate(-50%, -50%) rotate(-8deg) scale(1.4); opacity: 0; }
            to { transform: translate(-50%, -50%) rotate(-2deg) scale(1); opacity: 1; }
        }

        /* Tombala olunca masaya fasulye ve pul yağar */
        .confetti {
            position: fixed;
            top: -20px;
            width: 14px;
            height: 9px;
            border-radius: 50%;
            z-index: 999;
            animation: confetti-fall 3s linear forwards;
            pointer-events: none;
        }
        .confetti.round { width: 14px; height: 14px; }
        @keyframes confetti-fall { to { transform: translateY(105vh) rotate(540deg); } }

        /* Ortak lobi katmanını sofraya uydur */
        #klan-lobby { background: var(--cream); color: var(--ink); border-radius: 2px; border: 0; border-left: 5px solid var(--red);
                      box-shadow: 0 6px 14px rgba(0,0,0,.5); font-family: var(--serif); }
        #klan-lobby small { color: var(--ink-soft); font: 12px var(--mono); }
        #klan-lobby select { background: #fff; color: var(--ink); border: 1px solid var(--ink-soft); border-radius: 2px; font: 12px var(--mono); }
        #klan-lobby .klan-icon, #klan-toast .klan-icon { display: none; }
        #klan-toast { border-radius: 2px; font: 700 13px/1.3 var(--mono); letter-spacing: .04em; background: var(--ink); color: var(--cream); }
        #klan-toast.klan-ok { background: #2f5d46; }
        #klan-toast.klan-wait { background: var(--red-dark); }

        @media (max-width: 860px) {
            .game-layout { grid-template-columns: 1fr; grid-template-areas: "bag" "card" "board" "players"; }
            .info-bar { grid-template-columns: 1fr 1fr; }
            .info-card:nth-child(3) { border-left: 0; }
            .info-card:nth-child(n+3) { border-top: 1px dashed var(--kraft-dark); }
            .last-number-container { display: grid; grid-template-columns: auto 1fr; grid-template-areas: "disc title" "disc count"; align-items: center; column-gap: 16px; text-align: left; padding: 0; }
            .last-number-container .drawn-title { grid-area: title; margin: 0; align-self: end; }
            .last-number-container .countdown-timer { grid-area: count; margin: 4px 0 0; align-self: start; text-align: left; }
            .last-number { grid-area: disc; width: 86px; height: 86px; font-size: 2.5rem; margin: 0; }
            .last-number::before { inset: 6px; }
            .game-layout { gap: 16px; }
            .controls { margin-bottom: 16px; }
            .controls button { padding: 11px 12px; }
            .controls button { flex: 1 1 40%; }
        }
    </style>
</head>
<body>
    <div class="container">
        <header class="masthead">
            <h1>TOMBALA</h1>
            <p>Yılbaşı sofrası &middot; yerel ağ</p>
        </header>

        <div id="join-screen">
            <h2>Masaya otur</h2>
            <p class="hint">Kartın, fasulyen hazır. Bir isim yeter.</p>
            <label for="playerName">Adın</label>
            <input type="text" id="playerName" data-klan-name placeholder="..." maxlength="24" autocomplete="off">
            <button onclick="joinGame()" data-klan-join>Katıl</button>
        </div>

        <div id="game-screen">
            <div class="info-bar">
                <div class="info-card main-stat">
                    <strong>Çekilen pul</strong>
                    <span><span id="totalDrawn">0</span> <span class="of">/ 90</span></span>
                    <div class="progress-bar"><div class="progress-fill" id="progressBar" style="width: 0%"></div></div>
                </div>
                <div class="info-card">
                    <strong>1. Çinko</strong>
                    <span id="cinko1" class="winner-badge">&mdash;</span>
                </div>
                <div class="info-card">
                    <strong>2. Çinko</strong>
                    <span id="cinko2" class="winner-badge">&mdash;</span>
                </div>
                <div class="info-card">
                    <strong>Tombala</strong>
                    <span id="tombala" class="winner-badge">&mdash;</span>
                </div>
            </div>

            <div class="lobby-container" id="lobbyInfo" style="display:none;">
                <div class="lobby-title">Masadakiler &middot; ev sahibi başlatınca kartlar dağıtılır</div>
                <div id="lobbyPlayers"></div>
            </div>

            <div class="controls">
                <button class="btn-start" onclick="startGame()" id="btnStart" data-host-only>Kartları dağıt</button>
                <button class="btn-draw" onclick="drawNumber()" id="btnDraw" data-host-only style="display:none;">Torbadan çek</button>
                <button class="btn-claim" onclick="claimCinko1()" id="btnCinko1" style="display:none;">1. Çinko</button>
                <button class="btn-claim" onclick="claimCinko2()" id="btnCinko2" style="display:none;">2. Çinko</button>
                <button class="btn-claim" onclick="claimTombala()" id="btnTombala" style="display:none;">Tombala</button>
                <button class="btn-reset" onclick="resetGame()" id="btnReset" data-host-only style="display:none;">Yeni oyun</button>
            </div>

            <div class="game-layout">
                <div class="layout-left">
                    <div class="card-container" id="cardContainer" style="display:none;">
                        <div class="card-title"><b id="cardOwner">Kartın</b><span>Tombala bileti</span></div>
                        <div class="tombala-card" id="myCard"></div>
                    </div>
                </div>

                <div class="layout-right-top">
                    <div class="last-number-container">
                        <div class="drawn-title">Torbadan çıkan</div>
                        <div class="last-number pul" id="lastNumber">&ndash;</div>
                        <div class="countdown-timer" id="countdown" style="display:none;"></div>
                    </div>
                </div>

                <div class="layout-right-bottom">
                    <div class="drawn-numbers">
                        <div class="board-title">Pul tahtası</div>
                        <div class="numbers-grid" id="numbersGrid"></div>
                    </div>
                </div>

                <div class="layout-bottom">
                    <div class="players-list">
                        <h3>Hesap pusulası</h3>
                        <div id="playersList"></div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <div class="winner-announcement" id="winnerMsg"><div class="kind" id="winnerKind"></div><div class="who" id="winnerWho"></div></div>
    <div id="confettiContainer"></div>

    <script>
        let ws = null;
        let myPid = null;
        let myCard = null;
        let drawnNumbers = [];
        let autoDrawTimer = null;
        let countdownInterval = null;
        let lastState = null;

        // Oyun durumuna göre Başlat / Sayı Çek / Yeni Oyun. Bu butonlar data-host-only:
        // misafirlerde ortak lobi katmanı gizler, sunucu da yalnızca host'tan kabul eder.
        function applyGameControls() {
            const show = (id, on) => { document.getElementById(id).style.display = on ? 'inline-flex' : 'none'; };
            const started = lastState ? lastState.started : false;
            const finished = lastState ? !!lastState.tombala_winner : false;
            show('btnStart', !started);
            show('btnDraw', started && !finished);
            show('btnReset', started);
        }

        function el(tag, cls, text) {
            const e = document.createElement(tag);
            if (cls) e.className = cls;
            if (text !== undefined) e.textContent = text;
            return e;
        }

        function nameOf(pid) {
            const p = lastState && lastState.players.find(x => x.id === pid);
            return p ? p.name : 'Bir oyuncu';
        }

        function joinGame() {
            const name = document.getElementById('playerName').value.trim() || 'Misafir';
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

            ws.onopen = () => {
                ws.send(JSON.stringify({type: 'join', name: name}));
            };

            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                handleMessage(data);
            };

            ws.onclose = () => {
                console.log('Bağlantı kesildi');
            };
        }

        function handleMessage(data) {
            if (data.type === 'joined') {
                myPid = data.pid;
                document.getElementById('join-screen').style.display = 'none';
                document.getElementById('game-screen').style.display = 'block';
                document.getElementById('cardOwner').textContent = data.name ? data.name + ' kartı' : 'Kartın';
                initNumbersGrid();
                // Sunucu "state"i "joined"dan önce gönderir; kimliğimiz belli olunca yeniden çiz
                if (lastState) {
                    updateState(lastState);
                    updateLobby(lastState);
                    applyGameControls();
                }
            }
            else if (data.type === 'state') {
                lastState = data;
                updateState(data);
                updateLobby(data);
                applyGameControls();
            }
            else if (data.type === 'your_card') {
                myCard = data.card;
                displayCard();
                document.getElementById('cardContainer').style.display = 'block';
                document.getElementById('lobbyInfo').style.display = 'none';
            }
            else if (data.type === 'game_started') {
                document.getElementById('btnStart').style.display = 'none';
                document.getElementById('btnDraw').style.display = 'inline-flex';
                document.getElementById('btnCinko1').style.display = lastState && lastState.cinko1_winner ? 'none' : 'inline-flex';
                document.getElementById('btnCinko2').style.display = lastState && lastState.cinko2_winner ? 'none' : 'inline-flex';
                document.getElementById('btnTombala').style.display = 'inline-flex';
                document.getElementById('btnReset').style.display = 'inline-flex';
                applyGameControls();

                // Auto-draw countdown başlat
                startAutoDrawCountdown();
            }
            else if (data.type === 'number_drawn') {
                if (!drawnNumbers.includes(data.number)) drawnNumbers.push(data.number);
                updateNumbersGrid();
                displayCard();
                const ln = document.getElementById('lastNumber');
                ln.textContent = data.number;
                ln.classList.remove('fresh'); void ln.offsetWidth; ln.classList.add('fresh');

                const progress = (data.total / 90) * 100;
                document.getElementById('progressBar').style.width = progress + '%';

                startAutoDrawCountdown();
            }
            else if (data.type === 'cinko1_won') {
                showWinner('1. Çinko', data.winner);
                document.getElementById('btnCinko1').style.display = 'none';
                playSound('win');
            }
            else if (data.type === 'cinko2_won') {
                showWinner('2. Çinko', data.winner);
                document.getElementById('btnCinko2').style.display = 'none';
                playSound('win');
            }
            else if (data.type === 'tombala_won') {
                showWinner('Tombala', data.winner);
                document.getElementById('btnCinko1').style.display = 'none';
                document.getElementById('btnCinko2').style.display = 'none';
                document.getElementById('btnTombala').style.display = 'none';
                document.getElementById('btnDraw').style.display = 'none';
                createConfetti();
                playSound('tombala');

                if (countdownInterval) {
                    clearInterval(countdownInterval);
                    document.getElementById('countdown').style.display = 'none';
                }
            }
            else if (data.type === 'wrong_claim') {
                const what = data.claim_type === 'tombala' ? 'tombala' : (data.claim_type === 'cinko2' ? '2. çinko' : '1. çinko');
                if (data.pid === myPid) {
                    flashNote(`Kartın henüz ${what} değil`);
                } else {
                    flashNote(`${nameOf(data.pid)} erken "${what}" dedi`);
                }
            }
            else if (data.type === 'game_reset') {
                location.reload();
            }
        }

        function flashNote(text) {
            const c = document.getElementById('countdown');
            c.style.display = 'block';
            c.textContent = text;
            c.style.color = '#f0b3a8';
            clearTimeout(flashNote.t);
            flashNote.t = setTimeout(() => { c.style.color = ''; }, 2500);
        }

        function startAutoDrawCountdown() {
            if (countdownInterval) {
                clearInterval(countdownInterval);
            }
            if (lastState && lastState.tombala_winner) return;

            let timeLeft = 3; // AUTO_DRAW_INTERVAL
            const countdownEl = document.getElementById('countdown');
            countdownEl.style.display = 'block';
            countdownEl.textContent = `sıradaki pul ${timeLeft} sn`;

            countdownInterval = setInterval(() => {
                timeLeft--;
                if (timeLeft > 0) {
                    countdownEl.textContent = `sıradaki pul ${timeLeft} sn`;
                } else {
                    countdownEl.textContent = 'torba karışıyor...';
                }
            }, 1000);
        }

        function setWinner(id, pid) {
            const node = document.getElementById(id);
            node.textContent = pid ? nameOf(pid) : '—';
            node.classList.toggle('won', !!pid);
        }

        function updateState(data) {
            document.getElementById('totalDrawn').textContent = data.total_drawn;
            setWinner('cinko1', data.cinko1_winner);
            setWinner('cinko2', data.cinko2_winner);
            setWinner('tombala', data.tombala_winner);

            drawnNumbers = data.drawn_numbers.slice();
            updateNumbersGrid();
            displayCard();
            if (data.last_number) document.getElementById('lastNumber').textContent = data.last_number;

            const list = document.getElementById('playersList');
            list.textContent = '';
            data.players.slice().sort((a, b) => b.score - a.score).forEach((p, idx) => {
                const row = el('div', 'player-item' + (p.id === myPid ? ' me' : ''));
                row.appendChild(el('span', 'rank', (idx + 1) + '.'));
                row.appendChild(el('span', 'player-name', p.name));
                if (p.id === data.host_id) row.appendChild(el('span', 'host-badge', 'ev sahibi'));
                const pts = el('span', 'pts', String(p.score));
                pts.appendChild(el('small', '', ' puan'));
                row.appendChild(pts);
                list.appendChild(row);
            });

            const progress = (data.total_drawn / 90) * 100;
            document.getElementById('progressBar').style.width = progress + '%';
        }

        function updateLobby(data) {
            const lobbyInfo = document.getElementById('lobbyInfo');
            if (!data.started && data.players && data.players.length > 0) {
                const lobbyPlayers = document.getElementById('lobbyPlayers');
                lobbyInfo.style.display = 'block';
                lobbyPlayers.textContent = '';
                data.players.forEach(p => {
                    const row = el('div', 'player-item' + (p.id === myPid ? ' me' : ''));
                    row.appendChild(el('span', 'player-name', p.name));
                    if (p.id === data.host_id) row.appendChild(el('span', 'host-badge', 'ev sahibi'));
                    if (p.id === myPid) row.appendChild(el('span', 'tag', 'sen'));
                    lobbyPlayers.appendChild(row);
                });
            }
        }

        function initNumbersGrid() {
            const grid = document.getElementById('numbersGrid');
            if (grid.children.length) return;
            for (let i = 1; i <= 90; i++) {
                const ball = document.createElement('div');
                ball.className = 'number-ball';
                ball.id = `ball-${i}`;
                ball.textContent = i;
                grid.appendChild(ball);
            }
        }

        function updateNumbersGrid() {
            const last = drawnNumbers[drawnNumbers.length - 1];
            for (let i = 1; i <= 90; i++) {
                const ball = document.getElementById(`ball-${i}`);
                if (!ball) continue;
                ball.classList.toggle('drawn', drawnNumbers.includes(i));
                ball.classList.toggle('latest', i === last);
            }
        }

        function displayCard() {
            if (!myCard) return;
            const cardDiv = document.getElementById('myCard');
            const marked = new Set([...cardDiv.querySelectorAll('.card-cell.drawn')].map(c => c.textContent));
            cardDiv.textContent = '';

            for (let row = 0; row < 3; row++) {
                for (let col = 0; col < 9; col++) {
                    const cell = document.createElement('div');
                    const num = myCard[row][col];

                    if (num === null) {
                        cell.className = 'card-cell empty';
                    } else {
                        cell.className = 'card-cell';
                        cell.textContent = num;
                        if (drawnNumbers.includes(num)) {
                            cell.classList.add('drawn');
                            // her fasulye kendi açısıyla dursun; eskiler yeniden düşmesin
                            cell.style.setProperty('--r', ((num * 47) % 70 - 35) + 'deg');
                            if (marked.has(String(num))) cell.style.animation = 'none';
                        }
                    }
                    cardDiv.appendChild(cell);
                }
            }
        }

        function showWinner(kind, who) {
            const winnerDiv = document.getElementById('winnerMsg');
            document.getElementById('winnerKind').textContent = kind;
            document.getElementById('winnerWho').textContent = who;
            winnerDiv.style.display = 'none'; void winnerDiv.offsetWidth;
            winnerDiv.style.display = 'block';
            clearTimeout(showWinner.t);
            showWinner.t = setTimeout(() => {
                winnerDiv.style.display = 'none';
            }, 4000);
        }

        function createConfetti() {
            const colors = ['#9e2a2b', '#761d1f', '#c8955a', '#e6bd85', '#f5eddb'];
            const container = document.getElementById('confettiContainer');

            for (let i = 0; i < 90; i++) {
                setTimeout(() => {
                    const c = document.createElement('div');
                    c.className = 'confetti' + (i % 3 === 0 ? ' round' : '');
                    c.style.left = Math.random() * 100 + '%';
                    c.style.background = colors[Math.floor(Math.random() * colors.length)];
                    c.style.animationDuration = (Math.random() * 2 + 2) + 's';
                    container.appendChild(c);
                    setTimeout(() => c.remove(), 4200);
                }, i * 30);
            }
        }

        function playSound(type) {
            try {
                const context = new (window.AudioContext || window.webkitAudioContext)();
                const oscillator = context.createOscillator();
                const gainNode = context.createGain();
                oscillator.connect(gainNode);
                gainNode.connect(context.destination);
                const len = type === 'tombala' ? 1 : 0.5;
                oscillator.frequency.value = type === 'tombala' ? 1000 : 800;
                gainNode.gain.setValueAtTime(0.3, context.currentTime);
                gainNode.gain.exponentialRampToValueAtTime(0.01, context.currentTime + len);
                oscillator.start(context.currentTime);
                oscillator.stop(context.currentTime + len);
            } catch (e) {}
        }

        function startGame() {
            ws.send(JSON.stringify({type: 'start_game'}));
        }

        function drawNumber() {
            ws.send(JSON.stringify({type: 'draw_number'}));
        }

        function claimCinko1() {
            ws.send(JSON.stringify({type: 'claim_cinko1'}));
        }

        function claimCinko2() {
            ws.send(JSON.stringify({type: 'claim_cinko2'}));
        }

        function claimTombala() {
            ws.send(JSON.stringify({type: 'claim_tombala'}));
        }

        function resetGame() {
            ws.send(JSON.stringify({type: 'reset_game'}));
        }
    </script>
</body>
</html>
"""

# Sunucu mesaj yöneticisini override et
import lan.lan_server as server
server.handle_game_message = handle_game_message
server.send_state = send_state
server.on_player_joined = on_player_joined
server.HOST_ONLY_MESSAGES = {"start_game", "draw_number", "reset_game"}

def main():
    print("🎲 Tombala (Bingo) - LAN Edition")
    print("=" * 50)
    app = create_app(INDEX_HTML)
    run_server(app)

if __name__ == "__main__":
    main()
