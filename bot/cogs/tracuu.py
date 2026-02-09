import os
import re
import json
import time
import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus, urlparse
from collections import defaultdict

import aiohttp
from bs4 import BeautifulSoup

import discord
from discord.ext import commands
from discord import app_commands

# ================= CONFIG =================
DAILY_LIMIT = 10000
DB_PATH = "tracuu_system.sqlite3"
CACHE_TTL = 60 * 60 * 6
MAX_SOURCES = 8
PER_REQUEST_TIMEOUT = 10
TOTAL_TIMEOUT = 55
DEBUG_DEFAULT = True
USER_AGENT = "Mozilla/5.0"
HEADERS = {"User-Agent": USER_AGENT}
TZ = timezone(timedelta(hours=7))

BLOCKED_DOMAINS = [
    "wikipedia.org",
    "wiktionary.org",
    "vdic.com",
    "soha.vn/dict",
    "thivien.net",
]

PREFERRED_KEYWORDS = [
    "who",
    "cdc",
    "nih",
    "pubmed",
    "nejm",
    "thelancet",
    "bmj",
    ".gov",
    ".edu",
]


# ================= DATABASE =================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS daily_limits (
        day TEXT PRIMARY KEY,
        count INTEGER
    )
    """
    )

    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS cache (
        key TEXT PRIMARY KEY,
        value TEXT,
        expire INTEGER
    )
    """
    )

    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT,
        query TEXT,
        duration REAL,
        status TEXT
    )
    """
    )

    conn.commit()
    conn.close()


init_db()


# ================= UTIL =================
def today_key():
    return datetime.now(TZ).date().isoformat()


def incr_limit():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    key = today_key()
    cur.execute("INSERT OR IGNORE INTO daily_limits(day,count) VALUES (?,0)", (key,))
    cur.execute("UPDATE daily_limits SET count=count+1 WHERE day=?", (key,))
    conn.commit()
    cur.execute("SELECT count FROM daily_limits WHERE day=?", (key,))
    count = cur.fetchone()[0]
    conn.close()
    return count


def get_limit():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT count FROM daily_limits WHERE day=?", (today_key(),))
    r = cur.fetchone()
    conn.close()
    return r[0] if r else 0


def cache_get(key):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT value,expire FROM cache WHERE key=?", (key,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    value, expire = row
    if expire < int(time.time()):
        return None
    return json.loads(value)


def cache_set(key, value, ttl=CACHE_TTL):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    expire = int(time.time()) + ttl
    cur.execute(
        "REPLACE INTO cache(key,value,expire) VALUES (?,?,?)",
        (key, json.dumps(value), expire),
    )
    conn.commit()
    conn.close()


def log_query(query, duration, status):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO logs(timestamp,query,duration,status) VALUES (?,?,?,?)",
        (datetime.now(TZ).isoformat(), query, duration, status),
    )
    conn.commit()
    conn.close()


def domain_score(url):
    d = urlparse(url).netloc.lower()

    for b in BLOCKED_DOMAINS:
        if b in d:
            return -10

    score = 0
    for k in PREFERRED_KEYWORDS:
        if k in d:
            score += 5

    if d.endswith(".gov") or d.endswith(".edu"):
        score += 6

    return score


# ================= SCRAPE =================
async def scrape_bing(query, session):
    cache_key = f"bing:{query}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    q = query + " y khoa cơ chế tác động nghiên cứu"
    url = "https://www.bing.com/search?q=" + quote_plus(q)

    results = []
    async with session.get(url, headers=HEADERS) as resp:
        html = await resp.text()

    soup = BeautifulSoup(html, "html.parser")
    for li in soup.select("li.b_algo"):
        a = li.find("a")
        if not a:
            continue
        link = a["href"]
        sc = domain_score(link)
        if sc < 0:
            continue
        results.append({"title": a.text, "url": link, "score": sc})

    results.sort(key=lambda x: x["score"], reverse=True)
    results = results[:MAX_SOURCES]

    cache_set(cache_key, results)
    return results


async def fetch_page(url, session):
    cache_key = f"page:{url}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    text = ""
    try:
        async with session.get(url, headers=HEADERS) as resp:
            html = await resp.text()
        soup = BeautifulSoup(html, "html.parser")
        paragraphs = soup.find_all("p")
        text = " ".join(p.text for p in paragraphs if len(p.text) > 80)[:5000]
    except:
        pass

    data = {"url": url, "content": text}
    cache_set(cache_key, data)
    return data


# ================= ANALYSIS =================
def summarize(query, sentences):
    important = []
    for s in sentences:
        if any(w.lower() in s.lower() for w in query.split()):
            important.append(s.strip())
    important = important[:8]

    answer = "".join(f"• {s}\n" for s in important)
    return answer if answer else "Không đủ dữ liệu chuyên sâu."


async def deep_pipeline(query, debug=False):
    if get_limit() >= DAILY_LIMIT:
        raise RuntimeError("Đã đạt giới hạn 10.000 request hôm nay.")

    t0 = time.time()
    stage_times = {}

    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=PER_REQUEST_TIMEOUT)
    ) as session:
        t = time.time()
        results = await scrape_bing(query, session)
        stage_times["search"] = time.time() - t

        pages = []
        t = time.time()
        for r in results:
            pages.append(await fetch_page(r["url"], session))
        stage_times["fetch"] = time.time() - t

    t = time.time()
    sentences = []
    for p in pages:
        sentences += re.split(r"(?<=[.!?]) +", p["content"])
    answer = summarize(query, sentences)
    stage_times["analysis"] = time.time() - t

    incr_limit()
    duration = time.time() - t0
    log_query(query, duration, "OK")

    return {
        "query": query,
        "answer": answer,
        "sources": results,
        "stage_times": stage_times,
        "duration": duration,
        "daily": get_limit(),
    }


# ================= DISCORD =================
class TraCuuCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="tracuu", description="Tra cứu chuyên sâu - lọc nguồn uy tín"
    )
    async def tracuu(
        self,
        interaction: discord.Interaction,
        question: str,
        debug: bool = DEBUG_DEFAULT,
    ):
        await interaction.response.defer(thinking=True)
        try:
            res = await asyncio.wait_for(
                deep_pipeline(question, debug), timeout=TOTAL_TIMEOUT
            )
        except Exception as e:
            await interaction.followup.send(f"❌ Lỗi: {e}")
            return

        embed = discord.Embed(title="TRACUU DEEP SYSTEM", color=0x111111)
        embed.add_field(name="Câu hỏi", value=question[:1000], inline=False)
        embed.add_field(
            name="Trả lời chuyên sâu", value=res["answer"][:1000], inline=False
        )

        src = ""
        for i, r in enumerate(res["sources"], start=1):
            src += f"[{i}] {r['title']} - {urlparse(r['url']).netloc}\n"
        embed.add_field(name="Nguồn tham khảo", value=src[:1000], inline=False)

        if debug:
            dbg = "\n".join(
                f"{k}: {round(v,2)}s" for k, v in res["stage_times"].items()
            )
            dbg += f"\nTotal: {round(res['duration'],2)}s"
            embed.add_field(name="DEBUG", value=dbg[:1000], inline=False)

        embed.set_footer(text=f"Hôm nay: {res['daily']}/{DAILY_LIMIT}")
        await interaction.followup.send(embed=embed)


async def setup(bot):
    await bot.add_cog(TraCuuCog(bot))
