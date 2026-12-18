# language: Python, file: app.py, target: Vercel / local
# Parivahan VAHAN public search page ko scrape karta hai. CAPTCHA bypass nahi hai —
# CAPTCHA aane par upstream_error return karega. Official API ke liye vahan.parivahan.gov.in/api par apply karo.

import os
import re
import time
import uuid
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)
CORS(app)

# ---------- Config ----------
PARIVAHAN_BASE = "https://vahan.parivahan.gov.in"
RC_STATUS_URL = f"{PARIVAHAN_BASE}/nrservices/faces/user/searchstatus.xhtml"
CACHE_TTL = 600
CACHE = {}
PLATE_REGEX = re.compile(r"^[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4}$")

HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "accept-language": "en-IN,en;q=0.9",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "referer": f"{PARIVAHAN_BASE}/",
}


# ---------- Helpers ----------
def normalize_plate(plate: str) -> str:
    if not plate:
        return ""
    return re.sub(r"[\s\-]", "", plate).upper()


def is_valid_plate(plate: str) -> bool:
    return bool(PLATE_REGEX.match(plate))


def get_cache(plate):
    item = CACHE.get(plate)
    if item and (time.time() - item[0]) < CACHE_TTL:
        return item[1]
    return None


def set_cache(plate, data):
    CACHE[plate] = (time.time(), data)


def fetch_parivahan_rc(plate: str):
    """
    Parivahan VAHAN search page ko GET karke ViewState nikalta hai,
    phir POST karke result parse karta hai.
    CAPTCHA required hone par None + error return karega.
    """
    session = requests.Session()
    session.headers.update(HEADERS)

    # Step 1: page load — ViewState aur CAPTCHA presence check
    try:
        r = session.get(RC_STATUS_URL, timeout=20)
    except requests.RequestException as e:
        return None, {"error": "parivahan_unreachable", "detail": str(e)}

    if r.status_code != 200:
        return None, {"error": "parivahan_http_error", "status": r.status_code}

    soup = BeautifulSoup(r.text, "html.parser")

    # CAPTCHA field check — agar CAPTCHA hai to bina solve kiye aage nahi badh sakte
    captcha_input = soup.find("input", {"id": re.compile(r"captcha", re.I)})
    if captcha_input:
        return None, {
            "error": "captcha_required",
            "detail": "Parivahan search page CAPTCHA maang raha hai. "
                      "Iska legal bypass nahi hai; official API access apply karo.",
        }

    # ViewState nikaalo
    viewstate = soup.find("input", {"name": "javax.faces.ViewState"})
    if not viewstate:
        return None, {"error": "viewstate_not_found"}

    # Step 2: form POST — plate ke saath
    payload = {
        "javax.faces.ViewState": viewstate.get("value", ""),
        "regn_no1_exact": plate,
    }

    # form ke baaki hidden fields copy karo
    for inp in soup.find_all("input", {"type": "hidden"}):
        name = inp.get("name")
        if name and name not in payload:
            payload[name] = inp.get("value", "")

    try:
        r2 = session.post(RC_STATUS_URL, data=payload, timeout=25)
    except requests.RequestException as e:
        return None, {"error": "parivahan_post_failed", "detail": str(e)}

    if r2.status_code != 200:
        return None, {"error": "parivahan_post_http_error", "status": r2.status_code}

    # Step 3: result parse
    soup2 = BeautifulSoup(r2.text, "html.parser")
    result_panel = soup2.find(id="resultPanel") or soup2.find(id="rcDetailsPanel")
    if not result_panel:
        # CAPTCHA fail ya invalid plate
        body_text = soup2.get_text(" ", strip=True)[:200]
        return None, {"error": "no_result_panel", "body_preview": body_text}

    raw_text = result_panel.get_text("\n", strip=True)
    return parse_rc_text(raw_text), None


def parse_rc_text(text: str) -> dict:
    """
    Parivahan ka result panel plain text hota hai:
    "Registration Number: BR06PE8167
     Owner Name: ...
     ..."
    Line-by-line key: value parse karo.
    """
    data = {}
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for line in lines:
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip().lower().replace(" ", "_")
            data[key] = v.strip()
    # common keys ko normalize karo
    mapping = {
        "registration_number": "plate",
        "owner_name": "ownerName",
        "father_name": "fatherName",
        "maker_model": "model",
        "vehicle_class": "vehicleClass",
        "fuel_type": "fuelType",
        "registration_date": "registrationDate",
        "insurance_upto": "insuranceUpto",
        "insurance_company": "insuranceCompany",
        "fitness_upto": "fitnessUpto",
        "rto": "rto",
        "status": "status",
        "chassis_no": "chassisNo",
        "engine_no": "engineNo",
        "colour": "colour",
        "body_type": "bodyType",
    }
    out = {}
    for k, v in data.items():
        out[mapping.get(k, k)] = v
    return out


# ---------- Routes ----------
@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "service": "Parivahan Vehicle Info API",
        "status": "ok",
        "note": "Scrapes VAHAN public search. CAPTCHA aane par error. "
                "Official API: https://vahan.parivahan.gov.in/api/",
        "endpoints": [
            "GET /api/rc/<plate>",
            "POST /api/rc",
        ],
    })


@app.route("/api/rc/<plate>", methods=["GET"])
def rc_get(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    cached = get_cache(plate)
    if cached:
        return jsonify({"success": True, "cached": True, **cached})

    data, err = fetch_parivahan_rc(plate)
    if err:
        return jsonify({"success": False, "plate": plate, "error": err}), 502

    result = {"plate": plate, "rc": data}
    set_cache(plate, result)
    return jsonify({"success": True, "cached": False, **result})


@app.route("/api/rc", methods=["POST"])
def rc_post():
    body = request.get_json(silent=True) or {}
    plate = normalize_plate(body.get("reg_number", ""))
    if not is_valid_plate(plate):
        return jsonify({
            "success": False,
            "error": "invalid_plate_format",
            "hint": "Format: BR06PE8167",
        }), 400
    return rc_get(plate)


@app.errorhandler(404)
def not_found(_):
    return jsonify({"success": False, "error": "endpoint_not_found"}), 404


@app.errorhandler(500)
def server_error(_):
    return jsonify({"success": False, "error": "internal_server_error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
