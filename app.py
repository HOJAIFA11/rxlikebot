# ============================================================
#  FF Like Pro
#  Developed by MD Roman Ahmad
#  Telegram: @MD_Roman_Ahmad
#  Channel: https://t.me/+mkj2Sb0dpqFhYzA1
# ============================================================

import os
import threading
import time
from datetime import datetime, timedelta
from functools import wraps
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

import config
import database
import like_engine

# ডেভেলপার ডিটেইলস ফিক্সড — কোনো কনফিগ অপশন থেকে বদলানো যাবে না।
SITE_NAME = "FF Like Pro"
DEVELOPER_NAME = "MD Roman Ahmad"
TELEGRAM_USERNAME = "@MD_Roman_Ahmad"
TG_LINK = "https://t.me/MD_Roman_Ahmad"
CHANNEL_LINK = "https://t.me/+mkj2Sb0dpqFhYzA1"
CREDIT_TEXT = (
    f"Developed by {DEVELOPER_NAME} | "
    f"Tg {TELEGRAM_USERNAME} | Channel: {CHANNEL_LINK}"
)

app = Flask(__name__, template_folder="templates")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)

try:
    database.init_db()
except Exception:
    pass

app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    try:
        app.secret_key = database.get_secret_key()
    except Exception:
        app.secret_key = "ff-like-pro-fallback-secret"

try:
    database.set_total_accounts(like_engine.total_accounts())
except Exception:
    pass


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        return fn(*args, **kwargs)

    return wrapper


def _credit_result(result):
    if isinstance(result, dict) and "credit" not in result:
        result["credit"] = CREDIT_TEXT
    return result


def _brand_context():
    """সব টেমপ্লেটে ডেভেলপার ডিটেইলস ও ব্র্যান্ডিং পাঠানোর জন্য।"""
    return {
        "site_name": SITE_NAME,
        "credit": CREDIT_TEXT,
        "tg_link": TG_LINK,
        "channel_link": CHANNEL_LINK,
        "developer_name": DEVELOPER_NAME,
        "telegram_username": TELEGRAM_USERNAME,
    }


@app.after_request
def add_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return response


@app.route("/")
def home():
    return render_template("index.html", **_brand_context())


@app.route("/admin")
def fake_admin():
    return render_template("fake_admin.html", **_brand_context())


@app.route("/admin200")
def admin_login():
    if session.get("admin"):
        return redirect(url_for("dashboard"))
    return render_template("admin_login.html", **_brand_context())


@app.route("/dashboard")
def dashboard():
    if not session.get("admin"):
        return redirect(url_for("admin_login"))
    return render_template("dashboard.html", **_brand_context())


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or request.form or {}
    email = str(data.get("email", "")).strip()
    password = str(data.get("password", ""))
    if not email or not password:
        return jsonify({"status": "error", "message": "ইমেইল এবং পাসওয়ার্ড দিন।"}), 400
    if not database.verify_admin(email, password):
        return jsonify({"status": "error", "message": "ইমেইল বা পাসওয়ার্ড ভুল হয়েছে!"}), 401
    session.permanent = True
    session["admin"] = True
    session["email"] = email
    return jsonify({"status": "success", "redirect": url_for("dashboard")})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"status": "success"})


@app.route("/api/session")
def api_session():
    return jsonify({"authenticated": bool(session.get("admin"))})


@app.route("/api/stats")
@admin_required
def api_stats():
    try:
        database.set_total_accounts(like_engine.total_accounts())
    except Exception:
        pass
    return jsonify(database.get_stats())


@app.route("/api/auto_likes", methods=["GET"])
@admin_required
def api_auto_likes():
    return jsonify(database.list_auto_likes())


@app.route("/api/auto_likes", methods=["POST"])
@admin_required
def api_add_auto_like():
    data = request.get_json(silent=True) or request.form or {}
    try:
        uid = str(data.get("uid", "")).strip()
        daily = int(data.get("daily_likes"))
        days = int(data.get("days"))
    except Exception:
        return jsonify({"status": "error", "message": "সব ঘর সঠিকভাবে পূরণ করুন।"}), 400
    if not uid.isdigit() or daily <= 0 or days <= 0:
        return jsonify({"status": "error", "message": "UID / লাইক / দিন সঠিক নয়।"}), 400
    key = database.add_auto_like(uid, daily, days)
    return jsonify({"status": "success", "key": key})


@app.route("/api/auto_likes/<key>", methods=["DELETE"])
@admin_required
def api_delete_auto_like(key):
    ok = database.delete_auto_like(key)
    return jsonify({"status": "success" if ok else "error"})


@app.route("/api/api_keys", methods=["GET"])
@admin_required
def api_api_keys():
    return jsonify(database.list_api_keys())


@app.route("/api/api_keys", methods=["POST"])
@admin_required
def api_add_api_key():
    data = request.get_json(silent=True) or request.form or {}
    try:
        name = str(data.get("name", "")).strip()
        limit = int(data.get("limit"))
        likes_per_req = int(data.get("likes_per_req"))
    except Exception:
        return jsonify({"status": "error", "message": "সব ঘর সঠিকভাবে পূরণ করুন।"}), 400
    if not name or limit <= 0 or likes_per_req <= 0:
        return jsonify({"status": "error", "message": "নাম / লিমিট / লাইক সঠিক নয়।"}), 400
    key = database.add_api_key(name, limit, likes_per_req)
    return jsonify({"status": "success", "key": key})


@app.route("/api/api_keys/<key>", methods=["DELETE"])
@admin_required
def api_delete_api_key(key):
    ok = database.delete_api_key(key)
    return jsonify({"status": "success" if ok else "error"})


@app.route("/api/admin/send_instant")
@admin_required
def api_admin_send_instant():
    uid = request.args.get("uid")
    count = request.args.get("count")
    server = request.args.get("server_name", "BD")
    if not uid or not count:
        return jsonify({"status": "error", "message": "Data Missing"}), 400
    result = like_engine.process_like_system(uid, count, region=server)
    return jsonify(_credit_result(result))


@app.route("/like")
def api_user_like():
    api_key = request.args.get("key")
    uid = request.args.get("uid")
    server = request.args.get("server_name", "BD")

    if not api_key or not uid:
        return jsonify({
            "status": "error",
            "message": "Missing key or uid parameter",
            "credit": CREDIT_TEXT,
        }), 400

    api_data = database.get_api_key(api_key)
    if not api_data:
        return jsonify({
            "status": "error",
            "message": "Invalid API Key",
            "credit": CREDIT_TEXT,
        }), 401

    used = int(api_data.get("used_requests", 0))
    limit = int(api_data.get("limit", 0))
    if used >= limit:
        return jsonify({
            "status": "error",
            "message": "API Limit Reached",
            "credit": CREDIT_TEXT,
        }), 403

    likes_to_send = int(api_data.get("likes_per_req", 10))
    result = like_engine.process_like_system(uid, likes_to_send, region=server)
    if result.get("status") == "success" and result.get("likes_given", 0) > 0:
        database.increment_api_key_usage(api_key)
    return jsonify(_credit_result(result))


@app.route("/ping")
def keep_alive():
    return jsonify({"status": "alive", "time": datetime.now().isoformat(timespec="seconds")})


def _run_auto_likes(now):
    items = database.list_auto_likes()
    for key, item in list(items.items()):
        if int(item.get("days_left", 0)) <= 0:
            continue
        result = like_engine.process_like_system(
            item.get("uid"), item.get("daily_likes", 10), region="BD"
        )
        if result.get("status") == "success" and result.get("likes_given", 0) > 0:
            new_days = int(item.get("days_left", 0)) - 1
            new_total = int(item.get("total_given", 0)) + int(result["likes_given"])
            status_msg = f"Success (+{result['likes_given']}) at {now.strftime('%I:%M %p')}"
            if new_days <= 0:
                database.delete_auto_like(key)
            else:
                database.update_auto_like(
                    key,
                    days_left=new_days,
                    total_given=new_total,
                    last_response=status_msg,
                )
        else:
            database.update_auto_like(key, last_response="Failed (0 Likes)")
        time.sleep(40)


def auto_like_scheduler():
    """
    শুধু অটো-লাইক শিডিউল চালায়।
    JWT কখনোই ব্যাকগ্রাউন্ডে অটোমেটিক জেনারেট হয় না —
    শুধু লাইক রিকোয়েস্ট এলে like_engine টোকেন তৈরি/ব্যবহার করে।
    """
    tz = ZoneInfo("Asia/Dhaka")

    while True:
        try:
            now = datetime.now(tz)
            date_str = now.strftime("%Y-%m-%d")
            last_run = database.get_meta("last_auto_run")
            if now.hour >= 5 and last_run != date_str:
                database.set_meta("last_auto_run", date_str)
                _run_auto_likes(now)
        except Exception as exc:
            app.logger.warning("scheduler: %s", exc)
        time.sleep(30)


_scheduler_lock = threading.Lock()
_scheduler_started = False


def start_scheduler():
    global _scheduler_started
    if os.environ.get("DISABLE_SCHEDULER") == "1":
        return
    with _scheduler_lock:
        if _scheduler_started:
            return
        _scheduler_started = True
    threading.Thread(target=auto_like_scheduler, daemon=True).start()


start_scheduler()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
