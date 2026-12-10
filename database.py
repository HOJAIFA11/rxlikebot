# ============================================================
#  FF Like Pro
#  Developed by MD Roman Ahmad
#  Telegram: @MD_Roman_Ahmad
#  Channel: https://t.me/+mkj2Sb0dpqFhYzA1
# ============================================================
#  database.py - লোকাল JSON ডাটাবেস
#  Firebase বা অন্য কোনো বাইরের ডাটাবেস ব্যবহার করা হয় না।
#  সব ডাটা থাকে db.json ফাইলে (DATA_DIR অনুযায়ী)।
# ============================================================

import copy
import json
import os
import secrets
import tempfile
import threading
from datetime import datetime, timedelta

import config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
DB_PATH = os.path.join(DATA_DIR, "db.json")

_LOCK = threading.RLock()
_DB = None


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _default_db():
    """db.json একদম নতুন হলে এই ডিফল্ট ডাটা তৈরি হবে।"""
    return {
        # অ্যাডমিন এখন প্লেইন টেক্সটে থাকে, যাতে যেকোনো সময় সহজে বদলানো যায়।
        "admin": {
            "email": os.environ.get("ADMIN_EMAIL", config.DEFAULT_ADMIN_EMAIL),
            "password": os.environ.get("ADMIN_PASSWORD", config.DEFAULT_ADMIN_PASSWORD),
        },
        "stats": {
            "total_likes": 0,
            "today_likes": 0,
            "today_date": datetime.now().strftime("%Y-%m-%d"),
            "daily": {},
            "total_accounts": 0,
        },
        "auto_likes": {},
        "api_keys": {},
        "meta": {
            "created_at": _now_iso(),
            "secret_key": secrets.token_hex(32),
        },
    }


def _merge_defaults(db):
    """পুরোনো db.json-এ কোনো ফিল্ড না থাকলে সেটা যোগ করে।"""
    base = _default_db()
    for key in ("admin", "stats", "auto_likes", "api_keys", "meta"):
        if key not in db or not isinstance(db[key], dict):
            db[key] = base[key]

    for key, value in base["stats"].items():
        db["stats"].setdefault(key, value)
    for key, value in base["meta"].items():
        db["meta"].setdefault(key, value)

    admin = db["admin"]
    if not admin.get("email"):
        admin["email"] = base["admin"]["email"]
    if not admin.get("password"):
        admin["password"] = base["admin"]["password"]

    # পুরোনো হ্যাশড অ্যাডমিন ডাটা থাকলে সরিয়ে ফেলা হয়।
    admin.pop("salt", None)
    admin.pop("password_hash", None)

    # Environment variable দিলে সেটাই সবচেয়ে বেশি প্রাধান্য পাবে।
    env_email = os.environ.get("ADMIN_EMAIL")
    env_pass = os.environ.get("ADMIN_PASSWORD")
    if env_email:
        admin["email"] = env_email
    if env_pass:
        admin["password"] = env_pass

    return db


def _read_file():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(DB_PATH):
        return _default_db()
    try:
        with open(DB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _default_db()
        return _merge_defaults(data)
    except Exception:
        return _default_db()


def _write_file(db):
    """আগে temp ফাইলে লিখে পরে atomically rename করা হয়।"""
    os.makedirs(DATA_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".db-", suffix=".json", dir=DATA_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(db, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DB_PATH)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def init_db():
    global _DB
    with _LOCK:
        _DB = _read_file()
        _write_file(_DB)
    return _DB


def get_db():
    global _DB
    with _LOCK:
        if _DB is None:
            _DB = _read_file()
        return _DB


def save_db(db=None):
    with _LOCK:
        global _DB
        if db is not None:
            _DB = db
        if _DB is not None:
            _write_file(_DB)
    return _DB


def get_secret_key():
    db = get_db()
    key = db.get("meta", {}).get("secret_key")
    if not key:
        key = secrets.token_hex(32)
        db.setdefault("meta", {})["secret_key"] = key
        save_db(db)
    return key


def verify_admin(email, password):
    """db.json-এ থাকা প্লেইন ইমেইল/পাসওয়ার্ডের সাথে মিলিয়ে দেখা হয়।"""
    admin = get_db().get("admin", {})
    if str(email).strip().lower() != str(admin.get("email", "")).strip().lower():
        return False
    return str(password) == str(admin.get("password", ""))


def _refresh_today(stats):
    today = datetime.now().strftime("%Y-%m-%d")
    if stats.get("today_date") != today:
        stats["today_date"] = today
        stats["today_likes"] = 0
        return True
    return False


def get_meta(key, default=None):
    with _LOCK:
        return get_db().get("meta", {}).get(key, default)


def set_meta(key, value):
    db = get_db()
    with _LOCK:
        db.setdefault("meta", {})[key] = value
        save_db(db)


def get_stats():
    db = get_db()
    with _LOCK:
        stats = db.setdefault("stats", {})
        changed = _refresh_today(stats)

        daily = stats.get("daily") or {}
        cutoff = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        last_30 = sum(int(v) for k, v in daily.items() if k >= cutoff)

        if stats.get("last_30_days") != last_30:
            stats["last_30_days"] = last_30
            changed = True

        auto_active = sum(
            1 for item in (db.get("auto_likes") or {}).values()
            if int(item.get("days_left", 0)) > 0
        )
        api_active = len(db.get("api_keys") or {})

        result = {
            "total_likes": int(stats.get("total_likes", 0)),
            "total_accounts": int(stats.get("total_accounts", 0)),
            "last_30_days": int(stats.get("last_30_days", 0)),
            "today_likes": int(stats.get("today_likes", 0)),
            "auto_active": auto_active,
            "api_active": api_active,
        }
        if changed:
            save_db(db)
        return result


def bump_likes(count):
    """সফলভাবে লাইক পাঠানোর পর স্ট্যাটস বাড়ানো হয়।"""
    if count <= 0:
        return
    db = get_db()
    with _LOCK:
        stats = db.setdefault("stats", {})
        _refresh_today(stats)
        today = stats["today_date"]

        daily = stats.setdefault("daily", {})
        stats["total_likes"] = int(stats.get("total_likes", 0)) + int(count)
        stats["today_likes"] = int(stats.get("today_likes", 0)) + int(count)
        daily[today] = int(daily.get(today, 0)) + int(count)

        cutoff = (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d")
        for key in [k for k in daily if k < cutoff]:
            daily.pop(key, None)

        save_db(db)


def set_total_accounts(count):
    db = get_db()
    with _LOCK:
        stats = db.setdefault("stats", {})
        count = int(count)
        if int(stats.get("total_accounts", -1)) != count:
            stats["total_accounts"] = count
            save_db(db)


# ---------------- Auto Like ----------------

def list_auto_likes():
    with _LOCK:
        return copy.deepcopy(get_db().get("auto_likes") or {})


def add_auto_like(uid, daily_likes, days):
    db = get_db()
    key = secrets.token_hex(6)
    with _LOCK:
        db.setdefault("auto_likes", {})[key] = {
            "uid": str(uid),
            "daily_likes": int(daily_likes),
            "total_days": int(days),
            "days_left": int(days),
            "total_given": 0,
            "last_response": "Just Created",
            "created_at": _now_iso(),
        }
        save_db(db)
    return key


def update_auto_like(key, **fields):
    db = get_db()
    with _LOCK:
        item = (db.get("auto_likes") or {}).get(key)
        if not item:
            return False
        item.update(fields)
        save_db(db)
        return True


def delete_auto_like(key):
    db = get_db()
    with _LOCK:
        if key in (db.get("auto_likes") or {}):
            del db["auto_likes"][key]
            save_db(db)
            return True
        return False


# ---------------- API Key ----------------

def list_api_keys():
    with _LOCK:
        return copy.deepcopy(get_db().get("api_keys") or {})


def get_api_key(key):
    with _LOCK:
        item = (get_db().get("api_keys") or {}).get(key)
        return copy.deepcopy(item) if item else None


def add_api_key(name, limit, likes_per_req):
    db = get_db()
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    with _LOCK:
        keys = db.setdefault("api_keys", {})
        while True:
            key = "RX" + "".join(secrets.choice(alphabet) for _ in range(4))
            if key not in keys:
                break
        keys[key] = {
            "name": name,
            "limit": int(limit),
            "likes_per_req": int(likes_per_req),
            "used_requests": 0,
            "created_at": _now_iso(),
        }
        save_db(db)
    return key


def increment_api_key_usage(key):
    db = get_db()
    with _LOCK:
        item = (db.get("api_keys") or {}).get(key)
        if not item:
            return False
        item["used_requests"] = int(item.get("used_requests", 0)) + 1
        save_db(db)
        return True


def delete_api_key(key):
    db = get_db()
    with _LOCK:
        if key in (db.get("api_keys") or {}):
            del db["api_keys"][key]
            save_db(db)
            return True
        return False
