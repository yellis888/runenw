import os, json, hmac, hashlib, time, random, sqlite3, asyncio
from urllib.parse import parse_qsl
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
# Railway: attach a Volume at /data and set DB_PATH=/data/game.sqlite3.
DB_PATH = os.getenv("DB_PATH", "/data/game.sqlite3" if os.path.isdir("/data") else "game.sqlite3")
PORT = int(os.getenv("PORT", "8000"))
ROLL_COST = 10_000
START_BALANCE = 100_000
DAILY_REWARD = 5_000
RARITIES = [
    ("Обычный", 5500, 1), ("Необычный", 2500, 2), ("Редкий", 1200, 4),
    ("Эпический", 600, 8), ("Легендарный", 160, 16),
    ("Мифический", 35, 32), ("Радужный 🌈", 5, 100),
]
LETTERS = "АВЕКМНОРСТУХ"
REGIONS = ["01", "02", "50", "77", "78", "99", "116", "123", "777"]
SERIES = {"ЕКХ": 8, "АМР": 7, "ККХ": 6, "АОО": 5}

app = FastAPI(title="Nomer Game")
app.mount("/static", StaticFiles(directory="static"), name="static")

@contextmanager
def db():
    folder = os.path.dirname(os.path.abspath(DB_PATH))
    os.makedirs(folder, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    try:
        yield con
        con.commit()
    except:
        con.rollback()
        raise
    finally:
        con.close()

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS players(
          user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
          coins INTEGER NOT NULL DEFAULT 100000, xp INTEGER NOT NULL DEFAULT 0,
          level INTEGER NOT NULL DEFAULT 1, last_daily INTEGER NOT NULL DEFAULT 0,
          equipped_plate_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS plates(
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL,
          plate TEXT NOT NULL UNIQUE, rarity TEXT NOT NULL, power INTEGER NOT NULL,
          obtained_at INTEGER NOT NULL, value INTEGER NOT NULL DEFAULT 1000,
          equipped_slot INTEGER,
          FOREIGN KEY(owner_id) REFERENCES players(user_id)
        );
        CREATE TABLE IF NOT EXISTS listings(
          id INTEGER PRIMARY KEY AUTOINCREMENT, plate_id INTEGER NOT NULL UNIQUE,
          seller_id INTEGER NOT NULL, price INTEGER NOT NULL CHECK(price>0),
          created_at INTEGER NOT NULL,
          FOREIGN KEY(plate_id) REFERENCES plates(id),
          FOREIGN KEY(seller_id) REFERENCES players(user_id)
        );
        """)
        # Safe additive migration for existing SQLite installs.
        cols = {r["name"] for r in c.execute("PRAGMA table_info(players)")}
        if "equipped_plate_id" not in cols:
            c.execute("ALTER TABLE players ADD COLUMN equipped_plate_id INTEGER")
        cols = {r["name"] for r in c.execute("PRAGMA table_info(plates)")}
        if "value" not in cols: c.execute("ALTER TABLE plates ADD COLUMN value INTEGER NOT NULL DEFAULT 1000")
        if "equipped_slot" not in cols: c.execute("ALTER TABLE plates ADD COLUMN equipped_slot INTEGER")

def validate_init_data(init_data: str):
    if not BOT_TOKEN: raise HTTPException(500, "BOT_TOKEN не настроен")
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash")
        auth_date = int(pairs.get("auth_date", "0"))
        if time.time() - auth_date > 86400: raise ValueError("expired")
        data_check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash): raise ValueError("bad hash")
        return json.loads(pairs["user"])
    except Exception:
        raise HTTPException(401, "Не удалось проверить Telegram. Открой игру через кнопку бота.")

def player(user):
    uid = int(user["id"])
    with db() as c:
        c.execute("INSERT OR IGNORE INTO players(user_id,username,first_name,coins) VALUES(?,?,?,?)",
                  (uid, user.get("username",""), user.get("first_name","Игрок"), START_BALANCE))
        c.execute("UPDATE players SET username=?,first_name=? WHERE user_id=?",
                  (user.get("username",""), user.get("first_name","Игрок"), uid))
        return dict(c.execute("SELECT * FROM players WHERE user_id=?", (uid,)).fetchone())

def xp_required(level): return level * 100

def add_xp(uid, amount):
    with db() as c:
        row = c.execute("SELECT xp,level FROM players WHERE user_id=?", (uid,)).fetchone()
        xp, level = row["xp"] + amount, row["level"]
        while xp >= xp_required(level):
            xp -= xp_required(level); level += 1
        c.execute("UPDATE players SET xp=?,level=? WHERE user_id=?", (xp, level, uid))

def roll_rarity():
    rarity, _, power = random.choices(RARITIES, weights=[r[1] for r in RARITIES], k=1)[0]
    return rarity, power

def make_plate():
    # Plate format: А123ВС 77. Series and memorable digits affect appraisal.
    digits = f"{random.randrange(1000):03d}"
    series = "".join(random.choice(LETTERS) for _ in range(2))
    first = random.choice(LETTERS)
    plate = f"{first}{digits}{series} {random.choice(REGIONS)}"
    beautiful = (digits in {"000","111","222","333","444","555","666","777","888","999"}
                 or digits[0] == digits[1] == digits[2]
                 or digits in {"123","234","321","007","100","200"})
    return plate, beautiful, series

def calc_value(power, beautiful, series):
    base = power * 1000
    return int(base * (3 if beautiful else 1) * SERIES.get(series, 1))

def current_user(request: Request):
    data = request.headers.get("X-Telegram-Init-Data", "")
    if not data: raise HTTPException(401, "Открой Mini App через Telegram.")
    return validate_init_data(data)

@app.get("/")
async def index(): return FileResponse("static/index.html")

@app.get("/api/state")
async def state(request: Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    with db() as c:
        plates=c.execute("""SELECT id,plate,rarity,power,value,equipped_slot FROM plates
          WHERE owner_id=? ORDER BY power DESC,id DESC LIMIT 100""",(uid,)).fetchall()
        total=c.execute("SELECT COUNT(*) n FROM plates WHERE owner_id=?",(uid,)).fetchone()["n"]
        equipped=c.execute("SELECT plate FROM plates WHERE id=? AND owner_id=?",(p.get("equipped_plate_id"),uid)).fetchone()
    return {"player":p,"xp_needed":xp_required(p["level"]),"plates":[dict(x) for x in plates],
            "plate_count":total,"equipped":equipped["plate"] if equipped else None,
            "roll_cost":ROLL_COST,"daily_reward":DAILY_REWARD}

@app.post("/api/roll")
async def roll(request: Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    rarity,power=roll_rarity(); plate,beautiful,series=make_plate()
    value=calc_value(power,beautiful,series)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        balance=c.execute("SELECT coins FROM players WHERE user_id=?",(uid,)).fetchone()["coins"]
        if balance < ROLL_COST: raise HTTPException(400,"Недостаточно денег. Нужно 10 000 ₽.")
        c.execute("UPDATE players SET coins=coins-? WHERE user_id=?",(ROLL_COST,uid))
        # Collision-safe generation.
        while c.execute("SELECT 1 FROM plates WHERE plate=?",(plate,)).fetchone():
            plate,beautiful,series=make_plate(); value=calc_value(power,beautiful,series)
        c.execute("""INSERT INTO plates(owner_id,plate,rarity,power,obtained_at,value)
          VALUES(?,?,?,?,?,?)""",(uid,plate,rarity,power,int(time.time()),value))
    add_xp(uid,20)
    return {"plate":plate,"rarity":rarity,"power":power,"value":value,"beautiful":beautiful,
            "series_bonus":SERIES.get(series,1),"balance":balance-ROLL_COST}

@app.post("/api/daily")
async def daily(request: Request):
    u=current_user(request); player(u); uid=int(u["id"]); now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT last_daily FROM players WHERE user_id=?",(uid,)).fetchone()
        if now-row["last_daily"] < 86400:
            remain=86400-(now-row["last_daily"])
            raise HTTPException(400,f"Награда уже получена. Подожди {remain//3600} ч. {(remain%3600)//60} мин.")
        c.execute("UPDATE players SET coins=coins+?,last_daily=? WHERE user_id=?",(DAILY_REWARD,now,uid))
    add_xp(uid,10)
    return {"ok":True,"reward":DAILY_REWARD}

@app.post("/api/equip")
async def equip(request: Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    body=await request.json(); plate_id=int(body.get("plate_id",0))
    with db() as c:
        item=c.execute("SELECT id,rarity FROM plates WHERE id=? AND owner_id=?",(plate_id,uid)).fetchone()
        if not item: raise HTTPException(404,"Номер не найден.")
        if item["rarity"] not in ("Легендарный","Мифический","Радужный 🌈"):
            raise HTTPException(400,"Устанавливать можно только легендарные и более редкие номера.")
        c.execute("UPDATE players SET equipped_plate_id=? WHERE user_id=?",(plate_id,uid))
    return {"ok":True}

@app.post("/api/charm")
async def charm(request: Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    body=await request.json(); plate_id=int(body.get("plate_id",0)); slot=int(body.get("slot",0))
    if slot not in (1,2,3): raise HTTPException(400,"Слот должен быть от 1 до 3.")
    with db() as c:
        item=c.execute("SELECT id,rarity FROM plates WHERE id=? AND owner_id=?",(plate_id,uid)).fetchone()
        if not item: raise HTTPException(404,"Номер не найден.")
        if item["rarity"] not in ("Эпический","Легендарный","Мифический","Радужный 🌈"):
            raise HTTPException(400,"Талисманом может быть эпический или более редкий номер.")
        c.execute("UPDATE plates SET equipped_slot=NULL WHERE owner_id=? AND equipped_slot=?",(uid,slot))
        c.execute("UPDATE plates SET equipped_slot=? WHERE id=?",(slot,plate_id))
    return {"ok":True}

@app.post("/api/sell-government")
async def sell_government(request: Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    body=await request.json(); plate_id=int(body.get("plate_id",0))
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        item=c.execute("SELECT id,value FROM plates WHERE id=? AND owner_id=?",(plate_id,uid)).fetchone()
        if not item: raise HTTPException(404,"Номер не найден в гараже.")
        c.execute("DELETE FROM listings WHERE plate_id=?",(plate_id,))
        c.execute("DELETE FROM plates WHERE id=?",(plate_id,))
        c.execute("UPDATE players SET coins=coins+? WHERE user_id=?",(item["value"],uid))
    return {"ok":True,"earned":item["value"]}

@app.get("/api/market")
async def market(request: Request):
    u=current_user(request); p=player(u)
    if p["level"]<5: raise HTTPException(403,"Рынок откроется на 5 уровне.")
    with db() as c:
        rows=c.execute("""SELECT l.id,l.price,p.plate,p.rarity,p.value,pl.first_name
          FROM listings l JOIN plates p ON p.id=l.plate_id JOIN players pl ON pl.user_id=l.seller_id
          ORDER BY l.created_at DESC LIMIT 40""").fetchall()
    return {"items":[dict(x) for x in rows]}

class Listing(BaseModel):
    plate_id:int
    price:int=Field(ge=1,le=1_000_000_000)

@app.post("/api/sell")
async def sell(body:Listing,request:Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    if p["level"]<5: raise HTTPException(403,"Рынок откроется на 5 уровне.")
    with db() as c:
        owned=c.execute("SELECT id FROM plates WHERE id=? AND owner_id=?",(body.plate_id,uid)).fetchone()
        if not owned: raise HTTPException(404,"Номер не найден в гараже.")
        if c.execute("SELECT 1 FROM listings WHERE plate_id=?",(body.plate_id,)).fetchone():
            raise HTTPException(400,"Этот номер уже выставлен.")
        c.execute("INSERT INTO listings(plate_id,seller_id,price,created_at) VALUES(?,?,?,?)",
                  (body.plate_id,uid,body.price,int(time.time())))
    return {"ok":True}

class Buy(BaseModel): listing_id:int

@app.post("/api/buy")
async def buy(body:Buy,request:Request):
    u=current_user(request); p=player(u); uid=int(u["id"])
    if p["level"]<5: raise HTTPException(403,"Рынок откроется на 5 уровне.")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        item=c.execute("SELECT l.*,p.plate FROM listings l JOIN plates p ON p.id=l.plate_id WHERE l.id=?",(body.listing_id,)).fetchone()
        if not item: raise HTTPException(404,"Объявление уже недоступно.")
        if item["seller_id"]==uid: raise HTTPException(400,"Нельзя купить собственный номер.")
        buyer=c.execute("SELECT coins FROM players WHERE user_id=?",(uid,)).fetchone()
        if buyer["coins"]<item["price"]: raise HTTPException(400,"Не хватает денег.")
        c.execute("DELETE FROM listings WHERE id=?",(body.listing_id,))
        c.execute("UPDATE players SET coins=coins-? WHERE user_id=?",(item["price"],uid))
        c.execute("UPDATE players SET coins=coins+? WHERE user_id=?",(item["price"],item["seller_id"]))
        c.execute("UPDATE plates SET owner_id=? WHERE id=?",(uid,item["plate_id"]))
    add_xp(uid,10)
    return {"ok":True,"plate":item["plate"]}

@app.get("/api/top")
async def top(request:Request):
    u=current_user(request); player(u)
    with db() as c:
        rows=c.execute("""SELECT p.user_id,p.first_name,p.level,p.xp,p.coins,
          COUNT(n.id) count, COALESCE(SUM(n.value),0) plate_value,
          p.coins+COALESCE(SUM(n.value),0) assets
          FROM players p LEFT JOIN plates n ON n.owner_id=p.user_id
          GROUP BY p.user_id ORDER BY assets DESC LIMIT 10""").fetchall()
    return {"items":[dict(x) for x in rows]}

async def start_handler(message:Message):
    if not WEBAPP_URL.startswith("https://"):
        await message.answer("Игра ещё не настроена: добавь WEBAPP_URL с HTTPS-адресом.")
        return
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎮 Открыть NOMER GAME",web_app=WebAppInfo(url=WEBAPP_URL))]])
    await message.answer("🚘 Добро пожаловать в NOMER GAME!\nСобирай номера, повышай уровень и открывай рынок на 5 уровне.",reply_markup=kb)

async def bot_loop():
    bot=Bot(BOT_TOKEN); dp=Dispatcher()
    dp.message.register(start_handler,CommandStart())
    await dp.start_polling(bot)

async def serve():
    init_db()
    if not BOT_TOKEN: raise RuntimeError("Укажи BOT_TOKEN.")
    config=uvicorn.Config(app,host="0.0.0.0",port=PORT,log_level="info")
    await asyncio.gather(uvicorn.Server(config).serve(),bot_loop())

if __name__=="__main__": asyncio.run(serve())
