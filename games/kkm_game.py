# kkm_game.py
# Kiss-Kill-Marry Oyunu - Valorant Edition

import asyncio
import os
import random
import sys

# LAN server modülünü ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import (
    create_app, run_server, broadcast, build_payload, 
    players, player_by_ws, clients, send_state
)

ROUND_TIME_LIMIT = 180  # saniye; istersen kapat (None)

# --- Karakterleri yükle ---
DEFAULT_CHARACTERS = [
    "Jett","Phoenix","Sage","Omen","Raze","Sova","Killjoy","Cypher","Brimstone",
    "Viper","Reyna","Skye","Yoru","Astra","Kay/O","Chamber","Neon","Fade","Harbor",
    "Gekko","Deadlock","Iso","Clove"
]

def load_characters():
    # games klasöründe character.txt'yi ara
    base_path = os.path.dirname(__file__)
    path = os.path.join(base_path, "character.txt")
    chars = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                name = line.strip()
                if name:
                    chars.append(name)
    if len(chars) < 3:
        chars = DEFAULT_CHARACTERS[:]  # yedek liste
    return chars

CHARACTERS = load_characters()

# --- Oyun durumu ---
current_round = None           # {"triplet": [a,b,c], "choices": {pid: {"kiss":i,"kill":i,"marry":i}}, "open": bool}
round_index = 0

def pick_unique_three():
    triplet = random.sample(CHARACTERS, 3)
    return triplet

async def send_state():
    # oyuncu listesi + skorlar
    state = {
        "players": [{"id": pid, "name": p["name"], "score": p["score"]} for pid, p in players.items()],
        "round_index": round_index,
        "round_open": bool(current_round and current_round.get("open")),
        "triplet": current_round["triplet"] if current_round else None,
    }
    await broadcast(build_payload("state", **state))

async def start_round():
    global current_round, round_index
    round_index += 1
    triplet = pick_unique_three()
    current_round = {"triplet": triplet, "choices": {}, "open": True}
    await broadcast(build_payload("round_start", round_index=round_index, triplet=triplet))
    await send_state()
    if ROUND_TIME_LIMIT:
        asyncio.create_task(round_timeout(round_index))

async def round_timeout(idx):
    await asyncio.sleep(ROUND_TIME_LIMIT)
    # süre dolduysa ve hâlâ aynı round açıksa kapat
    if current_round and current_round.get("open") and round_index == idx:
        await end_round()

def all_submitted():
    if not current_round: return False
    submitted = sum(1 for pid in current_round["choices"] if pid in players)
    return submitted >= len(players) and len(players) > 0

async def end_round():
    global current_round
    if not current_round: 
        return
    current_round["open"] = False
    # eksik verenler için boş bırak (puan yok)
    # Skor kuralı: Aynı eşleşmeleri paylaşan herkes + Kiss=1, Kill=1, Marry=2
    # Eşleşmelerin kaç kişi tarafından seçildiğine bakıp ortaklık puanı dağıtacağız.
    choices = current_round["choices"]  # pid -> {"kiss":i,"kill":i,"marry":i}
    if choices:
        # Sıklık tabloları
        from collections import defaultdict
        freq = {"kiss":[0,0,0],"kill":[0,0,0],"marry":[0,0,0]}
        for pid, ch in choices.items():
            for key in ("kiss","kill","marry"):
                idx = ch.get(key)
                if idx in (0,1,2):
                    freq[key][idx] += 1

        # Her oyuncuya ortaklık puanı
        for pid, ch in choices.items():
            sc = 0
            if "kiss" in ch:   sc += 1 if freq["kiss"][ch["kiss"]]   > 1 else 0
            if "kill" in ch:   sc += 1 if freq["kill"][ch["kill"]]   > 1 else 0
            if "marry" in ch:  sc += 2 if freq["marry"][ch["marry"]] > 1 else 0
            if pid in players:  # seçimini yapıp odadan çıkan oyuncu puan almaz
                players[pid]["score"] += sc

    # Tur sonucu yayınla
    await broadcast(build_payload("round_end", triplet=current_round["triplet"], choices=choices, players=players))
    await send_state()

async def handle_submit(pid, data):
    # data: {"kiss":0..2, "kill":0..2, "marry":0..2}
    if not current_round or not current_round.get("open"):
        return
    k = data.get("kiss"); l = data.get("kill"); m = data.get("marry")
    valid = {0,1,2}
    if k in valid and l in valid and m in valid and len({k,l,m}) == 3:
        current_round["choices"][pid] = {"kiss":k, "kill":l, "marry":m}
        await broadcast(build_payload("partial", who=pid, submitted=len(current_round["choices"]), total=len(players)))
        if all_submitted():
            await end_round()

# --- WebSocket mesaj işleyici ---
async def handle_game_message(ws, data):
    """Oyun mesajlarını işle"""
    typ = data.get("type")
    
    if typ == "start_round":
        # herhangi biri başlatabilir; gerçek hayatta host kontrolü eklenebilir
        await start_round()

    elif typ == "submit":
        pid = player_by_ws.get(ws)
        if not pid:
            return
        await handle_submit(pid, data.get("data") or {})

async def on_player_left(pid):
    """Ayrılan oyuncu yüzünden tur beklemesin: kalan herkes seçtiyse turu bitir"""
    if current_round and current_round.get("open") and all_submitted():
        await end_round()

# LAN server'ın handle_game_message fonksiyonunu override et
import lan.lan_server as lan_module
lan_module.handle_game_message = handle_game_message
lan_module.on_player_left = on_player_left
lan_module.send_state = send_state
lan_module.HOST_ONLY_MESSAGES = {"start_round"}

# --- HTML Arayüzü ---
INDEX_HTML = r"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <title>Kiss · Kill · Marry</title>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <style>
    /* Fotokopi fanzin: kesik kâğıt, bant, raster nokta, tek spot renk (floresan pembe) */
    :root{
      --paper:#efede6; --white:#fbfaf6; --ink:#141414; --gray:#6b6a66;
      --pink:#ff3f80; --tape:rgba(240,226,160,.72);
      --cond: Impact, Haettenschweiler, "Arial Narrow Bold", "Roboto Condensed", sans-serif-condensed, sans-serif;
      --type: "Courier New", Courier, monospace;
    }
    *{box-sizing:border-box;margin:0;padding:0}
    body{
      font-family:var(--type); color:var(--ink); min-height:100vh;
      background-color:var(--paper);
      background-image:
        radial-gradient(rgba(0,0,0,.07) 1px, transparent 1.2px),
        radial-gradient(rgba(0,0,0,.05) 1px, transparent 1.2px);
      background-size: 7px 7px, 13px 13px;
      background-position: 0 0, 3px 5px;
      padding: 18px 14px 100px; overflow-x:hidden;
    }
    .wrap{max-width:940px;margin:0 auto}

    /* Başlık: üç ayrı kesik şerit */
    .mast{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:6px 0 4px}
    .strip{font:clamp(2rem,9vw,3.6rem)/1 var(--cond);letter-spacing:.02em;padding:4px 12px 2px;text-transform:uppercase;
           box-shadow:2px 3px 0 rgba(0,0,0,.18)}
    .strip.k1{background:var(--pink);color:var(--ink);transform:rotate(-2deg)}
    .strip.k2{background:var(--ink);color:var(--white);transform:rotate(1.5deg)}
    .strip.k3{background:var(--white);color:var(--ink);border:3px solid var(--ink);transform:rotate(-1deg)}
    .issue{font:12px var(--type);text-transform:uppercase;letter-spacing:.2em;color:var(--gray);margin:10px 0 22px}

    /* Bantlı kâğıt parçası */
    .scrap{background:var(--white);padding:18px 18px 16px;position:relative;margin:0 0 22px;
           box-shadow:1px 2px 0 rgba(0,0,0,.12),3px 6px 14px rgba(0,0,0,.08)}
    .scrap::before{content:"";position:absolute;top:-10px;left:50%;width:92px;height:22px;margin-left:-46px;
                   background:var(--tape);transform:rotate(-3deg);box-shadow:0 1px 1px rgba(0,0,0,.08)}
    .scrap.tilt-l{transform:rotate(-.6deg)} .scrap.tilt-r{transform:rotate(.5deg)}
    .label{font:13px var(--type);text-transform:uppercase;letter-spacing:.18em;color:var(--gray);margin-bottom:10px}

    input{font:1.3rem var(--type);color:var(--ink);background:transparent;border:0;border-bottom:3px solid var(--ink);
          padding:6px 2px;outline:none;flex:1;min-width:160px}
    input:focus{border-bottom-color:var(--pink)}
    button{font:1.05rem var(--cond);letter-spacing:.06em;text-transform:uppercase;cursor:pointer;border:3px solid var(--ink);
           background:var(--ink);color:var(--white);padding:10px 18px;box-shadow:3px 3px 0 var(--pink)}
    button:active{transform:translate(2px,2px);box-shadow:1px 1px 0 var(--pink)}
    button.ghost{background:var(--white);color:var(--ink)}
    .row{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}
    .footer{font-size:12px;color:var(--gray);margin-top:12px}
    .pill{background:var(--ink);color:var(--white);padding:1px 6px}

    /* Kadro: fidye notu gibi kesik isimler */
    .bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin-bottom:22px}
    .stamp{font:1.1rem var(--cond);letter-spacing:.08em;text-transform:uppercase;border:3px solid var(--ink);padding:4px 10px;transform:rotate(-3deg);background:var(--white)}
    .stamp.open{border-color:var(--pink);color:var(--pink)}
    #players{display:flex;flex-wrap:wrap;gap:8px 6px}
    .cut{font:1.05rem var(--cond);padding:3px 8px 2px;text-transform:uppercase;letter-spacing:.03em;display:inline-flex;gap:6px;align-items:baseline}
    .cut:nth-child(3n+1){background:var(--white);border:2px solid var(--ink);transform:rotate(-2deg)}
    .cut:nth-child(3n+2){background:var(--ink);color:var(--white);transform:rotate(1.5deg)}
    .cut:nth-child(3n){background:var(--pink);transform:rotate(-1deg)}
    .cut small{font:12px var(--type);opacity:.85}
    .cut.done::after{content:"\2713";font:13px var(--type)}
    .cut.me{outline:2px dashed var(--ink);outline-offset:3px}

    /* Karakter kartları */
    .grid{display:grid;gap:26px 18px;grid-template-columns:repeat(3,1fr)}
    .opt{background:var(--white);position:relative;padding:0 0 14px;box-shadow:1px 2px 0 rgba(0,0,0,.14),3px 8px 16px rgba(0,0,0,.08)}
    .opt:nth-child(1){transform:rotate(-1.4deg)} .opt:nth-child(2){transform:rotate(.8deg)} .opt:nth-child(3){transform:rotate(-.4deg)}
    .opt::before{content:"";position:absolute;top:-11px;left:18px;width:70px;height:22px;background:var(--tape);transform:rotate(-8deg);z-index:2}
    .opt::after{content:"";position:absolute;top:-9px;right:14px;width:56px;height:20px;background:var(--tape);transform:rotate(10deg);z-index:2}
    .halftone{height:92px;position:relative;overflow:hidden;
              background-color:var(--white);
              background-image:radial-gradient(circle, var(--ink) 38%, transparent 40%);
              background-size:9px 9px;
              -webkit-mask-image:linear-gradient(115deg, #000 0%, rgba(0,0,0,.55) 45%, transparent 85%);
              mask-image:linear-gradient(115deg, #000 0%, rgba(0,0,0,.55) 45%, transparent 85%)}
    .num{position:absolute;top:10px;left:12px;font:2.4rem/1 var(--cond);color:var(--pink);z-index:1;text-shadow:2px 2px 0 var(--ink)}
    .opt h3{font:clamp(1.6rem,5vw,2.3rem)/1 var(--cond);letter-spacing:.01em;padding:0 14px;margin:-26px 0 12px;
            position:relative;z-index:1;word-break:break-word}
    .opt h3 span{background:var(--white);padding:2px 6px 0;box-decoration-break:clone;-webkit-box-decoration-break:clone}
    .choices{display:flex;gap:8px;padding:0 14px}
    .cbtn{flex:1;padding:9px 0 7px;font-size:1rem;box-shadow:none;border-width:2px}
    .cbtn[data-role=kiss]{background:var(--white);color:var(--ink);border-color:var(--pink)}
    .cbtn[data-role=kill]{background:var(--white);color:var(--ink)}
    .cbtn[data-role=marry]{background:var(--white);color:var(--ink);border-style:double;border-width:4px}
    .cbtn.on[data-role=kiss]{background:var(--pink);border-color:var(--ink)}
    .cbtn.on[data-role=kill]{background:var(--ink);color:var(--white)}
    .cbtn.on[data-role=marry]{background:var(--ink);color:var(--white);border-color:var(--white);outline:2px solid var(--ink)}
    .opt:has(.cbtn.on) .halftone{background-image:radial-gradient(circle, var(--pink) 38%, transparent 40%)}

    /* Çıkartma: seçilen rol kartın köşesine yapışır */
    .sticker{position:absolute;right:-10px;top:30px;z-index:3;width:82px;height:82px;border-radius:50%;
             display:none;align-items:center;justify-content:center;font:1.4rem var(--cond);letter-spacing:.04em;text-transform:uppercase;
             transform:rotate(14deg);box-shadow:2px 3px 0 rgba(0,0,0,.25)}
    .sticker.kiss{display:flex;background:var(--pink);color:var(--ink);border:3px solid var(--ink)}
    .sticker.kill{display:flex;background:var(--ink);color:var(--white);border-radius:4px;width:86px;height:56px;transform:rotate(-9deg)}
    .sticker.marry{display:flex;background:var(--white);color:var(--ink);border:6px double var(--ink)}
    .sticker.pop{animation:stick .22s ease-out}
    @keyframes stick{from{transform:scale(1.6) rotate(30deg);opacity:0}to{opacity:1}}
    .muted{font-size:12px;color:var(--gray);padding:10px 14px 0}

    .hint{margin-top:18px;font-size:14px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
    .sent{font:1.1rem var(--cond);text-transform:uppercase;letter-spacing:.1em;color:var(--pink);border:3px solid var(--pink);padding:2px 10px;transform:rotate(-4deg);display:none}
    .sent.show{display:inline-block}

    /* Arka sayfa: daktilo dökümü */
    #log{background:var(--white);padding:18px;position:relative;box-shadow:1px 2px 0 rgba(0,0,0,.12)}
    #log::before{content:"Arka sayfa";display:block;font:1.2rem var(--cond);text-transform:uppercase;letter-spacing:.08em;
                 border-bottom:3px solid var(--ink);padding-bottom:4px;margin-bottom:10px}
    #log .entry{padding:8px 0;border-bottom:1px dashed #bdbab2;font-size:14px;line-height:1.5}
    #log .entry b{font-family:var(--cond);font-weight:400;letter-spacing:.04em;text-transform:uppercase}
    #log table{border-collapse:collapse;width:100%;margin-top:6px;font-size:13px}
    #log td,#log th{text-align:left;padding:3px 6px 3px 0;vertical-align:top}
    #log th{font:12px var(--type);text-transform:uppercase;letter-spacing:.12em;color:var(--gray);font-weight:400}
    #log td.k{color:#c41d5c} #log td.m{text-decoration:underline}

    /* Ortak lobi katmanı */
    #klan-lobby{background:var(--white);color:var(--ink);border:3px solid var(--ink);border-radius:0;box-shadow:4px 4px 0 var(--pink);font-family:var(--type)}
    #klan-lobby small{color:var(--gray);font:12px var(--type)}
    #klan-lobby select{background:var(--white);color:var(--ink);border:2px solid var(--ink);border-radius:0;font:12px var(--type)}
    #klan-lobby .klan-icon,#klan-toast .klan-icon{display:none}
    #klan-toast{border-radius:0;background:var(--ink);color:var(--white);font:700 13px var(--type);box-shadow:3px 3px 0 var(--pink)}
    #klan-toast.klan-ok{background:var(--ink)} #klan-toast.klan-wait{background:#c41d5c}

    @media (max-width:720px){
      .grid{grid-template-columns:1fr;gap:28px}
      .halftone{height:64px}
      .sticker{top:10px;right:-4px;width:64px;height:64px;font-size:1.1rem}
      .num{font-size:1.7rem;top:6px}
      .opt h3{margin-top:-16px}
      .sticker.kill{width:74px;height:48px}
    }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="mast" lang="en"><span class="strip k1">Kiss</span><span class="strip k2">Kill</span><span class="strip k3">Marry</span></div>
    <div class="issue">Fotokopi fanzin &middot; sayı <span id="issueNo">00</span> &middot; yerel ağ baskısı</div>

    <div id="join" class="scrap tilt-l">
      <div class="label" id="joinLabel">Adını yaz, içeri gir</div>
      <div class="row">
        <input id="name" data-klan-name placeholder="isim" maxlength="24" autocomplete="off" />
        <button id="joinBtn" data-klan-join>Odaya katıl</button>
        <button id="hostStartBtn" class="ghost" data-host-only title="Yeni turu host başlatır">Yeni tur</button>
      </div>
      <div class="footer">Aynı ağdaki herkes şu adresten girer: <span id="hostUrl" class="pill"></span></div>
    </div>

    <div id="state" class="bar">
      <span class="stamp" id="roundStamp">Tur <span id="roundIdx">0</span> &middot; <span id="roundOpen">kapalı</span></span>
      <div id="players"></div>
    </div>

    <div id="round" style="display:none">
      <div class="grid" id="triplet"></div>
      <div class="hint"><span>Biri <b>kiss</b>, biri <b>kill</b>, biri <b>marry</b>. Çoğunlukla aynı seçersen puan alırsın.</span><span class="sent" id="sentMark">gönderildi</span></div>
      <div style="height:26px"></div>
    </div>

    <div id="log" style="display:none"></div>
  </div>

<script>
let ws, pid=null, currentTriplet=null, currentRound=0, myPick={kiss:null,kill:null,marry:null};
let submittedIds=new Set(), joined=false, lastPlayers=[];
const ROLES=["kiss","kill","marry"];

function $(id){return document.getElementById(id)}
function el(tag,cls,text){const e=document.createElement(tag); if(cls) e.className=cls; if(text!==undefined) e.textContent=text; return e;}

function logEntry(node){
  const box=$("log"); box.style.display="block";
  const entry=el("div","entry"); entry.appendChild(node);
  box.insertBefore(entry, box.children[0]||null);
  while(box.children.length>12) box.removeChild(box.lastChild);
}
function logText(text){ logEntry(el("span","",text)); }

function renderPlayers(list){
  lastPlayers=list;
  const box=$("players"); box.textContent="";
  list.forEach(p=>{
    const c=el("span","cut"+(p.id===pid?" me":"")+(submittedIds.has(p.id)?" done":""), p.name);
    c.appendChild(el("small","",p.score+"p"));
    box.appendChild(c);
  });
}

function setStatus(idx, open){
  $("roundIdx").textContent=idx||0;
  $("roundOpen").textContent=open?"açık":"kapalı";
  $("roundStamp").classList.toggle("open",!!open);
  $("issueNo").textContent=String(idx||0).padStart(2,"0");
}

function renderTriplet(names){
  currentTriplet=names;
  myPick={kiss:null,kill:null,marry:null};
  $("sentMark").classList.remove("show");
  const box=$("triplet"); box.textContent="";
  names.forEach((n,idx)=>{
    const card=el("div","opt");
    const ht=el("div","halftone"); card.appendChild(ht);
    card.appendChild(el("div","num","#"+(idx+1)));
    const h=el("h3"); h.appendChild(el("span","",n)); card.appendChild(h);
    const st=el("div","sticker"); st.id="stk-"+idx; st.lang="en"; card.appendChild(st);
    const row=el("div","choices");
    ROLES.forEach(r=>{
      const b=el("button","cbtn",r); b.lang="en";
      b.dataset.role=r; b.dataset.idx=idx;
      b.onclick=()=>pick(r,idx);
      row.appendChild(b);
    });
    card.appendChild(row);
    card.appendChild(el("div","muted","seçilmedi")).id="sel-"+idx;
    box.appendChild(card);
  });
}

function paintPicks(changedIdx){
  for(let i=0;i<3;i++){
    const role=ROLES.find(r=>myPick[r]===i)||null;
    const st=$("stk-"+i);
    st.className="sticker"+(role?" "+role:"");
    st.textContent=role||"";
    if(role && i===changedIdx){ st.classList.add("pop"); }
    $("sel-"+i).textContent=role?"seçim: "+role:"seçilmedi";
    document.querySelectorAll('.cbtn[data-idx="'+i+'"]').forEach(b=>b.classList.toggle("on", b.dataset.role===role));
  }
}

function pick(role, idx){
  // bu isimdeki eski rolü kaldır, bu rol başka isimdeyse oradan al
  ROLES.forEach(r=>{ if(myPick[r]===idx) myPick[r]=null; });
  myPick[role]=idx;
  // iki seçim yapıldıysa üçüncüsü zaten belli: kalan rol kalan isme
  const free=ROLES.filter(r=>myPick[r]===null);
  if(free.length===1){
    const used=new Set(ROLES.map(r=>myPick[r]).filter(v=>v!==null));
    const left=[0,1,2].find(i=>!used.has(i));
    if(left!==undefined) myPick[free[0]]=left;
  }
  paintPicks(idx);
  if(ROLES.every(r=>myPick[r]!==null) && new Set(ROLES.map(r=>myPick[r])).size===3){
    ws.send(JSON.stringify({type:"submit", data:myPick}));
    $("sentMark").classList.add("show");
  }
}

function showRoundEnd(msg){
  const t=msg.triplet, wrap=el("div");
  const head=el("div"); head.appendChild(el("b","","Tur "+currentRound+" kapandı"));
  wrap.appendChild(head);
  const ids=Object.keys(msg.choices||{});
  if(!ids.length){ wrap.appendChild(el("div","","Kimse seçim yapmadı.")); logEntry(wrap); return; }
  const tbl=el("table"), hr=el("tr");
  ["kim","kiss","kill","marry"].forEach(h=>{const th=el("th","",h); if(h!=="kim") th.lang="en"; hr.appendChild(th);});
  tbl.appendChild(hr);
  ids.forEach(id=>{
    const ch=msg.choices[id], info=msg.players&&msg.players[id];
    const tr=el("tr");
    tr.appendChild(el("td","",info?info.name:"(ayrıldı)"));
    tr.appendChild(el("td","k",t[ch.kiss]));
    tr.appendChild(el("td","",t[ch.kill]));
    tr.appendChild(el("td","m",t[ch.marry]));
    tbl.appendChild(tr);
  });
  wrap.appendChild(tbl);
  logEntry(wrap);
}

function connect(){
  const proto=location.protocol==="https:"?"wss":"ws";
  ws=new WebSocket(proto+"://"+location.host+"/ws");
  ws.onmessage=(ev)=>{
    try{
      const msg=JSON.parse(ev.data);
      if(msg.type==="joined"){
        pid=msg.pid; joined=true;
        $("joinLabel").textContent="İçeridesin: "+msg.name;
        $("name").style.display="none"; $("joinBtn").style.display="none";
        renderPlayers(lastPlayers);
      }
      if(msg.type==="state"){
        renderPlayers(msg.players||[]);
        setStatus(msg.round_index, msg.round_open);
        // yalnızca yeni turda kartları yeniden çiz: başkası katılınca seçimler silinmesin
        if(msg.triplet && msg.round_open){
          if(msg.round_index!==currentRound){ currentRound=msg.round_index; submittedIds=new Set(); renderTriplet(msg.triplet); }
          $("round").style.display="block";
        } else {
          $("round").style.display="none";
        }
      }
      if(msg.type==="round_start"){
        currentRound=msg.round_index; submittedIds=new Set();
        setStatus(msg.round_index,true);
        $("round").style.display="block";
        renderTriplet(msg.triplet);
        renderPlayers(lastPlayers);
      }
      if(msg.type==="partial"){
        submittedIds.add(msg.who);
        renderPlayers(lastPlayers);
      }
      if(msg.type==="round_end"){
        showRoundEnd(msg);
        submittedIds=new Set();
        $("round").style.display="none";
      }
    }catch(e){console.error(e);}
  };
  // bağlantı koparsa ortak lobi katmanı sayfayı yenileyip aynı oyuncu olarak geri bağlar
}

window.addEventListener("load", ()=>{
  $("hostUrl").textContent=location.protocol+"//"+location.host;
  $("joinBtn").onclick=()=>{
    const name=$("name").value.trim()||"Misafir";
    const send=()=>ws.send(JSON.stringify({type:"join", name}));
    if(ws.readyState===WebSocket.OPEN){ send(); }
    else { ws.addEventListener("open", send, {once:true}); }
  };
  $("hostStartBtn").onclick=()=>{ ws.send(JSON.stringify({type:"start_round"})); };
  connect();
});
</script>
</body>
</html>
"""

def main():
    print("🎮 Kiss · Kill · Marry - Valorant Edition")
    print(f"📂 {len(CHARACTERS)} karakter yüklendi")
    
    app = create_app(INDEX_HTML)
    run_server(app)

if __name__ == "__main__":
    main()
