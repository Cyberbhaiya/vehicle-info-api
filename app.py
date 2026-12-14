import re
import json
import requests
from bs4 import BeautifulSoup
from flask import Flask, Response, render_template, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

credits = {
    "Telegram": "@Cybraksha",
    "Developer": "@TEJRX",
}

VAHANX_BASE = "https://vahanx.in/"
VAHANX_RC_PATH = "https://vahanx.in/rc/{rc}/"

UA_APP = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)

APP_HEADERS = {
    "User-Agent": UA_APP,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
    "Origin": "https://vahanx.in",
    "Referer": "https://vahanx.in/",
    "X-Requested-With": "XMLHttpRequest",
    "x-client": "app",
    "x-platform": "android",
    "x-app-version": "1.0.0",
}


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


NAME_LABEL_KEYS = {
    "ownername", "owner", "nameofowner", "name",
    "fullname", "full_name", "registeredowner", "owner_name",
    "ownernamefull", "ownernamefullname",
    "ownernameunmasked", "ownerfullname",
}

ALIASES = {
    "ownername": "Owner Name", "owner": "Owner Name",
    "nameofowner": "Owner Name",
    "fathersname": "Father's Name", "fathername": "Father's Name",
    "father": "Father's Name", "fname": "Father's Name",
    "ownerserialno": "Owner Serial No", "ownerserialnumber": "Owner Serial No",
    "ownershipinfo": "Ownership Info", "ownership": "Ownership Info",
    "email": "Email", "emailid": "Email", "mail": "Email",
    "address": "Address", "fulladdress": "Address",
    "permanentaddress": "Address", "currentaddress": "Address",
    "cityname": "City Name", "city": "City Name",
    "mobilenumber": "Mobile Number", "mobile": "Mobile Number",
    "ownermobile": "Mobile Number",

    "modelname": "Model Name", "model": "Model Name",
    "makermodel": "Maker Model", "modalname": "Model Name",
    "maker": "Maker Model", "makerdescription": "Maker Model",
    "manufacturer": "Manufacturer",
    "vehicleclass": "Vehicle Class", "vehiclecategory": "Vehicle Category",
    "vehicledescription": "Vehicle Description", "bodytype": "Body Type",
    "fueltype": "Fuel Type", "fuel": "Fuel Type",
    "fuelnorms": "Fuel Norms", "norm": "Fuel Norms",
    "chassisnumber": "Chassis Number", "chassisno": "Chassis Number",
    "chassis": "Chassis Number",
    "enginenumber": "Engine Number", "engineno": "Engine Number",
    "engine": "Engine Number",
    "cubiccapacity": "Cubic Capacity", "cc": "Cubic Capacity",
    "seatingcapacity": "Seating Capacity", "seating": "Seating Capacity",
    "sleepercapacity": "Sleeper Capacity", "standcapacity": "Stand Capacity",
    "vehicleage": "Vehicle Age", "age": "Vehicle Age",
    "color": "Color", "colour": "Color",
    "wheelbase": "Wheelbase", "unladenweight": "Unladen Weight",
    "manufacturingdate": "Manufacturing Date", "mfgdate": "Manufacturing Date",
    "vehicletype": "Vehicle Type", "noofcylinders": "No of Cylinders",

    "code": "Code", "rtocode": "RTO Code",
    "registrationnumber": "Registration Number",
    "registrationno": "Registration Number",
    "rcnumber": "Registration Number",
    "regnumber": "Registration Number",
    "regno": "Registration Number",
    "vehiclenumber": "Registration Number",
    "registeredrto": "Registered RTO", "rto": "Registered RTO",
    "registrationdate": "Registration Date", "regdate": "Registration Date",
    "registerdate": "Registration Date",
    "website": "Website",
    "status": "Status", "vehiclestatus": "Status",
    "blackliststatus": "Blacklist Status", "blacklist": "Blacklist Status",
    "nocdetails": "NOC Details", "nocstatus": "NOC Details", "noc": "NOC Details",
    "financername": "Financer Name", "financiername": "Financer Name",
    "financer": "Financer Name",
    "rtophonenumber": "RTO Phone Number", "rtophone": "RTO Phone Number",
    "phone": "RTO Phone Number", "phonenumber": "RTO Phone Number",
    "state": "State", "statename": "State",

    "insurancecompany": "Insurance Company", "insurer": "Insurance Company",
    "insuranceupto": "Insurance Upto", "insuranceexpiry": "Insurance Upto",
    "insuranceno": "Insurance No", "policyno": "Insurance No",
    "insurancestatus": "Insurance Status",
    "insuranceexpiryin": "Insurance Expiry In",

    "fitnessupto": "Fitness Upto", "fitnessvalidupto": "Fitness Upto",
    "pucupto": "PUC Upto", "pucno": "PUC No", "pucnumber": "PUC No",
    "taxupto": "Tax Upto",
    "permittype": "Permit Type", "permitno": "Permit No",

    "challans": "Challans", "unpaidchallans": "Unpaid Challans",
    "documents": "Documents", "expireddocuments": "Expired Documents",
    "updated": "Updated", "lastupdated": "Updated",
    "rcstatus": "RC Status", "rcactive": "RC Status",
}

CORE_CANONICAL = {
    "Owner Name", "Registration Number", "Model Name",
    "Chassis Number", "Engine Number", "Vehicle Class",
}

CATEGORIES = [
    ("Owner Details", [
        "Owner Name", "Father's Name", "Owner Serial No",
        "Ownership Info", "Mobile Number", "Email", "Address", "City Name",
    ]),
    ("Vehicle Details", [
        "Model Name", "Maker Model", "Manufacturer", "Vehicle Class",
        "Vehicle Category", "Vehicle Type", "Fuel Type", "Fuel Norms",
        "Chassis Number", "Engine Number", "Cubic Capacity",
        "Seating Capacity", "Sleeper Capacity", "Stand Capacity",
        "Vehicle Age", "Color", "Wheelbase", "Unladen Weight",
        "Manufacturing Date", "No of Cylinders", "Body Type",
        "Vehicle Description",
    ]),
    ("Registration Details", [
        "Code", "RTO Code", "Registration Number", "Registered RTO",
        "Registration Date", "Status", "RC Status", "Blacklist Status",
        "NOC Details", "Financer Name", "RTO Phone Number", "State", "Website",
    ]),
    ("Insurance Details", [
        "Insurance Company", "Insurance Upto", "Insurance No",
        "Insurance Status", "Insurance Expiry In",
    ]),
    ("Compliance Details", [
        "Fitness Upto", "PUC Upto", "PUC No", "PUC Expiry In",
        "Tax Upto", "Permit Type", "Permit No", "Permit Valid Upto",
    ]),
    ("Summary", [
        "RC Status", "Updated", "Vehicle Age",
        "Documents", "Expired Documents",
        "Challans", "Unpaid Challans",
    ]),
]

JUNK_VALUE_SUBSTRINGS = (
    "rc details, e-challan", "connect with us", "get the app",
    "more on", "all rights reserved", "copyright",
    "privacy policy", "terms and conditions", "follow us on",
    "download the app",
    "we couldn\u2019t find that page", "we couldn't find that page",
    "no sign-up needed", "cookies on", "cookie preferences",
    "we use necessary cookies",
)

JUNK_LABEL_EXACT = {
    "x", "telegram", "developer", "copyright", "disclaimer",
    "privacy", "terms", "home", "about", "contact", "login", "signup", "menu",
    "check the number", "new vehicle?", "try again later",
}


def is_junk_value(v):
    lv = str(v).lower()
    return any(s in lv for s in JUNK_VALUE_SUBSTRINGS)


def is_junk_label(label):
    if not label or len(label) > 40 or "http" in label.lower():
        return True
    nk = _norm(label)
    if not nk or nk in JUNK_LABEL_EXACT or is_junk_value(label):
        return True
    for s in ("connectwith", "gettheapp", "moreon", "copyright",
              "disclaimer", "privacy", "terms", "telegram", "developer"):
        if s in nk:
            return True
    return False


def clean_label(k):
    s = re.sub(r"\s+", " ", str(k).replace("_", " ").strip())
    if not s:
        return ""
    if s.islower() or s.isupper():
        s = " ".join(w.capitalize() for w in s.split())
    return s


def _is_masked_name(v):
    return "*" in str(v) or re.search(r"[A-Z]\*{3,}", str(v)) is not None


def canonicalize_fields(raw, allow_unknown=True):
    out = {}
    full_names = []
    masked_names = []

    for k, v in raw.items():
        if isinstance(v, (dict, list)) or v is None:
            continue
        v = str(v).strip()
        if not v or v.lower() in ("none", "null", "na", "n/a", "-", "--", "nil"):
            continue
        if is_junk_value(v):
            continue

        nk = _norm(k)
        canon = ALIASES.get(nk)
        if not canon and allow_unknown:
            lab = clean_label(k)
            if lab and not is_junk_label(lab):
                canon = lab
        if not canon or _norm(canon) == _norm(v):
            continue

        v = re.sub(r"\s+", " ", v)[:300]

        if canon == "Owner Name" or nk in NAME_LABEL_KEYS:
            if _is_masked_name(v):
                masked_names.append(v)
            else:
                full_names.append(v)

        out.setdefault(canon, v)

    if full_names:
        full_names.sort(key=len, reverse=True)
        out["Owner Name"] = full_names[0]
    elif masked_names and "Owner Name" not in out:
        out["Owner Name"] = masked_names[0]

    return out


def has_core(fields):
    return any(c in fields for c in CORE_CANONICAL)


def build_structured(fields):
    structured = {name: {} for name, _ in CATEGORIES}
    placed = set()
    for cat, order in CATEGORIES:
        for label in order:
            if label in fields:
                structured[cat][label] = fields[label]
                placed.add(label)
    leftovers = {k: v for k, v in fields.items() if k not in placed}
    if leftovers:
        structured["Other Details"] = leftovers
    return {k: v for k, v in structured.items() if v}


def _iter_dicts(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _iter_dicts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _iter_dicts(v)


def _deep_find_name(obj):
    candidates = []
    for d in _iter_dicts(obj):
        for k, v in d.items():
            if not isinstance(v, str):
                continue
            nk = _norm(k)
            if nk in NAME_LABEL_KEYS or "ownername" in nk:
                v = v.strip()
                if v and not _is_masked_name(v) and not is_junk_value(v):
                    candidates.append((len(v), v))
    if candidates:
        candidates.sort(reverse=True)
        return candidates[0][1]
    return None


def _fields_from_json(obj):
    best, best_score = None, 0
    for d in _iter_dicts(obj):
        raw = {k: v for k, v in d.items() if isinstance(v, (str, int, float))}
        if not raw:
            continue
        f = canonicalize_fields(raw, allow_unknown=True)
        if not f:
            continue
        core = sum(1 for c in CORE_CANONICAL if c in f)
        if core == 0:
            continue
        score = len(f) + core * 10
        if score > best_score:
            best_score, best = score, f

    if best is not None:
        full = _deep_find_name(obj)
        if full:
            best["Owner Name"] = full
    return best


def _extract_embedded_json(html):
    if not html or "__NEXT_DATA__" not in html:
        return None
    try:
        soup = BeautifulSoup(html, "html.parser")
        tag = soup.find("script", id="__NEXT_DATA__")
        if tag and tag.string:
            return json.loads(tag.string)
    except Exception:
        pass
    return None


def _fields_from_html(html):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "meta", "link", "head"]):
        t.decompose()
    for t in soup.find_all(["footer", "nav", "header", "aside"]):
        t.decompose()
    raw = {}
    candidates = soup.find_all(
        ["span", "label", "dt", "th", "td", "strong", "b", "h2", "h3", "p"]
    )
    for el in candidates:
        if len(el.find_all(True)) > 2:
            continue
        t = el.get_text(" ", strip=True)
        if not t or len(t) > 60:
            continue
        lbl = t.rstrip(": ").strip()
        nk = _norm(lbl)
        if nk not in ALIASES:
            continue
        val = None
        for sib in (el.find_next_sibling(), el.find_previous_sibling()):
            if sib is not None and len(sib.find_all(True)) <= 3:
                vt = sib.get_text(" ", strip=True)
                if vt and _norm(vt) != nk and _norm(vt) not in ALIASES:
                    val = vt
                    break
        if not val and el.parent is not None:
            ptag = el.parent.find("p")
            if ptag is not None and ptag is not el:
                vt = ptag.get_text(" ", strip=True)
                if vt and _norm(vt) != nk and _norm(vt) not in ALIASES:
                    val = vt
        if val:
            val = re.sub(r"\s+", " ", val).strip()[:300]
            if not is_junk_value(val):
                raw.setdefault(lbl, val)
    return canonicalize_fields(raw, allow_unknown=True)


def _looks_blocked(html):
    l = (html or "").lower()
    return ("just a moment" in l) or ("cf-chl" in l) or (
        "attention required" in l and "cloudflare" in l
    )


API_ENDPOINTS = [
    ("GET", "https://vahanx.in/api/rc/{rc}"),
    ("GET", "https://vahanx.in/api/vehicle/{rc}"),
    ("GET", "https://vahanx.in/api/v1/rc/{rc}"),
    ("GET", "https://vahanx.in/api/v1/vehicle/{rc}"),
    ("GET", "https://vahanx.in/api/search?rc={rc}"),
    ("GET", "https://vahanx.in/api/rc/search?rc={rc}"),
    ("GET", "https://vahanx.in/api/lookup?rc={rc}"),
]

HTML_ENDPOINTS = [
    ("GET", "https://vahanx.in/rc/{rc_lower}/"),
    ("GET", "https://vahanx.in/rc/{rc}/"),
    ("GET", "https://vahanx.in/rc/{rc_lower}"),
    ("GET", "https://vahanx.in/rc-search/{rc}"),
]


def fetch_vahanx(rc):
    headers = dict(APP_HEADERS)
    last = "no attempts"

    for i, (method, url_tpl) in enumerate(API_ENDPOINTS, 1):
        url = url_tpl.format(rc=rc)
        try:
            r = requests.get(url, headers=headers, timeout=20)
        except requests.exceptions.RequestException:
            last = f"api{i}: net error"
            continue
        if r.status_code != 200:
            last = f"api{i}: HTTP {r.status_code}"
            continue
        try:
            data = r.json()
        except Exception:
            last = f"api{i}: non-JSON"
            continue
        f = _fields_from_json(data)
        if f and has_core(f):
            return f, "primary"
        last = f"api{i}: empty"

    for i, (method, url_tpl) in enumerate(HTML_ENDPOINTS, 1):
        url = url_tpl.format(rc=rc, rc_lower=rc.lower())
        try:
            r = requests.get(url, headers=headers, timeout=20)
        except requests.exceptions.RequestException:
            last = f"html{i}: net error"
            continue
        if r.status_code != 200:
            last = f"html{i}: HTTP {r.status_code}"
            continue
        html = r.text or ""
        if _looks_blocked(html):
            last = f"html{i}: blocked"
            continue
        low = html.lower()
        if ("couldn\u2019t find that page" in low
                or "couldn't find that page" in low):
            last = f"html{i}: no record on page"
            continue

        nd = _extract_embedded_json(html)
        if nd is not None:
            f = _fields_from_json(nd)
            if f and has_core(f):
                return f, "primary"

        f = _fields_from_html(html)
        if f and has_core(f):
            return f, "primary"

        last = f"html{i}: page loaded, no vehicle fields"

    return None, last


def get_vehicle_details(rc_number):
    rc = re.sub(r"[^A-Za-z0-9]", "", (rc_number or "").strip()).upper()
    if len(rc) < 6:
        return {"status": "Failed", "message": "Invalid RC number.",
                "Developer Info": credits}

    try:
        f, src = fetch_vahanx(rc)
    except Exception as e:
        f, src = None, f"exception ({type(e).__name__})"

    if not f:
        return {
            "status": "Failed",
            "message": "Vehicle record nahi mila. RC check karo ya thodi der baad try karo.",
            "errors": [f"source: {src}"],
            "Developer Info": credits,
        }

    structured = build_structured(f)
    structured["Developer Info"] = {**credits, "Source": "primary"}
    return structured


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/details=<path:rc_input>")
def api_fetch(rc_input):
    return Response(json.dumps(get_vehicle_details(rc_input), indent=4, ensure_ascii=False),
                    mimetype="application/json")


@app.route("/api/rc/<path:rc_input>")
def api_fetch_alt(rc_input):
    return Response(json.dumps(get_vehicle_details(rc_input), indent=4, ensure_ascii=False),
                    mimetype="application/json")


@app.route("/api")
def api_query():
    rc = request.args.get("rc") or request.args.get("rc_number") or request.args.get("v") or ""
    return Response(json.dumps(get_vehicle_details(rc), indent=4, ensure_ascii=False),
                    mimetype="application/json")


@app.route("/debug")
def debug_route():
    rc = (request.args.get("rc") or "").strip()
    if not rc:
        return Response(json.dumps({"usage": "/debug?rc=UP52BA3478"}, indent=2),
                        mimetype="application/json")
    rc = re.sub(r"[^A-Za-z0-9]", "", rc).upper()
    out = {"rc": rc, "probes": []}

    for method, url_tpl in API_ENDPOINTS:
        url = url_tpl.format(rc=rc)
        try:
            r = requests.get(url, headers=APP_HEADERS, timeout=12)
            entry = {"url": url, "status": r.status_code}
            if r.status_code == 200:
                try:
                    j = r.json()
                    f = _fields_from_json(j)
                    entry["json"] = True
                    entry["field_count"] = len(f) if f else 0
                    entry["owner_name"] = f.get("Owner Name") if f else None
                except Exception:
                    entry["json"] = False
            out["probes"].append(entry)
        except Exception as e:
            out["probes"].append({"url": url, "error": type(e).__name__})

    try:
        f, src = fetch_vahanx(rc)
        out["ok"] = bool(f)
        out["source"] = src if f else None
        out["field_count"] = len(f) if f else 0
        if f:
            out["fields"] = f
            out["owner_name_result"] = f.get("Owner Name")
    except Exception as e:
        out["ok"] = False
        out["error"] = f"exception: {type(e).__name__}"

    return Response(json.dumps(out, indent=2, ensure_ascii=False),
                    mimetype="application/json")


app = app

if __name__ == "__main__":
    print("Server running on http://0.0.0.0:8080")
    app.run(host="0.0.0.0", port=8080, debug=True)
