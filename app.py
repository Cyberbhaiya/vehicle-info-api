
#!/usr/bin/env python3
"""
Vehicle Info API — Vercel deployment, clean JSON (no URLs/links).
"""

import os
import re
import uuid
import time
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

# ---------- Config ----------
BASE_URL = "https://vahanx.in"
RC_ENDPOINT = f"{BASE_URL}/api/v1/rc"
CHALLAN_ENDPOINT = f"{BASE_URL}/api/v1/challan"

CACHE_TTL = 600  # 10 minutes
CACHE = {}
PLATE_REGEX = re.compile(r"^[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4}$")


# ---------- Helpers ----------
def normalize_plate(plate: str) -> str:
    if not plate:
        return ""
    return re.sub(r"[\s\-]", "", plate).upper()


def is_valid_plate(plate: str) -> bool:
    return bool(PLATE_REGEX.match(plate))


def fetch_from_vahanx(endpoint: str, plate: str, lookup_id: str | None = None):
    headers = {
        "accept": "application/json",
        "accept-language": "en",
        "content-type": "application/json",
        "origin": BASE_URL,
        "referer": f"{BASE_URL}/rc/{plate.lower()}/",
        "user-agent": (
            "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
        ),
        "x-lookup-id": lookup_id or str(uuid.uuid4()),
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
    }
    try:
        resp = requests.post(
            endpoint,
            json={"reg_number": plate},
            headers=headers,
            timeout=25,
        )
    except requests.RequestException as e:
        return None, {"error": "upstream_unreachable", "detail": str(e)}

    if resp.status_code != 200:
        return None, {
            "error": "upstream_error",
            "status": resp.status_code,
            "body": resp.text[:300],
        }
    try:
        return resp.json(), None
    except ValueError:
        return None, {"error": "invalid_json_from_upstream"}


def get_cache(plate):
    item = CACHE.get(plate)
    if item and (time.time() - item[0]) < CACHE_TTL:
        return item[1]
    return None


def set_cache(plate, data):
    CACHE[plate] = (time.time(), data)


# ---------- Clean RC ----------
def clean_rc(data: dict) -> dict:
    if not data:
        return {}
    return {
        "plate": data.get("plate"),
        "maker": data.get("maker"),
        "brand": data.get("brand"),
        "model": data.get("model"),
        "ownerName": data.get("ownerName"),
        "fatherName": data.get("fatherName"),
        "ownership": data.get("ownership"),
        "financier": data.get("financier"),
        "rto": data.get("rto"),
        "rtoName": data.get("rtoName"),
        "vehicleClass": data.get("vehicleClass"),
        "kind": data.get("kind"),
        "fuelType": data.get("fuelType"),
        "fuelNorms": data.get("fuelNorms"),
        "engineNo": data.get("engineNo"),
        "chassisNo": data.get("chassisNo"),
        "registrationDate": data.get("registrationDate"),
        "vehicleAge": data.get("vehicleAge"),
        "vehicleAgeShort": data.get("vehicleAgeShort"),
        "fitnessUpto": data.get("fitnessUpto"),
        "insuranceNo": data.get("insuranceNo"),
        "insuranceCompany": data.get("insuranceCompany"),
        "insuranceUpto": data.get("insuranceUpto"),
        "insuranceExpired": data.get("insuranceExpired"),
        "insuranceExpiredDays": data.get("insuranceExpiredDays"),
        "status": data.get("status"),
        "bodyType": data.get("bodyType"),
        "colour": data.get("colour"),
        "cubicCapacity": data.get("cubicCapacity"),
        "seats": data.get("seats"),
        "cylinders": data.get("cylinders"),
        "blacklisted": data.get("blacklisted"),
        "unladenWeightKg": data.get("unladenWeightKg"),
        "expiredDocuments": data.get("expiredDocuments"),
        "challanCount": data.get("challanCount"),
    }


# ---------- Clean Challan ----------
def clean_challan(data: dict) -> dict:
    if not data:
        return {}
    challans = []
    for c in data.get("challans", []) or []:
        challans.append({
            "challanNo": c.get("challanNo") or c.get("challan_no") or c.get("number"),
            "date": c.get("date") or c.get("challanDate"),
            "offence": c.get("offence") or c.get("offense") or c.get("description"),
            "amount": c.get("amount") or c.get("fine"),
            "status": c.get("status"),
            "location": c.get("location") or c.get("place"),
            "rto": c.get("rto"),
        })
    return {
        "plate": data.get("plate"),
        "vehicleName": data.get("vehicleName"),
        "ownerName": data.get("ownerName"),
        "challans": challans,
        "totals": data.get("totals", {}),
    }


# ---------- Routes ----------
@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "service": "Vehicle Info API",
        "status": "ok",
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

    lookup_id = str(uuid.uuid4())
    rc_data, rc_err = fetch_from_vahanx(RC_ENDPOINT, plate, lookup_id)
    ch_data, ch_err = fetch_from_vahanx(CHALLAN_ENDPOINT, plate, lookup_id)

    if rc_err and ch_err:
        return jsonify({
            "success": False,
            "plate": plate,
            "errors": {"rc": rc_err, "challan": ch_err},
        }), 502

    result = {
        "plate": plate,
        "rc": clean_rc(rc_data.get("data") if rc_data else {}),
        "challan": clean_challan(ch_data.get("data") if ch_data else {}),
    }
    set_cache(plate, result)
    return jsonify({"success": True, "cached": False, **result})


@app.route("/api/rc/<plate>", methods=["GET"])
def rc_only(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    data, err = fetch_from_vahanx(RC_ENDPOINT, plate)
    if err:
        return jsonify({"success": False, "plate": plate, "error": err}), 502
    return jsonify({
        "success": True,
        "plate": plate,
        "data": clean_rc(data.get("data") if data else {}),
    })


@app.route("/api/challan/<plate>", methods=["GET"])
def challan_only(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    data, err = fetch_from_vahanx(CHALLAN_ENDPOINT, plate)
    if err:
        return jsonify({"success": False, "plate": plate, "error": err}), 502
    return jsonify({
        "success": True,
        "plate": plate,
        "data": clean_challan(data.get("data") if data else {}),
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


# ---------- Local dev (Vercel ignores this) ----------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
