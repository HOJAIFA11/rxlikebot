# ============================================================
#  FF Like Pro
#  Developed by MD Roman Ahmad
#  Telegram: @MD_Roman_Ahmad
#  Channel: https://t.me/+mkj2Sb0dpqFhYzA1
# ============================================================

import asyncio
import binascii
import glob
import json
import os
import random
import threading
import time
from datetime import datetime, timedelta, timezone

import aiohttp
import requests
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

import like_pb2
import like_count_pb2
import uid_generator_pb2
from jwt_generator import generate_jwt

import config
import database

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
ACCOUNT_DIR = os.environ.get("ACCOUNT_DIR", BASE_DIR)
LEGACY_TOKEN_CACHE_FILE = os.path.join(DATA_DIR, "token_cache.json")

URLS = config.URLS
REGION_ALIASES = config.REGION_ALIASES
REGION_ACCOUNT_FILE = config.REGION_ACCOUNT_FILE

JWT_CONCURRENCY = config.JWT_CONCURRENCY
LIKE_CONCURRENCY = config.LIKE_CONCURRENCY
TOKEN_LIFETIME_HOURS = config.TOKEN_LIFETIME_HOURS

# ডেভেলপার ডিটেইলস ফিক্সড — কোনো কনফিগ অপশন থেকে বদলানো যাবে না।
DEVELOPER_NAME = "MD Roman Ahmad"
TELEGRAM_USERNAME = "@MD_Roman_Ahmad"
TELEGRAM_URL = "https://t.me/MD_Roman_Ahmad"
CHANNEL_URL = "https://t.me/+mkj2Sb0dpqFhYzA1"
CREDIT_TEXT = (
    f"Developed by {DEVELOPER_NAME} | "
    f"Tg {TELEGRAM_USERNAME} | Channel: {CHANNEL_URL}"
)

LIKE_HEADERS = {
    "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
    "Accept": "*/*",
    "Accept-Encoding": "deflate, gzip",
    "X-GA-SV": "1789556611",
    "X-GA": "v1 1",
    "ReleaseVersion": "OB55",
    "Content-Type": "application/x-www-form-urlencoded",
    "X-Unity-Version": "2018.4.12f1",
}

_TOKEN_CACHE = {}
_TOKEN_LOCK = threading.RLock()
_CACHE_LOADED = False
_ACCOUNT_CACHE = {}
_ACCOUNT_LOCK = threading.RLock()
_LIKED = {}
_LIKED_LOCK = threading.RLock()


def normalize_region(region):
    return REGION_ALIASES.get(str(region or "").strip().upper(), "BD")


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _parse_dt(value):
    try:
        dt = datetime.fromisoformat(str(value))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _read_varint(data, index):
    value = 0
    shift = 0
    while index < len(data):
        byte = data[index]
        index += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, index
        shift += 7
    return value, index


def _proto_fields(data):
    """প্রোটোবাফ রেসপন্স থেকে ফিল্ড নম্বর ও ভ্যালু পড়ার ছোট হেল্পার।"""
    fields = []
    index = 0
    while index < len(data):
        try:
            key, index = _read_varint(data, index)
            number, wire = key >> 3, key & 7
            if wire == 0:
                value, index = _read_varint(data, index)
            elif wire == 2:
                length, index = _read_varint(data, index)
                value = data[index:index + length]
                index += length
            elif wire == 1:
                value = data[index:index + 8]
                index += 8
            elif wire == 5:
                value = data[index:index + 4]
                index += 4
            else:
                break
            fields.append((number, value))
        except Exception:
            break
    return fields


def _cache_key(region, uid):
    return f"{region}:{uid}"


def _cache_file(region):
    """প্রতি রিজিয়নের জন্য আলাদা ফাইল, যেমন: jwt_bd.json"""
    return os.path.join(
        DATA_DIR, f"jwt_{normalize_region(region).lower()}.json"
    )


def _read_cache_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _load_cache():
    global _CACHE_LOADED
    with _TOKEN_LOCK:
        if _CACHE_LOADED:
            return
        _CACHE_LOADED = True
        migrated = False

        # নতুন ফরম্যাট: jwt_bd.json, jwt_ind.json ...
        for path in glob.glob(os.path.join(DATA_DIR, "jwt_*.json")):
            name = os.path.basename(path)
            region = normalize_region(name[4:-5])
            data = _read_cache_file(path) or {}
            tokens = data.get("tokens") if isinstance(data, dict) else None
            if not isinstance(tokens, dict):
                tokens = data if isinstance(data, dict) else {}
            for uid, item in tokens.items():
                if isinstance(item, dict) and item.get("token"):
                    _TOKEN_CACHE[_cache_key(region, uid)] = item

        # পুরোনো token_cache.json থাকলে একবার পড়ে নতুন ফাইলে সরিয়ে নেওয়া হয়।
        if os.path.exists(LEGACY_TOKEN_CACHE_FILE):
            data = _read_cache_file(LEGACY_TOKEN_CACHE_FILE) or {}
            if isinstance(data, dict):
                for key, item in data.items():
                    if not isinstance(item, dict) or not item.get("token"):
                        continue
                    region, _, uid = str(key).partition(":")
                    if region and uid:
                        _TOKEN_CACHE[_cache_key(region, uid)] = item
                        migrated = True
            try:
                os.remove(LEGACY_TOKEN_CACHE_FILE)
            except OSError:
                pass

        if migrated:
            _save_cache()


def _save_cache():
    """সব টোকেন রিজিয়ন অনুযায়ী jwt_<region>.json ফাইলে সুন্দরভাবে সেভ করে।"""
    with _TOKEN_LOCK:
        data = dict(_TOKEN_CACHE)

    grouped = {}
    for key, item in data.items():
        region, _, uid = str(key).partition(":")
        if not region or not uid or not isinstance(item, dict):
            continue
        grouped.setdefault(normalize_region(region), {})[uid] = item

    os.makedirs(DATA_DIR, exist_ok=True)
    for region, tokens in grouped.items():
        path = _cache_file(region)
        payload = {
            "region": region,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "total": len(tokens),
            "tokens": dict(sorted(tokens.items())),
        }
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass


def token_is_valid(region, uid, min_validity=0):
    """
    টোকেন শুধু তখনই বৈধ, যখন জেনারেট হওয়ার পর ৭ ঘণ্টা পার হয়নি
    এবং JWT-এর নিজের মেয়াদও শেষ হয়নি।
    """
    _load_cache()
    with _TOKEN_LOCK:
        item = _TOKEN_CACHE.get(_cache_key(region, uid))
        if not item:
            return False

        now = datetime.now(timezone.utc)
        exp = _parse_dt(item.get("expires_at"))
        if not exp:
            return False

        generated = _parse_dt(item.get("generated_at"))
        if generated:
            lifetime_end = generated + timedelta(hours=TOKEN_LIFETIME_HOURS)
            if lifetime_end < exp:
                exp = lifetime_end

        return (exp - now).total_seconds() > min_validity


def get_token(region, uid):
    _load_cache()
    with _TOKEN_LOCK:
        item = _TOKEN_CACHE.get(_cache_key(region, uid))
        return item.get("token") if item else None


def get_login_url(region, uid):
    _load_cache()
    with _TOKEN_LOCK:
        item = _TOKEN_CACHE.get(_cache_key(region, uid)) or {}
    login_url = str(item.get("login_url") or "").strip()
    if login_url.startswith("http"):
        return login_url.rstrip("/")
    return URLS.get(region, URLS["BD"]).rstrip("/")


def _store_token(region, uid, info):
    with _TOKEN_LOCK:
        _TOKEN_CACHE[_cache_key(region, uid)] = info


def _account_file(region):
    name = REGION_ACCOUNT_FILE.get(region)
    if not name:
        return None
    jpath = os.path.join(ACCOUNT_DIR, name.rsplit(".", 1)[0] + ".json")
    if os.path.exists(jpath):
        return jpath
    path = os.path.join(ACCOUNT_DIR, name)
    if os.path.exists(path):
        return path
    fallback = os.path.join(ACCOUNT_DIR, "account_bd.txt")
    if os.path.exists(fallback):
        return fallback
    fallback = os.path.join(BASE_DIR, "account_bd.txt")
    return fallback if os.path.exists(fallback) else path


def load_accounts(region):
    region = normalize_region(region)
    path = _account_file(region)
    if not path or not os.path.exists(path):
        return []
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return []
    key = (path, mtime)
    with _ACCOUNT_LOCK:
        if key in _ACCOUNT_CACHE:
            return list(_ACCOUNT_CACHE[key])

    accounts = []
    seen = set()
    if path.endswith(".json"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data:
                uid = str(item.get("uid", "")).strip()
                password = str(item.get("password", "")).strip()
                if not uid.isdigit() or not password or uid in seen:
                    continue
                seen.add(uid)
                accounts.append({"uid": uid, "password": password})
        except Exception:
            return []
        with _ACCOUNT_LOCK:
            _ACCOUNT_CACHE[key] = accounts
        return list(accounts)
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or ":" not in line:
                    continue
                uid, password = line.split(":", 1)
                uid = uid.strip()
                password = password.strip()
                if not uid.isdigit() or not password or uid in seen:
                    continue
                seen.add(uid)
                accounts.append({"uid": uid, "password": password})
    except Exception:
        return []

    with _ACCOUNT_LOCK:
        _ACCOUNT_CACHE[key] = accounts
    return list(accounts)


def total_accounts():
    return len(load_accounts("BD"))


def _valid_accounts(region, accounts):
    return [a for a in accounts if token_is_valid(region, a["uid"])]


def _enrich_account_details(region, info):
    """JWT-এর এনকোডেড nickname-এর বদলে আসল গেম নিকনেম ও লেভেল বসায়।"""
    try:
        profile = get_profile(
            info.get("account_id") or info.get("uid"),
            region,
            info.get("token"),
            info.get("login_url"),
        )
    except Exception:
        profile = None

    nickname = str(info.get("nickname") or "")
    level = 0
    if profile:
        name = str(profile.get("name") or "").strip()
        if name and name != "Unknown":
            nickname = name
        level = int(profile.get("level") or 0)

    ordered = {
        "nickname": nickname,
        "account_id": info.get("account_id") or "",
        "region": info.get("region") or region,
        "uid": info.get("uid") or "",
        "password": info.get("password") or "",
    }
    if level > 0:
        ordered["level"] = level
    ordered.update({
        "login_url": info.get("login_url"),
        "token": info.get("token"),
        "generated_at": info.get("generated_at"),
        "expires_at": info.get("expires_at"),
    })

    info.clear()
    info.update(ordered)
    return info


def _generate_account(region, acc):
    try:
        info, err = generate_jwt(acc["uid"], acc["password"], region)
    except Exception as exc:
        return None, str(exc)
    if info:
        _enrich_account_details(region, info)
    return info, err


async def ensure_tokens(region, accounts, need=1, force=False):
    region = normalize_region(region)
    _load_cache()
    valid = _valid_accounts(region, accounts)
    if force:
        valid = []
    missing = max(0, int(need) - len(valid))
    if missing <= 0:
        return valid

    pending = [a for a in accounts if force or not token_is_valid(region, a["uid"])]
    if not pending:
        return valid

    target = min(len(pending), max(missing, int(missing * 1.1) + 5))
    batch = pending[:target]
    print(f"[JWT] {region}: generating {len(batch)} token(s)...", flush=True)
    sem = asyncio.Semaphore(JWT_CONCURRENCY)
    connector = aiohttp.TCPConnector(limit=JWT_CONCURRENCY * 2)
    timeout = aiohttp.ClientTimeout(total=45)

    async def one(acc):
        async with sem:
            info, err = await asyncio.to_thread(_generate_account, region, acc)
            if info:
                _store_token(region, acc["uid"], info)
                return acc
            return None

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as _session:
        await asyncio.gather(*[one(a) for a in batch], return_exceptions=True)

    _save_cache()
    valid = _valid_accounts(region, accounts)
    print(f"[JWT] {region}: {len(valid)} valid token(s) available.", flush=True)
    return valid


def _liked_key(region, target_uid):
    return f"{_today()}:{region}:{target_uid}"


def _liked_set(region, target_uid):
    key = _liked_key(region, target_uid)
    with _LIKED_LOCK:
        return _LIKED.setdefault(key, set())


def _mark_liked(region, target_uid, uid):
    key = _liked_key(region, target_uid)
    with _LIKED_LOCK:
        _LIKED.setdefault(key, set()).add(str(uid))


def _clean_liked_cache():
    today = _today()
    with _LIKED_LOCK:
        for key in [k for k in _LIKED if not k.startswith(today + ":")]:
            _LIKED.pop(key, None)


async def prepare_accounts(region, accounts, count, target_uid):
    region = normalize_region(region)
    _clean_liked_cache()
    count = max(1, int(count))
    used = _liked_set(region, target_uid)

    fresh_valid = [
        a for a in _valid_accounts(region, accounts)
        if str(a["uid"]) not in used
    ]
    if len(fresh_valid) >= count:
        random.shuffle(fresh_valid)
        return fresh_valid[:count]

    needed = count - len(fresh_valid)
    candidates = [
        a for a in accounts
        if str(a["uid"]) not in used and not token_is_valid(region, a["uid"])
    ]
    if candidates and needed > 0:
        await ensure_tokens(region, candidates, needed)
        fresh_valid = [
            a for a in _valid_accounts(region, accounts)
            if str(a["uid"]) not in used
        ]

    random.shuffle(fresh_valid)
    return fresh_valid[:count]


def encrypt_message(plaintext):
    cipher = AES.new(b"Yg&tc%DEuh6%Zc^8", AES.MODE_CBC, b"6oyZDr22E3ychjM%")
    return binascii.hexlify(cipher.encrypt(pad(plaintext, AES.block_size))).decode("utf-8")


def _uid_packet(uid):
    msg = uid_generator_pb2.uid_generator()
    msg.krishna_ = int(uid)
    msg.teamXdarks = 1
    return encrypt_message(msg.SerializeToString())


def _like_packet(uid, region):
    msg = like_pb2.like()
    msg.uid = int(uid)
    msg.region = region
    return encrypt_message(msg.SerializeToString())


def get_profile(uid, region, token, base_url=None):
    region = normalize_region(region)
    try:
        enc_uid = _uid_packet(uid)
        if not enc_uid:
            return None
        headers = LIKE_HEADERS.copy()
        headers["Authorization"] = f"Bearer {token}"
        base = (base_url or URLS.get(region, URLS["BD"])).rstrip("/")
        url = f"{base}/GetPlayerPersonalShow"
        res = requests.post(
            url,
            data=bytes.fromhex(enc_uid),
            headers=headers,
            verify=False,
            timeout=12,
        )
        if res.status_code != 200 or not res.content:
            return None
        info = like_count_pb2.Info()
        info.ParseFromString(res.content)
        if not info.HasField("AccountInfo"):
            return None
        account = info.AccountInfo
        raw = dict(_proto_fields(account.SerializeToString()))
        return {
            "name": str(account.PlayerNickname or "Unknown"),
            "level": int(raw.get(6, 0) or 0),
            "likes": int(account.Likes or 0),
            "uid": int(account.UID or uid),
        }
    except Exception:
        return None


def find_profile(uid, region, accounts):
    for acc in accounts:
        token = get_token(region, acc["uid"])
        if not token:
            continue
        profile = get_profile(uid, region, token, get_login_url(region, acc["uid"]))
        if profile is not None:
            return profile, acc
    return None, None


async def _send_like(session, payload, token, base_url):
    try:
        headers = LIKE_HEADERS.copy()
        headers["Authorization"] = f"Bearer {token}"
        url = f"{base_url.rstrip('/')}/LikeProfile"
        async with session.post(
            url, data=bytes.fromhex(payload), headers=headers, timeout=15
        ) as res:
            return res.status
    except Exception:
        return 500


async def broadcast_likes(uid, region, accounts):
    region = normalize_region(region)
    payload = _like_packet(uid, region)
    sem = asyncio.Semaphore(LIKE_CONCURRENCY)
    connector = aiohttp.TCPConnector(limit=LIKE_CONCURRENCY * 2)
    timeout = aiohttp.ClientTimeout(total=25)

    async def one(acc):
        async with sem:
            token = get_token(region, acc["uid"])
            if not token:
                return 401
            base = get_login_url(region, acc["uid"])
            status = await _send_like(_session, payload, token, base)
            if status == 200:
                _mark_liked(region, uid, acc["uid"])
            return status

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as _session:
        results = await asyncio.gather(*[one(a) for a in accounts], return_exceptions=True)

    ok = sum(1 for r in results if r == 200)
    return {"success": ok, "failed": len(results) - ok}


def _read_profile_with_any(uid, region, accounts):
    profile, acc = find_profile(uid, region, accounts)
    if profile is None:
        return None, None
    return profile, get_token(region, acc["uid"])


def process_like_system(uid, like_count, region="BD"):
    region = normalize_region(region)
    try:
        uid = str(uid).strip()
        like_count = int(like_count)
    except Exception:
        return {"status": "error", "message": "UID অথবা লাইক সংখ্যা সঠিক নয়।"}

    if not uid.isdigit() or len(uid) < 6:
        return {"status": "error", "message": "সঠিক UID দিন।"}
    if like_count <= 0:
        return {"status": "error", "message": "লাইক সংখ্যা ১ বা তার বেশি হতে হবে।"}
    like_count = min(like_count, 2000)

    accounts = load_accounts(region)
    if not accounts:
        return {
            "status": "error",
            "message": f"{region} সার্ভারের জন্য কোনো একাউন্ট পাওয়া যায়নি।",
        }

    try:
        valid_for_read = asyncio.run(ensure_tokens(region, accounts, 1))
        if not valid_for_read:
            return {
                "status": "error",
                "message": "JWT টোকেন তৈরি করা যায়নি। একাউন্ট ফাইল চেক করুন।",
            }

        profile_before, working_token = _read_profile_with_any(uid, region, valid_for_read)
        if not profile_before:
            return {
                "status": "error",
                "message": "গেম সার্ভার থেকে ডাটা পাওয়া যায়নি। UID এবং সার্ভার সঠিক কিনা চেক করুন।",
            }

        player_name = profile_before["name"]
        before_likes = profile_before["likes"]

        for attempt in range(2):
            targets = asyncio.run(prepare_accounts(region, accounts, like_count, uid))
            if not targets:
                if attempt == 0:
                    time.sleep(5)
                    continue
                return {
                    "status": "failed",
                    "player_name": player_name,
                    "uid": uid,
                    "before_like": before_likes,
                    "after_like": before_likes,
                    "likes_given": 0,
                    "message": "কোনো ফ্রেশ একাউন্ট পাওয়া যায়নি অথবা লাইক লিমিট শেষ।",
                    "credit": CREDIT_TEXT,
                }

            asyncio.run(broadcast_likes(uid, region, targets))
            time.sleep(2)

            after_profile, after_token = _read_profile_with_any(uid, region, valid_for_read)
            after_likes = after_profile["likes"] if after_profile else before_likes
            likes_given = max(0, after_likes - before_likes)

            if likes_given > 0:
                database.bump_likes(likes_given)
                return {
                    "status": "success",
                    "player_name": player_name,
                    "uid": uid,
                    "before_like": before_likes,
                    "after_like": after_likes,
                    "likes_given": likes_given,
                    "message": f"Success: {likes_given} Likes sent.",
                    "credit": CREDIT_TEXT,
                }

            if attempt == 0:
                time.sleep(8)
                valid_for_read = _valid_accounts(region, accounts) or valid_for_read
            else:
                return {
                    "status": "failed",
                    "player_name": player_name,
                    "uid": uid,
                    "before_like": before_likes,
                    "after_like": after_likes,
                    "likes_given": 0,
                    "message": "লাইক লিমিট শেষ বা রিকোয়েস্ট ফেইল।",
                    "credit": CREDIT_TEXT,
                }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
