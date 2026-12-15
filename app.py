#!/usr/bin/env python3
"""
Vehicle Info API — Vercel deployment.
All RC + Challan fields, multi-endpoint fallback, init-session flow,
optional env headers for unmasked access.
"""

import os
import re
import uuid
import time
import json
from typing import Optional, Dict, Tuple, Any

from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

BASE_URL = os.getenv("VAHANX_BASE", "https://vahanx.in").rstrip("/")
RC_ENDPOINT = os.getenv("VAHANX_RC_URL", f"{BASE_URL}/api/v1/rc")
CHALLAN_ENDPOINT = os.getenv("VAHANX_CHALLAN_URL", f"{BASE_URL}/api/v1/challan")
INIT_ENDPOINT = os.getenv("VAHANX_INIT_URL", "").strip()

CACHE_TTL = int(os.getenv("CACHE_TTL", "600"))
CACHE: Dict[str, Tuple[float, dict]] = {}
PLATE_REGEX = re.compile(r"^[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4}$")

UA_CHROME = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
)
UA_OKHTTP = "okhttp/4.9.3"
UA_DART = "Dart/3.0 (dart:io)"
UA_APP = "VahanX/1.0 (Android 14; Pixel 8)"


def normalize_plate(plate: str) -> str:
    if not plate:
        return ""
    return re.sub(r"[\s\-]", "", plate).upper()


def is_valid_plate(plate: str) -> bool:
    return bool(PLATE_REGEX.match(plate))


def _is_masked_owner(data: Optional[dict]) -> bool:
    if not data:
        return True
    rc = data.get("data") if isinstance(data.get("data"), dict) else data
    if not isinstance(rc, dict):
        return True
    owner = rc.get("ownerName") or ""
    if not owner:
        return True
    return "*" in owner or bool(re.search(r"[A-Z]{1,3}\*{2,}", owner))


def _env_headers() -> Dict[str, str]:
    out: Dict[str, str] = {}
    raw = os.getenv("VAHANX_HEADERS_JSON", "").strip()
    if raw:
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                for k, v in obj.items():
                    out[str(k)] = str(v)
        except Exception:
            pass
    for env_key, hdr in (
        ("VAHANX_AUTH", "authorization"),
        ("VAHANX_COOKIE", "cookie"),
        ("VAHANX_API_KEY", "x-api-key"),
        ("VAHANX_APP_TOKEN", "x-app-token"),
        ("VAHANX_DEVICE_ID", "x-device-id"),
    ):
        val = os.getenv(env_key, "").strip()
        if val:
            out[hdr] = val
    return out


def _base_headers(plate: str, lookup_id: Optional[str] = None) -> Dict[str, str]:
    hdrs = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "en-IN,en;q=0.9",
        "content-type": "application/json",
        "origin": BASE_URL,
        "referer": f"{BASE_URL}/rc/{plate.lower()}/",
        "user-agent": UA_CHROME,
        "x-lookup-id": lookup_id or str(uuid.uuid4()),
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
    }
    hdrs.update(_env_headers())
    return hdrs


def _send(url: str, headers: dict, body: dict) -> Optional[dict]:
    try:
        r = requests.post(url, json=body, headers=headers, timeout=20)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def _send_get(url: str, headers: dict) -> Optional[dict]:
    try:
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def init_lookup(plate: str) -> Optional[str]:
    """Try init/session endpoints to get a lookup_id/token."""
    if INIT_ENDPOINT:
        hdrs = _base_headers(plate)
        data = _send(INIT_ENDPOINT, hdrs, {"reg_number": plate, "plate": plate})
        if data:
            for k in ("lookupId", "lookup_id", "sessionId", "session_id",
                      "token", "id", "session"):
                if data.get(k):
                    return str(data[k])
                nested = data.get("data") or {}
                if isinstance(nested, dict) and nested.get(k):
                    return str(nested[k])

    # Auto-try common init paths
    candidates = [
        f"{BASE_URL}/api/v1/session",
        f"{BASE_URL}/api/v1/session/init",
        f"{BASE_URL}/api/v1/lookup",
        f"{BASE_URL}/api/v1/lookup/init",
        f"{BASE_URL}/api/v1/rc/init",
        f"{BASE_URL}/api/v1/rc/session",
        f"{BASE_URL}/api/v1/search",
        f"{BASE_URL}/api/v1/rc/search",
    ]
    hdrs = _base_headers(plate)
    hdrs["user-agent"] = UA_OKHTTP
    for url in candidates:
        data = _send(url, hdrs, {"reg_number": plate, "plate": plate})
        if not data:
            continue
        for k in ("lookupId", "lookup_id", "sessionId", "session_id",
                  "token", "id", "session"):
            if data.get(k):
                return str(data[k])
            nested = data.get("data") or {}
            if isinstance(nested, dict) and nested.get(k):
                return str(nested[k])
    return None


def _combos(plate: str, lookup_id: Optional[str]):
    base_b = {"reg_number": plate}
    base_h = _base_headers(plate, lookup_id)

    # endpoint variations
    endpoints = [
        RC_ENDPOINT,
        f"{BASE_URL}/api/v1/rc/full",
        f"{BASE_URL}/api/v1/rc/unmasked",
        f"{BASE_URL}/api/v1/rc/details",
        f"{BASE_URL}/api/v2/rc",
        f"{BASE_URL}/api/rc",
    ]

    # header variations
    header_variants = [
        {**base_h, "user-agent": UA_CHROME},
        {**base_h, "user-agent": UA_OKHTTP},
        {**base_h, "user-agent": UA_DART},
        {**base_h, "user-agent": UA_APP, "x-client": "app",
         "x-platform": "android", "x-app-version": "1.0.0"},
        {**base_h, "authorization": "Bearer guest"},
        {**base_h, "cookie": f"session={uuid.uuid4().hex}"},
        {**base_h, "x-api-key": "app-public",
         "x-app-token": uuid.uuid4().hex},
    ]

    # body variations
    body_variants = [
        base_b,
        {"reg_number": plate, "unmask": True},
        {"reg_number": plate, "full": True},
        {"reg_number": plate, "mask": False},
    ]

    for ep in endpoints:
        for hv in header_variants:
            for bv in body_variants:
                yield ep, hv, bv

    # GET query variants
    for qs in ("", "?unmask=1", "?full=1"):
        yield f"{BASE_URL}/api/v1/rc{qs}", base_h, None


def fetch_rc_unmasked(plate: str) -> Optional[dict]:
    lookup_id = init_lookup(plate)
    best_masked = None

    for ep, hdrs, body in _combos(plate, lookup_id):
        if body is None:
            data = _send_get(ep, hdrs)
        else:
            data = _send(ep, hdrs, body)
        if not data:
            continue
        if not _is_masked_owner(data):
            return data
        if best_masked is None:
            best_masked = data

    return best_masked


def fetch_challan(plate: str, lookup_id: Optional[str] = None) -> Optional[dict]:
    hdrs = _base_headers(plate, lookup_id)
    data = _send(CHALLAN_ENDPOINT, hdrs, {"reg_number": plate})
    if data:
        return data
    # try alternate
    alt = f"{BASE_URL}/api/v1/challan/search"
    return _send(alt, hdrs, {"reg_number": plate})


def get_cache(plate: str):
    item = CACHE.get(plate)
    if item and (time.time() - item[0]) < CACHE_TTL:
        return item[1]
    return None


def set_cache(plate: str, data: dict):
    CACHE[plate] = (time.time(), data)


def clean_rc(raw: dict) -> dict:
    if not raw:
        return {}
    rc = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    return {
        "plate": rc.get("plate"),
        "ownerName": rc.get("ownerName"),
        "fatherName": rc.get("fatherName"),
        "ownership": rc.get("ownership"),
        "financier": rc.get("financier"),
        "registeredRto": rc.get("rto"),
        "registeredRtoName": rc.get("rtoName"),
        "model": rc.get("model"),
        "maker": rc.get("maker"),
        "brand": rc.get("brand"),
        "vehicleClass": rc.get("vehicleClass"),
        "kind": rc.get("kind"),
        "bodyType": rc.get("bodyType"),
        "fuelType": rc.get("fuelType"),
        "fuelNorms": rc.get("fuelNorms"),
        "engineNo": rc.get("engineNo"),
        "chassisNo": rc.get("chassisNo"),
        "colour": rc.get("colour"),
        "cubicCapacity": rc.get("cubicCapacity"),
        "seats": rc.get("seats"),
        "cylinders": rc.get("cylinders"),
        "unladenWeightKg": rc.get("unladenWeightKg"),
        "registrationDate": rc.get("registrationDate"),
        "vehicleAge": rc.get("vehicleAge"),
        "vehicleAgeShort": rc.get("vehicleAgeShort"),
        "fitnessUpto": rc.get("fitnessUpto"),
        "insuranceNo": rc.get("insuranceNo"),
        "insuranceCompany": rc.get("insuranceCompany"),
        "insuranceUpto": rc.get("insuranceUpto"),
        "insuranceExpired": rc.get("insuranceExpired"),
        "insuranceExpiredDays": rc.get("insuranceExpiredDays"),
        "status": rc.get("status"),
        "blacklisted": rc.get("blacklisted"),
        "expiredDocuments": rc.get("expiredDocuments"),
        "challanCount": rc.get("challanCount"),
    }


def clean_challan(raw: dict) -> dict:
    if not raw:
        return {}
    d = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    challans = []
    for c in d.get("challans", []) or []:
        challans.append({
            "challanNo": c.get("challanNo") or c.get("challan_no") or c.get("number"),
            "date": c.get("date") or c.get("challanDate"),
            "offence": c.get("offence") or c.get("offense") or c.get("description"),
            "amount": c.get("amount") or c.get("fine"),
            "status": c.get("status"),
            "location": c.get("location") or c.get("place"),
            "rto": c.get("rto"),
        })
    totals = d.get("totals", {}) or {}
    return {
        "plate": d.get("plate"),
        "vehicleName": d.get("vehicleName"),
        "ownerName": d.get("ownerName"),
        "challans": challans,
        "totals": {
            "count": totals.get("count") or (totals.get("unpaid", {}) or {}).get("count", 0),
            "amount": totals.get("amount") or (totals.get("unpaid", {}) or {}).get("amount", 0),
            "unpaid": totals.get("unpaid", {}),
            "paid": totals.get("paid", {}),
            "disposed": totals.get("disposed", {}),
        },
    }


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "service": "Vehicle Info API",
        "status": "ok",
        "configured_header_keys": sorted(list(_env_headers().keys())),
        "init_configured": bool(INIT_ENDPOINT),
        "endpoints": [
            "GET /api/vehicle/<plate>",
            "GET /api/rc/<plate>",
            "GET /api/challan/<plate>",
            "POST /api/vehicle",
            "GET /debug/<plate>",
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

    lookup_id = init_lookup(plate)
    rc_raw = fetch_rc_unmasked(plate)
    ch_raw = fetch_challan(plate, lookup_id)

    if rc_raw is None:
        return jsonify({
            "success": False,
            "plate": plate,
            "error": "rc_unavailable",
        }), 502

    result = {
        "plate": plate,
        "ownerName": (rc_raw.get("data") or rc_raw).get("ownerName"),
        "vehicleName": (ch_raw.get("data") or ch_raw).get("vehicleName") if ch_raw else None,
        "rc": clean_rc(rc_raw),
        "challan": clean_challan(ch_raw),
    }
    set_cache(plate, result)
    return jsonify({"success": True, "cached": False, **result})


@app.route("/api/rc/<plate>", methods=["GET"])
def rc_only(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    rc_raw = fetch_rc_unmasked(plate)
    if rc_raw is None:
        return jsonify({"success": False, "plate": plate, "error": "rc_unavailable"}), 502
    return jsonify({
        "success": True,
        "plate": plate,
        "rc": clean_rc(rc_raw),
    })


@app.route("/api/challan/<plate>", methods=["GET"])
def challan_only(plate):
    plate = normalize_plate(plate)
    if not is_valid_plate(plate):
        return jsonify({"success": False, "error": "invalid_plate_format"}), 400

    ch_raw = fetch_challan(plate)
    if ch_raw is None:
        return jsonify({"success": False, "plate": plate, "error": "challan_unavailable"}), 502
    return jsonify({
        "success": True,
        "plate": plate,
        "challan": clean_challan(ch_raw),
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


@app.route("/debug/<plate>", methods=["GET"])
def debug_plate(plate):
    plate = normalize_plate(plate)
    lookup_id = init_lookup(plate)
    hdrs = _base_headers(plate, lookup_id)
    safe = {}
    for k, v in hdrs.items():
        if k.lower() in ("authorization", "cookie", "x-api-key", "x-app-token"):
            safe[k] = (v[:8] + "..." if len(v) > 8 else "***")
        else:
            safe[k] = v

    status, snippet = 0, ""
    try:
        r = requests.post(RC_ENDPOINT, json={"reg_number": plate},
                          headers=hdrs, timeout=20)
        status = r.status_code
        snippet = r.text[:1500]
    except Exception as e:
        snippet = f"ERR: {e}"

    return jsonify({
        "plate": plate,
        "init_configured": bool(INIT_ENDPOINT),
        "lookup_id_used": lookup_id,
        "headers_sent": safe,
        "status": status,
        "response_snippet": snippet,
    })


@app.errorhandler(404)
def nf(_):
    return jsonify({"success": False, "error": "endpoint_not_found"}), 404


@app.errorhandler(500)
def se(_):
    return jsonify({"success": False, "error": "internal_server_error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
