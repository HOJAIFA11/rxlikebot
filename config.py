# ============================================================
#  FF Like Pro - সব অপারেশনাল কনফিগারেশন এক জায়গায়
#  Developed by MD Roman Ahmad
#  Telegram: @MD_Roman_Ahmad
#  Channel: https://t.me/+mkj2Sb0dpqFhYzA1
#
#  ডেভেলপার ডিটেইলস এখানে বদলানোর কোনো অপশন নেই।
#  এখানে শুধু সার্ভার, JWT, অ্যাডমিন ও পারফরম্যান্স সেটিংস আছে।
# ============================================================

# ---------------- ডিফল্ট অ্যাডমিন ----------------
# db.json তৈরি হওয়ার সময় এই ইমেইল/পাসওয়ার্ড সেভ হবে।
# পরে db.json থেকে সরাসরি বদলাতে পারবেন, অথবা env দিয়ে ওভাররাইড করতে পারবেন।
DEFAULT_ADMIN_EMAIL = "admin@gmail.com"
DEFAULT_ADMIN_PASSWORD = "roman@pass"

# ---------------- JWT / Token ----------------
# একটি টোকেন জেনারেট হওয়ার পর ঠিক কত ঘণ্টা ব্যবহারযোগ্য থাকবে।
TOKEN_LIFETIME_HOURS = 7

# একসাথে কতগুলো টোকেন/লাইক রিকোয়েস্ট পাঠানো হবে।
JWT_CONCURRENCY = 30
LIKE_CONCURRENCY = 50

# ---------------- Free Fire / Garena ----------------
FF_VERSION = "OB55"
MAJOR_LOGIN_HOST = "loginbp.ppmainecoonghj.com"
MAJOR_LOGIN_PATH = "/MajorLogin"

# Garena guest OAuth URL। প্রথমটা ব্লক হলে দ্বিতীয়টা ফলব্যাক হিসেবে ব্যবহার হবে।
GUEST_URLS = [
    "https://100067.connect.garena.com/api/v2/oauth/guest/token:grant",
    "https://connect.garena.com/api/v2/oauth/guest/token:grant",
]

DEFAULT_REGION = "BD"
DEFAULT_LANG = "bn"

# ---------------- সার্ভার URL ----------------
# Free Fire আপডেট হলে শুধু এই URL গুলো বদলাতে হবে।
URLS = {
    "IND": "https://client.ind.freefiremobile.com",
    "BR": "https://client.us.freefiremobile.com",
    "US": "https://client.us.freefiremobile.com",
    "SAC": "https://client.us.freefiremobile.com",
    "NA": "https://client.us.freefiremobile.com",
    "BD": "https://clientbp.ppmainecoonghj.com",
    "RU": "https://client.ru.freefiremobile.com",
}

REGION_ALIASES = {
    "BD": "BD",
    "IND": "IND",
    "IN": "IND",
    "BR": "BR",
    "US": "US",
    "SAC": "SAC",
    "NA": "NA",
    "RU": "RU",
}

# কোন রিজিয়নের জন্য কোন একাউন্ট ফাইল পড়বে।
REGION_ACCOUNT_FILE = {
    "BD": "account_bd.txt",
    "IND": "account_ind.txt",
    "BR": "account_br.txt",
    "US": "account_br.txt",
    "SAC": "account_br.txt",
    "NA": "account_br.txt",
    "RU": "account_ru.txt",
}
