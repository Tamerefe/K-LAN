# bilgi_yarismasi_game.py
# Bilgi Yarışması - LAN Edition
#
# Host yarışmayı başlatır, herkes telefonundan 4 şıktan birini seçer.
# Doğru ve hızlı cevap daha çok puan alır. Sorular games/sorular.txt dosyasından gelir.

import asyncio
import os
import random
import sys

# LAN server modülünü ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import (
    create_app, run_server, broadcast, build_payload,
    players, player_by_ws, host_id, is_online
)

# --- Oyun Ayarları ---
QUESTION_TIME = 20                 # saniye: her soru için süre
QUESTIONS_PER_GAME = 10            # lobide varsayılan soru sayısı
COUNT_CHOICES = (5, 10, 15, 20)    # host'un seçebileceği soru sayıları
BASE_POINTS = 500                  # doğru cevabın taban puanı
MAX_POINTS = 1000                  # anında verilen doğru cevabın puanı
LATE_GRACE = 0.5                   # saniye: ağ gecikmesi için süre sonrası tolerans

QUESTIONS_FILE = os.path.join(os.path.dirname(__file__), "sorular.txt")

DEFAULT_QUESTIONS = [  # sorular.txt yoksa ya da boşsa
    {"q": "Türkiye'nin başkenti neresidir?", "answers": ["Ankara", "İstanbul", "İzmir", "Bursa"]},
    {"q": "Bir üçgenin iç açıları toplamı kaç derecedir?", "answers": ["180", "360", "90", "270"]},
    {"q": "Suyun kimyasal formülü nedir?", "answers": ["H2O", "CO2", "O2", "NaCl"]},
]

def load_questions(path=QUESTIONS_FILE):
    """sorular.txt'yi oku: 'Soru | Doğru | Yanlış | ...' (ilk cevap doğru olandır)"""
    questions = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            for line_no, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = [p.strip() for p in line.split("|")]
                text, answers = parts[0], [a for a in parts[1:] if a]
                if not text or not 2 <= len(answers) <= 4 or len(set(answers)) != len(answers):
                    print(f"⚠️  sorular.txt satır {line_no} atlandı (Soru | Doğru | Yanlış ... biçiminde, 2-4 farklı cevap olmalı)")
                    continue
                questions.append({"q": text, "answers": answers})
    return questions or [dict(q) for q in DEFAULT_QUESTIONS]

def prepare_question(item):
    """Şıkları karıştır; doğru cevabın yeni yerini sakla"""
    order = list(range(len(item["answers"])))
    random.shuffle(order)
    return {
        "q": item["q"],
        "options": [item["answers"][i] for i in order],
        "correct": order.index(0),   # cevaplar listesinde ilk sıradaki doğruydu
    }

# --- Oyun Durumu ---
game = {
    "phase": "lobby",          # lobby | question | reveal | finished
    "game_id": 0,              # her başlat/sıfırla'da artar; eski zamanlayıcıları durdurur
    "questions": [],           # bu yarışmanın soruları (prepare_question çıktısı)
    "index": -1,               # şu anki soru
    "answers": {},             # pid -> (seçilen şık, kaç saniyede)
    "started_at": 0.0,         # sorunun sunucu saatine göre başlama anı
    "scores": {},              # pid -> bu yarışmadaki toplam puan
    "gains": {},               # pid -> son sorudan kazanılan puan
    "question_count": QUESTIONS_PER_GAME,
    "available": len(load_questions()),
}

def now():
    return asyncio.get_running_loop().time()

def current():
    q = game["questions"]
    return q[game["index"]] if 0 <= game["index"] < len(q) else None

def online_players():
    return [pid for pid in players if is_online(pid)]

def count_options():
    """Host'un seçebileceği soru sayıları (elde olandan fazlası olmasın)"""
    available = game["available"]
    choices = [n for n in COUNT_CHOICES if n <= available]
    if available not in choices and available < max(COUNT_CHOICES):
        choices.append(available)
    return sorted(set(choices))

def points_for(elapsed):
    """Doğru cevap: hızlı olan daha çok puan alır (BASE_POINTS..MAX_POINTS)"""
    left = max(0.0, 1.0 - elapsed / QUESTION_TIME)
    return BASE_POINTS + round((MAX_POINTS - BASE_POINTS) * left)

async def send_state():
    """Herkese ortak durumu gönder. Doğru cevap yalnızca açıklama anında gönderilir."""
    phase = game["phase"]
    q = current()
    state = {
        "players": [{"id": pid, "name": p["name"], "score": game["scores"].get(pid, 0),
                     "online": is_online(pid),
                     "answered": phase == "question" and pid in game["answers"]}
                    for pid, p in players.items()],
        "host_id": host_id(),
        "phase": phase,
        "game_id": game["game_id"],
        "index": game["index"],
        "total": len(game["questions"]),
        "question_count": game["question_count"],
        "count_options": count_options(),
        "duration": QUESTION_TIME,
    }
    if q and phase in ("question", "reveal"):
        state["question"] = q["q"]
        state["options"] = q["options"]
    if phase == "question":
        state["time_left"] = round(max(0.0, game["started_at"] + QUESTION_TIME - now()), 2)
        state["answered"] = len(game["answers"])
        state["expected"] = len(online_players())
    if phase == "reveal" and q:
        counts = [0] * len(q["options"])
        for choice, _ in game["answers"].values():
            counts[choice] += 1
        state["reveal"] = {"correct": q["correct"], "counts": counts, "gains": game["gains"],
                           "last": game["index"] >= len(game["questions"]) - 1}
    await broadcast(build_payload("state", **state))

async def start_game(count):
    """Yeni yarışma: soruları dosyadan yeniden oku, karıştır, puanları sıfırla"""
    pool = load_questions()
    game["available"] = len(pool)
    if count not in count_options():
        count = game["question_count"]
    count = max(1, min(count, len(pool)))
    game["question_count"] = count
    game["game_id"] += 1
    game["questions"] = [prepare_question(item) for item in random.sample(pool, count)]
    game["scores"] = {pid: 0 for pid in players}
    game["gains"] = {}
    await ask(0)

async def ask(index):
    game["phase"] = "question"
    game["index"] = index
    game["answers"] = {}
    game["gains"] = {}
    game["started_at"] = now()
    await send_state()
    asyncio.ensure_future(question_timer(game["game_id"], index))

async def question_timer(game_id, index):
    await asyncio.sleep(QUESTION_TIME + LATE_GRACE)
    if game["game_id"] == game_id and game["index"] == index and game["phase"] == "question":
        await reveal()

async def reveal():
    """Süre doldu ya da herkes cevapladı: puanları hesapla, doğru cevabı göster"""
    q = current()
    if game["phase"] != "question" or not q:
        return
    game["phase"] = "reveal"
    gains = {}
    for pid, (choice, elapsed) in game["answers"].items():
        gains[pid] = points_for(elapsed) if choice == q["correct"] else 0
        game["scores"][pid] = game["scores"].get(pid, 0) + gains[pid]
    game["gains"] = gains
    await send_state()

async def everyone_answered_check():
    expected = online_players()
    if game["phase"] == "question" and expected and all(pid in game["answers"] for pid in expected):
        await reveal()

async def handle_answer(ws, pid, data):
    q = current()
    if game["phase"] != "question" or not q or pid in game["answers"]:
        return  # cevap yalnızca bir kez verilir
    choice = data.get("choice")
    if isinstance(choice, bool) or not isinstance(choice, int) or not 0 <= choice < len(q["options"]):
        return
    elapsed = now() - game["started_at"]
    if elapsed > QUESTION_TIME + LATE_GRACE:
        return
    game["answers"][pid] = (choice, elapsed)
    await send_state()
    await everyone_answered_check()
    try:
        await ws.send_str(build_payload("your_answer", choice=choice))
    except Exception:
        pass  # bağlantı tam o anda koptu: geri dönünce on_player_joined yeniden gönderir

async def next_question():
    if game["phase"] != "reveal":
        return
    if game["index"] + 1 < len(game["questions"]):
        await ask(game["index"] + 1)
    else:
        game["phase"] = "finished"
        await send_state()

async def reset_game():
    game["game_id"] += 1
    game["phase"] = "lobby"
    game["questions"] = []
    game["index"] = -1
    game["answers"] = {}
    game["gains"] = {}
    game["scores"] = {}
    game["available"] = len(load_questions())
    await send_state()

async def handle_game_message(ws, data):
    pid = player_by_ws.get(ws)
    if not pid:
        return
    typ = data.get("type")
    payload = data.get("data")
    if not isinstance(payload, dict):
        payload = {}
    # start_game / next_question / reset_game yalnızca host'tan gelir (HOST_ONLY_MESSAGES)
    if typ == "answer":
        await handle_answer(ws, pid, payload)
    elif typ == "start_game":
        if game["phase"] in ("lobby", "finished"):
            count = payload.get("count")
            await start_game(count if isinstance(count, int) and not isinstance(count, bool) else game["question_count"])
    elif typ == "next_question":
        await next_question()
    elif typ == "reset_game":
        await reset_game()

async def on_player_joined(ws, pid):
    """Sayfası yenilenen oyuncu verdiği cevabı yeniden öğrenir"""
    if game["phase"] in ("question", "reveal") and pid in game["answers"]:
        await ws.send_str(build_payload("your_answer", choice=game["answers"][pid][0]))

async def on_player_left(pid):
    """Ayrılan oyuncu yüzünden soru beklemesin"""
    await everyone_answered_check()

# Sunucu mesaj yöneticisini override et
import lan.lan_server as server
server.handle_game_message = handle_game_message
server.send_state = send_state
server.on_player_joined = on_player_joined
server.on_player_left = on_player_left
server.HOST_ONLY_MESSAGES = {"start_game", "next_question", "reset_game"}

# --- HTML Arayüzü ---
INDEX_HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Bilgi Yarışması</title>
<style>
  /* Sınav kâğıdı: krem kâğıt, mürekkep mavisi yazı, kurşun kalem optik form, kırmızı öğretmen kalemi */
  :root {
    --desk: #d8d1c2;
    --paper: #fbf8f0;
    --paper-edge: #e3dccb;
    --ink: #1f2b3d;
    --ink-soft: #5b6578;
    --rule: #cddbe9;
    --margin: #e4a0a0;
    --form: #e9b8a8;          /* optik formun somon rengi */
    --form-soft: #f6e3dc;
    --lead: #2e2e2e;          /* kurşun kalem */
    --pen: #c0262d;           /* kırmızı kalem */
    --serif: Georgia, Cambria, "Times New Roman", serif;
    --mono: Consolas, "Courier New", ui-monospace, monospace;
    --hand: "Segoe Print", "Bradley Hand", "Marker Felt", "Comic Sans MS", cursive;
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  body {
    margin: 0; min-height: 100vh; padding: 18px 12px 120px;
    background: var(--desk);
    color: var(--ink);
    font-family: var(--serif);
    font-variant-numeric: lining-nums;   /* Georgia'nın sarkık eski stil rakamları yerine (1938 gibi yıllar) */
    -webkit-tap-highlight-color: transparent;
  }
  .sheet {
    position: relative; max-width: 720px; margin: 0 auto;
    background: var(--paper);
    border: 1px solid var(--paper-edge);
    box-shadow: 4px 4px 0 #c4bba8, 8px 8px 0 #b3a993;   /* kâğıt destesi */
    padding: 22px 22px 26px 54px;
  }
  .sheet::before {   /* kırmızı kenar boşluğu çizgisi */
    content: ""; position: absolute; top: 0; bottom: 0; left: 38px; width: 2px; background: var(--margin);
  }
  @media (max-width: 520px) {
    body { padding: 0 0 120px; }
    .sheet { box-shadow: none; border: 0; min-height: 100vh; padding: 16px 14px 24px 34px; }
    .sheet::before { left: 22px; }
  }

  .kicker { font: 700 11px/1 var(--mono); letter-spacing: .18em; text-transform: uppercase; color: var(--ink-soft); }
  h1 { font-size: 30px; font-weight: 700; margin: 6px 0 2px; letter-spacing: -.01em; }
  h2 { font-size: 20px; margin: 0 0 12px; font-weight: 700; }
  .note { color: var(--ink-soft); font-style: italic; }
  .center { text-align: center; }
  input, select, button { font: inherit; color: inherit; }

  /* form alanları: kâğıt üstünde çizgi */
  .field { display: grid; gap: 4px; margin: 18px 0; }
  .field span { font: 700 11px/1 var(--mono); letter-spacing: .14em; text-transform: uppercase; color: var(--ink-soft); }
  .field input, .field select {
    width: 100%; padding: 8px 2px; font-size: 20px; background: transparent;
    border: 0; border-bottom: 2px solid var(--ink); border-radius: 0; outline: none;
  }
  .field input:focus { border-bottom-color: var(--pen); }
  .field select { appearance: auto; font-size: 18px; }

  /* butonlar: mürekkep damgası */
  .stamp {
    display: inline-block; width: 100%; padding: 13px 18px; cursor: pointer;
    background: var(--ink); color: var(--paper); border: 0; border-radius: 3px;
    font: 700 14px/1 var(--mono); letter-spacing: .16em; text-transform: uppercase;
  }
  .stamp:active { transform: translateY(1px); }
  .stamp.red { background: transparent; color: var(--pen); border: 2px solid var(--pen); }
  .link {
    background: none; border: 0; padding: 0; cursor: pointer; color: var(--pen);
    font: 700 12px/1 var(--mono); letter-spacing: .12em; text-transform: uppercase; text-decoration: underline;
  }

  /* başlık kutusu: sınav kâğıdının üst bilgisi */
  .head { display: grid; grid-template-columns: 1fr auto; gap: 6px 14px; align-items: end;
          border-bottom: 2px solid var(--ink); padding-bottom: 10px; margin-bottom: 16px; }
  .head .title { font-weight: 700; font-size: 20px; }
  .head .meta { display: flex; gap: 0; border: 1.5px solid var(--ink); font: 700 13px/1 var(--mono); }
  .head .meta > * { padding: 7px 10px; white-space: nowrap; }
  .head .meta > * + * { border-left: 1.5px solid var(--ink); }
  .head .meta b { font-weight: 700; }
  .head .meta small { font-weight: 400; color: var(--ink-soft); margin-right: 6px; letter-spacing: .08em; }
  .head .tools { grid-column: 1 / -1; display: flex; justify-content: flex-end; }
  @media (max-width: 520px) { .head { grid-template-columns: 1fr; } .head .meta { justify-self: start; } }

  /* aday listesi */
  .roster { list-style: none; margin: 0 0 18px; padding: 0; border-top: 1px solid var(--rule); }
  .roster li { display: flex; gap: 12px; align-items: baseline; padding: 9px 2px; border-bottom: 1px solid var(--rule); font-size: 18px; }
  .roster .no { font: 700 13px/1 var(--mono); color: var(--ink-soft); width: 28px; }
  .roster .tag { margin-left: auto; font: 700 11px/1 var(--mono); letter-spacing: .12em; text-transform: uppercase; color: var(--pen); }
  .roster li.me .who, .board li.me .name {   /* fosforlu kalemle işaretlenmiş isim */
    background: linear-gradient(100deg, transparent 0 2px, #fbe98a 2px calc(100% - 3px), transparent calc(100% - 3px)) 0 60% / 100% 62% no-repeat;
  }
  .roster li.away { color: var(--ink-soft); text-decoration: line-through; }

  /* cetvel şeklinde süre */
  .ruler { position: relative; height: 22px; border: 1.5px solid var(--ink); background:
             repeating-linear-gradient(90deg, var(--ink) 0 1px, transparent 1px 10%) bottom / 100% 9px no-repeat,
             repeating-linear-gradient(90deg, var(--ink) 0 1px, transparent 1px 2%) bottom / 100% 5px no-repeat,
             #fff; }
  #timerBar { position: absolute; left: 0; top: 0; bottom: 0; width: 100%; background: rgba(233,184,168,.75);
              border-right: 2px solid var(--pen); }
  #timerText.low { color: var(--pen); }

  #qText { font-size: 23px; line-height: 1.4; margin: 18px 0 14px; }
  #qText::before { content: attr(data-no); font-weight: 700; margin-right: 6px; }
  @media (max-width: 520px) { #qText { font-size: 20px; } }

  /* şıklar: optik form satırları */
  .options { display: grid; gap: 2px; }
  .opt {
    position: relative; display: flex; align-items: center; gap: 14px; width: 100%;
    min-height: 58px; padding: 8px 10px 8px 6px; text-align: left; cursor: pointer;
    background: transparent; border: 0; border-bottom: 1px dashed var(--rule); border-radius: 0;
    font-size: 19px; color: var(--ink);
  }
  .opt:disabled { cursor: default; color: var(--ink); }
  .opt:not(:disabled):hover { background: var(--form-soft); }
  .opt .bubble {
    flex: 0 0 34px; height: 34px; border-radius: 50%;
    border: 2px solid var(--form); color: #c97d66; background: #fff;
    display: grid; place-items: center; font: 700 15px/1 var(--mono);
    transition: background .15s, color .15s, transform .15s;
  }
  .opt .txt { display: grid; gap: 2px; }
  .opt .count { font: italic 13px/1.2 var(--serif); color: var(--pen); }
  .opt.picked .bubble {   /* kurşun kalemle doldurulmuş */
    background: repeating-linear-gradient(115deg, #3a3a3a 0 2px, #262626 2px 4px);
    border-color: var(--lead); color: rgba(255,255,255,.35); transform: scale(1.04);
  }
  .opt.dim { color: #9aa1ad; }
  .opt.dim .bubble { opacity: .55; }
  .opt.correct::after {   /* öğretmenin kırmızı kalemle çizdiği daire */
    content: ""; position: absolute; left: -8px; right: 30%; top: 3px; bottom: 3px;
    border: 2.5px solid var(--pen); border-radius: 50% / 50%; transform: rotate(-1.2deg);
    pointer-events: none;
  }
  .opt.correct::before {
    content: "✓"; position: absolute; right: 8px; top: 50%; transform: translateY(-55%) rotate(-6deg);
    font: 700 34px/1 var(--hand); color: var(--pen);
  }
  .opt.wrong .txt > span:first-child { text-decoration: line-through; text-decoration-color: var(--pen); text-decoration-thickness: 2.5px; }
  .opt.wrong::before {
    content: "✗"; position: absolute; right: 10px; top: 50%; transform: translateY(-55%) rotate(4deg);
    font: 700 30px/1 var(--hand); color: var(--pen);
  }

  #answerInfo { margin: 14px 0 0; min-height: 22px; }

  /* kırmızı kalem notu */
  #resultMsg { font: 700 30px/1.2 var(--hand); color: var(--pen); transform: rotate(-2deg);
               margin: 20px 0 12px; text-align: center; }

  /* puan çizelgesi */
  .board { list-style: none; margin: 0 0 18px; padding: 0; }
  .board li { display: flex; align-items: baseline; gap: 8px; padding: 8px 2px; font-size: 18px; }
  .board .rank { font: 700 14px/1 var(--mono); width: 30px; color: var(--ink-soft); }
  .board li:first-child .rank { color: var(--pen); }
  .board .name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 55%; }
  .board .dots { flex: 1; border-bottom: 2px dotted #b9c3d0; transform: translateY(-4px); }
  .board .gain { font: 700 16px/1 var(--hand); color: var(--pen); }
  .board .pts { font: 700 16px/1 var(--mono); min-width: 48px; text-align: right; }
  #final .board li:first-child { font-size: 22px; font-weight: 700; }

  .gap { height: 6px; }

  /* ortak lobi kutusu (lan_server) bu sayfada kâğıt etiketi gibi görünsün */
  #klan-lobby { background: var(--paper); color: var(--ink); border: 1.5px solid var(--ink); border-radius: 0;
                box-shadow: 3px 3px 0 #b3a993; font: 700 12px/1.4 var(--mono); letter-spacing: .04em; }
  #klan-lobby small { color: var(--ink-soft); font: italic 12px/1.3 var(--serif); letter-spacing: 0; }
  #klan-lobby select { background: #fff; color: var(--ink); border: 1px solid var(--ink); border-radius: 0; font: 12px var(--mono); }
  #klan-lobby .klan-icon, #klan-toast .klan-icon { display: none; }
  #klan-toast { border-radius: 0; font: 700 13px/1.3 var(--mono); letter-spacing: .04em; box-shadow: 3px 3px 0 rgba(0,0,0,.25); }
</style>
</head>
<body>
<div class="sheet">
  <section id="join">
    <div class="kicker">LAN · Soru Kitapçığı · A</div>
    <h1>Bilgi Yarışması</h1>
    <p class="note">Aday bilgilerini doldur, salona gir.</p>
    <label class="field">
      <span>Adı Soyadı</span>
      <input id="playerName" data-klan-name maxlength="24" autocomplete="off" placeholder="...">
    </label>
    <button id="joinBtn" class="stamp" data-klan-join>Salona Gir</button>
  </section>

  <div id="game" hidden>
    <header class="head">
      <div>
        <div class="kicker">Soru Kitapçığı · A</div>
        <div class="title">Bilgi Yarışması</div>
      </div>
      <div class="meta">
        <span><small>SORU</small><b id="progress">-</b></span>
        <span><small>SÜRE</small><b id="timerText">--:--</b></span>
        <span><small>PUAN</small><b id="myScore">0</b></span>
      </div>
      <div class="tools"><button id="endBtn" class="link" data-host-only hidden>Sınavı bitir</button></div>
    </header>

    <section id="lobby" hidden>
      <h2>Aday listesi</h2>
      <ul id="lobbyPlayers" class="roster"></ul>
      <div data-host-only>
        <label class="field">
          <span>Soru sayısı</span>
          <select id="countSel"></select>
        </label>
        <button id="startBtn" class="stamp">Sınavı Başlat</button>
      </div>
      <p class="note center" data-guest-only>Sınav, host başlatınca açılacak.</p>
    </section>

    <section id="question" hidden>
      <div class="ruler"><div id="timerBar"></div></div>
      <div id="qText"></div>
      <div id="options" class="options"></div>
      <p id="answerInfo" class="note"></p>
      <div id="revealBox" hidden>
        <div id="resultMsg"></div>
        <ol id="miniBoard" class="board"></ol>
        <button id="nextBtn" class="stamp" data-host-only>Sonraki Soru</button>
        <p class="note center" data-guest-only>Host sonraki soruya geçecek.</p>
      </div>
    </section>

    <section id="final" hidden>
      <div class="kicker">Sonuç Belgesi</div>
      <h2 style="font-size:26px;margin-top:6px">Puan çizelgesi</h2>
      <ol id="finalBoard" class="board"></ol>
      <button id="againBtn" class="stamp red" data-host-only>Yeni sınav · lobiye dön</button>
      <p class="note center" data-guest-only>Host yeni bir sınav açabilir.</p>
    </section>
  </div>
</div>

<script>
let ws = null, me = null, st = null;
let myAnswer = null, qKey = null, deadline = 0, timerRaf = null;
const LETTERS = ['A', 'B', 'C', 'D'];
const $ = (id) => document.getElementById(id);

function send(type, data) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(data ? { type, data } : { type }));
}

function joinGame() {
  const name = $('playerName').value.trim() || 'Oyuncu';
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(proto + '//' + location.host + '/ws');
  ws.onopen = () => ws.send(JSON.stringify({ type: 'join', name }));
  ws.onmessage = (ev) => { try { handle(JSON.parse(ev.data)); } catch (e) { console.error(e); } };
}

function handle(m) {
  if (m.type === 'joined') {
    me = m.pid;
    $('join').hidden = true; $('game').hidden = false;
    render();
  } else if (m.type === 'state') {
    const key = m.game_id + ':' + m.index;
    if (key !== qKey) { qKey = key; myAnswer = null; }   // yeni soru
    st = m;
    if (m.phase === 'question') deadline = performance.now() + m.time_left * 1000;
    render();
  } else if (m.type === 'your_answer') {
    myAnswer = m.choice;
    render();
  }
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function ranked() {
  return st.players.slice().sort((a, b) => b.score - a.score || a.name.localeCompare(b.name, 'tr'));
}

function fillBoard(list, rows, gains) {
  list.textContent = '';
  rows.forEach((p, i) => {
    const li = el('li', p.id === me ? 'me' : '');
    li.appendChild(el('span', 'rank', String(i + 1).padStart(2, '0')));
    li.appendChild(el('span', 'name', p.name + (p.online ? '' : ' (bağlantı koptu)')));
    li.appendChild(el('span', 'dots'));
    if (gains && gains[p.id]) li.appendChild(el('span', 'gain', '+' + gains[p.id]));
    li.appendChild(el('span', 'pts', p.score));
    list.appendChild(li);
  });
}

function render() {
  if (!st || !me) return;
  const phase = st.phase;
  const mine = st.players.find((p) => p.id === me);
  $('myScore').textContent = mine ? mine.score : 0;
  $('endBtn').hidden = !(phase === 'question' || phase === 'reveal');
  $('lobby').hidden = phase !== 'lobby';
  $('question').hidden = !(phase === 'question' || phase === 'reveal');
  $('final').hidden = phase !== 'finished';

  if (phase === 'lobby') renderLobby();
  else if (phase === 'question' || phase === 'reveal') renderQuestion();
  else if (phase === 'finished') fillBoard($('finalBoard'), ranked());
}

function renderLobby() {
  const ul = $('lobbyPlayers'); ul.textContent = '';
  st.players.forEach((p, i) => {
    const cls = [p.id === me ? 'me' : '', p.online ? '' : 'away'].join(' ').trim();
    const li = el('li', cls);
    li.appendChild(el('span', 'no', String(i + 1).padStart(2, '0')));
    li.appendChild(el('span', 'who', p.name));
    if (p.id === st.host_id) li.appendChild(el('span', 'tag', 'host'));
    ul.appendChild(li);
  });
  const sel = $('countSel');
  const wanted = st.count_options.join(',');
  if (sel.dataset.opts !== wanted) {          // seçimi her durumda sıfırlamamak için
    sel.textContent = '';
    st.count_options.forEach((n) => { const o = el('option', '', n + ' soru'); o.value = n; sel.appendChild(o); });
    sel.dataset.opts = wanted;
    sel.value = String(st.question_count);
  }
}

function renderQuestion() {
  const reveal = st.phase === 'reveal' ? st.reveal : null;
  $('progress').textContent = (st.index + 1) + '/' + st.total;
  $('qText').textContent = st.question;
  $('qText').dataset.no = (st.index + 1) + '.';

  // Butonlar yalnızca yeni soruda / açıklamada yeniden kurulur. Başkaları cevap verdikçe gelen
  // güncellemelerde aynı butonlar kalır: telefonda o anda yapılan dokunuş kaybolmaz.
  const box = $('options');
  const boxKey = qKey + ':' + (reveal ? 'reveal' : 'question');
  if (box.dataset.key !== boxKey) {
    box.dataset.key = boxKey;
    box.textContent = '';
    st.options.forEach((text, i) => {
      const b = el('button', 'opt opt-' + i);
      b.appendChild(el('span', 'bubble', LETTERS[i]));
      const txt = el('span', 'txt');
      txt.appendChild(el('span', '', text));
      if (reveal) txt.appendChild(el('span', 'count', reveal.counts[i] ? reveal.counts[i] + ' kişi işaretledi' : 'kimse işaretlemedi'));
      b.appendChild(txt);
      b.onclick = () => {
        if (myAnswer !== null || !st || st.phase !== 'question') return;
        myAnswer = i;                     // anında göster; sunucu "your_answer" ile onaylar
        send('answer', { choice: i });
        render();
      };
      box.appendChild(b);
    });
  }
  [...box.children].forEach((b, i) => {
    b.classList.toggle('picked', myAnswer === i);
    b.classList.toggle('correct', !!reveal && i === reveal.correct);
    b.classList.toggle('wrong', !!reveal && myAnswer === i && i !== reveal.correct);
    b.classList.toggle('dim', reveal ? (i !== reveal.correct && myAnswer !== i)
                                     : (myAnswer !== null && myAnswer !== i));
    b.disabled = !!reveal || myAnswer !== null;
  });

  if (!reveal) {
    $('answerInfo').textContent = myAnswer === null
      ? 'Cevabını işaretle.'
      : 'İşaretlendi. ' + st.answered + '/' + st.expected + ' aday cevap verdi.';
    $('revealBox').hidden = true;
    startTimer();
  } else {
    stopTimer(0);
    $('answerInfo').textContent = '';
    const gain = reveal.gains[me] || 0;
    $('resultMsg').textContent = myAnswer === null ? 'Süre doldu, boş bıraktın'
      : myAnswer === reveal.correct ? 'Doğru! +' + gain : 'Yanlış';
    fillBoard($('miniBoard'), ranked().slice(0, 5), reveal.gains);
    $('nextBtn').textContent = reveal.last ? 'Sonuçları göster' : 'Sonraki soru';
    $('revealBox').hidden = false;
  }
}

function startTimer() {
  if (timerRaf) return;
  const tick = () => {
    const left = Math.max(0, deadline - performance.now()) / 1000;
    $('timerBar').style.width = (100 * left / st.duration) + '%';
    $('timerText').textContent = clock(left);
    $('timerText').classList.toggle('low', left <= 5);
    timerRaf = (left > 0 && st.phase === 'question') ? requestAnimationFrame(tick) : null;
  };
  tick();
}

function stopTimer(left) {
  if (timerRaf) { cancelAnimationFrame(timerRaf); timerRaf = null; }
  $('timerBar').style.width = (100 * left / (st ? st.duration : 1)) + '%';
  $('timerText').textContent = clock(left);
  $('timerText').classList.remove('low');
}

function clock(seconds) {
  const s = Math.ceil(seconds);
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}

$('joinBtn').onclick = joinGame;
$('playerName').addEventListener('keydown', (e) => { if (e.key === 'Enter') joinGame(); });
$('startBtn').onclick = () => send('start_game', { count: parseInt($('countSel').value, 10) });
$('nextBtn').onclick = () => send('next_question');
$('againBtn').onclick = () => send('reset_game');
$('endBtn').onclick = () => { if (confirm('Sınav bitirilip lobiye dönülsün mü?')) send('reset_game'); };
</script>
</body>
</html>
"""

def main():
    print("🧠 Bilgi Yarışması - LAN Edition")
    print(f"📂 {len(load_questions())} soru yüklendi ({os.path.basename(QUESTIONS_FILE)})")
    print("=" * 50)
    app = create_app(INDEX_HTML)
    run_server(app)

if __name__ == "__main__":
    main()
