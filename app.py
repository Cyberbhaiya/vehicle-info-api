# language: Python, file: app.py, target: Vercel / local
# Primary: Challanwala API (ULIP-authorised). Fallback: RapidAPI VAHAN wrapper.
# Env vars: CHALLANWALA_API_KEY, RAPIDAPI_KEY

import os
import re
import time
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

# ---------- Config ----------
CHALLANWALA_BASE = "https://api.challanwala.com/v1"  # confirm exact base with their docs
RAPIDAPI_HOST = "vahan-vehicle-details.p.rapidapi.com"  # swap to your subscribed host
CACHE_TTL = 600
CACHE = {}
PLATE_REGEX = re.compile(r"^[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4}$")

CHALLANWALA_KEY = os.getenv("CHALLANWALA_API_KEY", "")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "")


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


# ---------- Challanwala (primary) ----------
def fetch_challanwala_rc(plate: str):
    if not CHALLANWALA_KEY:
        return None, {"error": "challanwala_key_missing"}
    headers = {
        "Authorization": f"Bearer {CHALLANWALA_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        r = requests.post(
            f"{CHALLANWALA_BASE}/rc",
            json={"reg_number": plate},
            headers=headers,
            timeout=25,
        )
    except requests.RequestException as e:
        return None, {"error": "challanwala_unreachable", "detail": str(e)}

    if r.status_code == 401:
        return None, {"error": "challanwala_unauthorized"}
    if r.status_code == 429:
        return None, {"error": "challanwala_rate_limited"}
    if r.status_code != 200:
        return None, {"error": "challanwala_http_error", "status": r.status_code,
                      "body": r.text[:200]}
    try:
        return r.json(), None
    except ValueError:
        return None, {"error": "challanwala_invalid_json"}


def fetch_challanwala_challan(plate: str):
    if not CHALLANWALA_KEY:
        return None, {"error": "challanwala_key_missing"}
    headers = {
        "Authorization": f"Bearer {CHALLANWALA_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        r = requests.post(
            f"{CHALLANWALA_BASE}/challan",
            json={"reg_number": plate},
            headers=headers,
            timeout=25,
        )
    except requests.RequestException as e:
        return None, {"error": "challanwala_unreachable", "detail": str(e)}
    if r.status_code != 200:
        return None, {"error": "challanwala_http_error", "status": r.status_code}
    try:
        return r.json(), None
    except ValueError:
        return None, {"error": "challanwala_invalid_json"}


# ---------- RapidAPI fallback ----------
def fetch_rapidapi_rc(plate: str):
    if not RAPIDAPI_KEY:
        return None, {"error": "rapidapi_key_missing"}
    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": RAPIDAPI_HOST,
    }
    try:
        r = requests.get(
            f"https://{RAPIDAPI_HOST}/rc",
            params={"reg_number": plate},
            headers=headers,
            timeout=25,
        )
    except requests.RequestException as e:
        return None, {"error": "rapidapi_unreachable", "detail": str(e)}
    if r.status_code != 200:
        return None, {"error": "rapidapi_http_error", "status": r.status_code}
    try:
        return r.json(), None
    except ValueError:
        return None, {"error": "rapidapi_invalid_json"}


# ---------- Cleaners ----------
def clean_rc(data: dict) -> dict:
    if not data:
        return {}
    d = data.get("data", data)
    return {
        "plate": d.get("plate") or d.get("reg_number") or d.get("registrationNumber"),
        "maker": d.get("maker") or d.get("make"),
        "model": d.get("model"),
        "ownerName": d.get("ownerName") or d.get("owner_name"),
        "fatherName": d.get("fatherName") or d.get("father_name"),
        "ownership": d.get("ownership"),
        "financier": d.get("financier"),
        "rto": d.get("rto"),
        "rtoName": d.get("rtoName") or d.get("rto_name"),
        "vehicleClass": d.get("vehicleClass") or d.get("vehicle_class"),
        "fuelType": d.get("fuelType") or d.get("fuel_type"),
        "engineNo": d.get("engineNo") or d.get("engine_no"),
        "chassisNo": d.get("chassisNo") or d.get("chassis_no"),
        "registrationDate": d.get("registrationDate") or d.get("registration_date"),
        "fitnessUpto": d.get("fitnessUpto") or d.get("fitness_upto"),
        "insuranceNo": d.get("insuranceNo") or d.get("insurance_no"),
        "insuranceCompany": d.get("insuranceCompany") or d.get("insurance_company"),
        "insuranceUpto": d.get("insuranceUpto") or d.get("insurance_upto"),
        "status": d.get("status"),
        "colour": d.get("colour") or d.get("color"),
        "pucUpto": d.get("pucUpto") or d.get("puc_upto"),
        "hypothecation": d.get("hypothecation"),
        "challanCount": d.get("challanCount") or d.get("challan_count"),
    }


def clean_challan(data: dict) -> dict:
    if not data:
        return {}
    d = data.get("data", data)
    challans = []
    for c in d.get("challans", []) or []:
        challans.append({
            "challanNo": c.get("challanNo") or c.get("challan_no") or c.get("number"),
            "date": c.get("date") or c.get("challanDate"),
            "offence": c.get("offence") or c.get("offense") or c.get("description"),
            "amount": c.get("amount") or c.get("fine"),
            "status": c.get("status"),
            "location": c.get("location") or c.get("place"),
        })
    return {
        "plate": d.get("plate") or d.get("reg_number"),
        "challans": challans,
        "totals": d.get("totals", {}),
    }


# ---------- Routes ----------
@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "service": "Vehicle Info API",
        "status": "ok",
        "providers": {
            "primary": "challanwala" if CHALLANWALA_KEY else "not_configured",
            "fallback": "rapidapi" if RAPIDAPI_KEY else "not_configured",
        },
        "endpoints": [
            "GET /api/vehicle/<plate>",
            "GET /api/rc/<plate>",
            "GET /api/challan/<plate>",
            "POST /api/vehicle",
        ],
    })


@app.route("/api/vehicle/<plate>", methods=["GET"])
def vehicle_combined(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    cached = get_cache(plate)
    if cached:
        return jsonify({"success": True, "cached": True, **cached})

    # primary: Challanwala
    rc_data, rc_err = fetch_challanwala_rc(plate)
    ch_data, ch_err = fetch_challanwala_challan(plate)

    # fallback: RapidAPI agar primary fail
    provider = "challanwala"
    if rc_err and RAPIDAPI_KEY:
        rc_data, rc_err = fetch_rapidapi_rc(plate)
        provider = "rapidapi"

    if rc_err:
        return jsonify({
            "success": False,
            "plate": plate,
            "provider": provider,
            "error": rc_err,
        }), 502

    result = {
        "provider": provider,
        "plate": plate,
        "rc": clean_rc(rc_data or {}),
        "challan": clean_challan(ch_data or {}) if not ch_err else {},
    }
    set_cache(plate, result)
    return jsonify({"success": True, "cached": False, **result})


@app.route("/api/rc/<plate>", methods=["GET"])
def rc_only(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    data, err = fetch_challanwala_rc(plate)
    provider = "challanwala"
    if err and RAPIDAPI_KEY:
        data, err = fetch_rapidapi_rc(plate)
        provider = "rapidapi"
    if err:
        return jsonify({"success": False, "plate": plate, "provider": provider,
                        "error": err}), 502
    return jsonify({
        "success": True,
        "provider": provider,
        "plate": plate,
        "data": clean_rc(data or {}),
    })


@app.route("/api/challan/<plate>", methods=["GET"])
def challan_only(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    data, err = fetch_challanwala_challan(plate)
    if err:
        return jsonify({"success": False, "plate": plate, "error": err}), 502
    return jsonify({
        "success": True,
        "plate": plate,
        "data": clean_challan(data or {}),
    })


@app.route("/api/vehicle", methods=["POST"])
def vehicle_post():
    body = request.get_json(silent=True) or {}
    plate = normalize_plate(body.get("reg_number", ""))
    if not is_valid_plate(plate):
        return jsonify({
            "success": False,
            "error": "invalid_plate_format",
            "hint": "Format: BR06PE8167",
        }), 400
    return vehicle_combined(plate)


@app.errorhandler(404)
def not_found(_):
    return jsonify({"success": False, "error": "endpoint_not_found"}), 404


@app.errorhandler(500)
def server_error(_):
    return jsonify({"success": False, "error": "internal_server_error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
