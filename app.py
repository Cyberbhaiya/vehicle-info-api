import os
import re
import json
import time
import base64
import uuid
from urllib.parse import urljoin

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

UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
UA_MOBILE = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


# ─────────────────────────────────────────────────────────
#  FIELD ALIASES  (normalized -> canonical label)
# ─────────────────────────────────────────────────────────
ALIASES = {
    # Owner
    "ownername": "Owner Name", "owner": "Owner Name", "nameofowner": "Owner Name",
    "fathersname": "Father's Name", "fathername": "Father's Name",
    "father": "Father's Name", "fname": "Father's Name",
    "ownerserialno": "Owner Serial No", "ownerserialnumber": "Owner Serial No",
    "ownerslno": "Owner Serial No",
    "email": "Email", "emailid": "Email", "mail": "Email",
    "address": "Address", "permanentaddress": "Address",
    "currentaddress": "Address", "fulladdress": "Address",
    "cityname": "City Name", "city": "City Name",
    "mobilenumber": "Mobile Number", "mobile": "Mobile Number",
    "ownermobile": "Mobile Number",

    # Vehicle
    "modelname": "Model Name", "model": "Model Name",
    "makermodel": "Maker Model", "modalname": "Model Name",
    "maker": "Maker Model", "makerdescription": "Maker Model",
    "manufacturer": "Manufacturer",
    "vehicleclass": "Vehicle Class", "vehiclecategory": "Vehicle Category",
    "vehicledescription": "Vehicle Description", "bodytype": "Body Type",
    "fueltype": "Fuel Type", "fuelnorms": "Fuel Norms", "fuel": "Fuel Type",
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
    "manufacturingdate": "Manufacturing Date",
    "vehicletype": "Vehicle Type", "noofcylinders": "No of Cylinders",

    # Registration
    "code": "Code", "rtocode": "RTO Code",
    "registrationnumber": "Registration Number",
    "registrationno": "Registration Number",
    "rcnumber": "Registration Number",
    "regnumber": "Registration Number",
    "regno": "Registration Number",
    "vehiclenumber": "Registration Number",
    "registeredrto": "Registered RTO", "rto": "Registered RTO",
    "rtoname": "Registered RTO",
    "registrationdate": "Registration Date", "regdate": "Registration Date",
    "website": "Website",
    "status": "Status", "vehiclestatus": "Status",
    "blackliststatus": "Blacklist Status",
    "nocdetails": "NOC Details", "nocstatus": "NOC Details",
    "financername": "Financer Name", "financiername": "Financer Name",
    "financer": "Financer Name",
    "rtophonenumber": "RTO Phone Number", "phone": "RTO Phone Number",
    "phonenumber": "RTO Phone Number", "rtophone": "RTO Phone Number",
    "state": "State", "statename": "State",

    # Insurance
    "insurancecompany": "Insurance Company", "insurer": "Insurance Company",
    "insurancecompanyname": "Insurance Company",
    "insuranceupto": "Insurance Upto", "insuranceexpiry": "Insurance Upto",
    "insurancevalidupto": "Insurance Upto",
    "insuranceno": "Insurance No", "insurancenumber": "Insurance No",
    "policyno": "Insurance No", "policynumber": "Insurance No",
    "insurancestatus": "Insurance Status",
    "insuranceexpiryin": "Insurance Expiry In",

    # Compliance
    "fitnessupto": "Fitness Upto", "fitnessvalidupto": "Fitness Upto",
    "pucupto": "PUC Upto", "pucvalidupto": "PUC Upto",
    "pucno": "PUC No", "pucnumber": "PUC No",
    "pucexpiryin": "PUC Expiry In",
    "taxupto": "Tax Upto", "taxvalidupto": "Tax Upto",
    "permittype": "Permit Type",
    "permitno": "Permit No", "permitnumber": "Permit No",
    "permitvalidupto": "Permit Valid Upto",
}

CORE_CANONICAL = {
    "Owner Name", "Registration Number", "Model Name",
    "Chassis Number", "Engine Number", "Vehicle Class",
}

CATEGORIES = [
    ("Owner Details", [
        "Owner Name", "Father's Name", "Owner Serial No",
        "Mobile Number", "Email", "Address", "City Name",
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
        "Registration Date", "Status", "Blacklist Status", "NOC Details",
        "Financer Name", "RTO Phone Number", "State", "Website",
    ]),
    ("Insurance Details", [
        "Insurance Company", "Insurance Upto", "Insurance No",
        "Insurance Status", "Insurance Expiry In",
    ]),
    ("Compliance Details", [
        "Fitness Upto", "PUC Upto", "PUC No", "PUC Expiry In",
        "Tax Upto", "Permit Type", "Permit No", "Permit Valid Upto",
    ]),
]

JUNK_VALUE_SUBSTRINGS = (
    "rc details, e-challan", "connect with us", "get the app",
    "more on vahanx", "all rights reserved", "copyright",
    "privacy policy", "terms and conditions", "follow us on",
    "download the app",
)

JUNK_LABEL_EXACT = {
    "x", "vahanx", "telegram", "developer", "copyright", "disclaimer",
    "privacy", "terms", "home", "about", "contact", "login", "signup", "menu",
}


def is_junk_value(v):
    lv = str(v).lower()
    return any(s in lv for s in JUNK_VALUE_SUBSTRINGS)


def is_junk_label(label):
    if not label:
        return True
    if len(label) > 40:
        return True
    if "http" in label.lower():
        return True
    nk = _norm(label)
    if not nk:
        return True
    if nk in JUNK_LABEL_EXACT:
        return True
    if is_junk_value(label):
        return True
    for s in ("connectwith", "gettheapp", "moreon", "copyright",
              "disclaimer", "privacy", "terms", "telegram", "developer"):
        if s in nk:
            return True
    return False


def clean_label(k):
    s = str(k).replace("_", " ").strip()
    s = re.sub(r"\s+", " ", s)
    if not s:
        return ""
    if s.islower() or s.isupper():
        s = " ".join(w.capitalize() for w in s.split())
    return s


def canonicalize_fields(raw, allow_unknown=False):
    out = {}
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
        if not canon:
            continue
        if _norm(canon) == _norm(v):
            continue
        out.setdefault(canon, re.sub(r"\s+", " ", v)[:300])
    return out


def has_core(fields):
    return any(c in fields for c in CORE_CANONICAL)


def is_verified_vehicle_record(fields, requested_rc):
    """Reject generic page copy and records that do not match the requested RC."""
    registration = fields.get("Registration Number", "")
    normalize_rc = lambda value: re.sub(r"[^A-Za-z0-9]", "", str(value)).upper()
    expected = normalize_rc(requested_rc)
    actual = normalize_rc(registration)
    if not expected or actual != expected:
        return False
    return sum(1 for key in CORE_CANONICAL if key in fields) >= 2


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


# ─────────────────────────────────────────────────────────
#  JSON WALKER (vahanx __NEXT_DATA__, mParivahan)
# ─────────────────────────────────────────────────────────
def _iter_dicts(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _iter_dicts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _iter_dicts(v)


def _score_fields(fields):
    core = sum(1 for c in CORE_CANONICAL if c in fields)
    return len(fields) + core * 10, core


def _fields_from_json(obj):
    best = None
    best_score = 0
    for d in _iter_dicts(obj):
        raw = {}
        for k, v in d.items():
            if isinstance(v, (str, int, float)):
                raw[k] = v
        if not raw:
            continue
        f = canonicalize_fields(raw, allow_unknown=True)
        if not f:
            continue
        s, core = _score_fields(f)
        if core == 0:
            continue
        if s > best_score:
            best_score = s
            best = f
    return best


def _extract_next_data(html):
    if not html or "__NEXT_DATA__" not in html:
        return None
    try:
        soup = BeautifulSoup(html, "html.parser")
        tag = soup.find("script", id="__NEXT_DATA__")
        if tag and tag.string:
            return json.loads(tag.string)
    except Exception:
        pass
    m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
                  html, re.S | re.I)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            return None
    return None


# ─────────────────────────────────────────────────────────
#  HTML PARSER (strict alias-only label matching)
# ─────────────────────────────────────────────────────────
def _collect_pairs_from_soup(soup):
    raw = {}
    candidates = soup.find_all(
        ["span", "label", "dt", "th", "td", "strong", "b"]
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

        # 1) next sibling
        sib = el.find_next_sibling()
        if sib is not None and len(sib.find_all(True)) <= 3:
            vt = sib.get_text(" ", strip=True)
            if vt and _norm(vt) != nk and _norm(vt) not in ALIASES:
                val = vt

        # 2) previous sibling
        if not val:
            prev = el.find_previous_sibling()
            if prev is not None and len(prev.find_all(True)) <= 3:
                vt = prev.get_text(" ", strip=True)
                if vt and _norm(vt) != nk and _norm(vt) not in ALIASES:
                    val = vt

        # 3) sibling <p> inside same parent (vahanx markup)
        if not val:
            par = el.parent
            if par is not None:
                ptag = par.find("p")
                if ptag is not None and ptag is not el:
                    vt = ptag.get_text(" ", strip=True)
                    if vt and _norm(vt) != nk and _norm(vt) not in ALIASES:
                        val = vt

        # 4) direct children of parent
        if not val and el.parent is not None:
            for ch in el.parent.find_all(
                ["p", "span", "dd", "td"], recursive=False
            ):
                if ch is el:
                    continue
                vt = ch.get_text(" ", strip=True)
                if vt and _norm(vt) != nk and _norm(vt) not in ALIASES:
                    val = vt
                    break

        if val:
            val = re.sub(r"\s+", " ", val).strip()[:300]
            if not is_junk_value(val):
                raw.setdefault(lbl, val)
    return raw


def _fields_from_html(html):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "meta", "link", "head"]):
        t.decompose()
    for t in soup.find_all(["footer", "nav", "header", "aside"]):
        t.decompose()
    raw = _collect_pairs_from_soup(soup)
    return canonicalize_fields(raw, allow_unknown=False)


def _fields_from_table(html):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style"]):
        t.decompose()
    fields = {}
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        label = cells[0].get_text(" ", strip=True).rstrip(":").strip()
        nk = _norm(label)
        canon = ALIASES.get(nk)
        if not canon:
            continue
        value = " ".join(
            c.get_text(" ", strip=True) for c in cells[1:]
        ).strip()
        if value and not is_junk_value(value) and _norm(value) != nk:
            fields.setdefault(canon, re.sub(r"\s+", " ", value)[:300])
    return fields


def _looks_blocked(html):
    l = (html or "").lower()
    return ("just a moment" in l) or ("cf-chl" in l) or (
        "attention required" in l and "cloudflare" in l
    )


# ─────────────────────────────────────────────────────────
#  SOURCE 1: VAHANX (Next.js + HTML fallback)
# ─────────────────────────────────────────────────────────
def fetch_vahanx(rc):
    attempts = [
        f"https://vahanx.in/rc-search/{rc}",
        f"https://vahanx.in/rc-search?rc={rc}",
        f"https://vahanx.in/details/{rc}",
    ]
    last = "no attempts"
    headers = {
        "User-Agent": UA_MOBILE,
        "Referer": "https://vahanx.in/",
        "Accept": "text/html,application/xhtml+xml,application/json",
    }
    for url in attempts:
        try:
            r = requests.get(url, headers=headers, timeout=20)
        except requests.exceptions.RequestException as e:
            last = f"{url} → net: {e}"
            continue

        if r.status_code != 200:
            last = f"{url} → HTTP {r.status_code}"
            continue

        html = r.text or ""
        if _looks_blocked(html):
            last = f"{url} → blocked (cloudflare)"
            continue

        nd = _extract_next_data(html)
        if nd is not None:
            fields = _fields_from_json(nd)
            if fields and is_verified_vehicle_record(fields, rc):
                return fields, "vahanx(next-data)"

        fields = _fields_from_html(html)
        if fields and is_verified_vehicle_record(fields, rc):
            return fields, "vahanx(html)"

        last = f"{url} → no verified vehicle record parsed for requested RC"

    return None, last


# ─────────────────────────────────────────────────────────
#  SOURCE 2A: mParivahan public JSON endpoints (best-effort)
# ─────────────────────────────────────────────────────────
MPV_HEADERS = {
    "User-Agent": "okhttp/4.9.3",
    "appVersion": "3.5.1",
    "deviceId": str(uuid.uuid4()),
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def _fetch_mparivahan(rc):
    candidates = [
        ("POST", "https://mparivahan.parivahan.gov.in/mparivahan/api/v1/rc/search",
         {"rcNumber": rc}),
        ("POST", "https://mparivahan.parivahan.gov.in/mparivahan/api/v1/rc-details",
         {"rcNumber": rc}),
        ("GET", f"https://mparivahan.parivahan.gov.in/mparivahan/api/v1/rc/{rc}",
         None),
    ]
    for method, url, body in candidates:
        try:
            if method == "POST":
                r = requests.post(url, json=body, headers=MPV_HEADERS, timeout=15)
            else:
                r = requests.get(url, headers=MPV_HEADERS, timeout=15)
        except requests.exceptions.RequestException:
            continue
        if r.status_code != 200:
            continue
        try:
            j = r.json()
        except Exception:
            continue
        f = _fields_from_json(j)
        if f and is_verified_vehicle_record(f, rc):
            return f, "mparivahan"
    return None, None


# ─────────────────────────────────────────────────────────
#  SOURCE 2B: Parivahan official JSF + captcha (2captcha)
# ─────────────────────────────────────────────────────────
def solve_captcha_2captcha(image_bytes, timeout=90):
    key = (
        os.environ.get("CAPTCHA_API_KEY")
        or os.environ.get("TWOCAPTCHA_KEY")
        or ""
    ).strip()
    if not key:
        return None
    try:
        r = requests.post(
            "https://2captcha.com/in.php",
            data={
                "key": key,
                "method": "base64",
                "body": base64.b64encode(image_bytes).decode(),
                "json": 1,
            },
            timeout=30,
        )
        j = r.json()
        if str(j.get("status")) != "1":
            return None
        cid = j.get("request")
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(5)
            rr = requests.get(
                "https://2captcha.com/res.php",
                params={
                    "key": key, "action": "get",
                    "id": cid, "json": 1,
                },
                timeout=30,
            )
            jj = rr.json()
            if str(jj.get("status")) == "1":
                return str(jj.get("request")).strip()
            if jj.get("request") not in ("CAPCHA_NOT_READY",):
                return None
        return None
    except Exception:
        return None


def _fetch_parivahan_jsf(rc):
    base = "https://parivahan.gov.in/rcdlstatus/vahan/rcDlHome.xhtml"
    s = requests.Session()
    s.headers.update({"User-Agent": UA_DESKTOP})

    try:
        g = s.get(base, timeout=25)
    except requests.exceptions.RequestException as e:
        return None, f"get fail: {e}"
    if g.status_code != 200:
        return None, f"GET HTTP {g.status_code}"

    soup = BeautifulSoup(g.text, "html.parser")

    # pick form that has captcha
    form = None
    for f in soup.find_all("form"):
        if (f.find("img", src=re.compile("captcha", re.I))
                or f.find("input", attrs={"name": re.compile("captcha", re.I)})
                or f.find("input", attrs={"id": re.compile("captcha", re.I)})):
            form = f
            break
    if form is None:
        form = soup.find("form")
    if form is None:
        return None, "no form"

    payload = {}
    rc_field = cap_field = None

    for inp in form.find_all("input"):
        nm = inp.get("name")
        if not nm:
            continue
        t = (inp.get("type") or "text").lower()
        low = " ".join([
            str(inp.get("id") or ""),
            str(nm or ""),
            str(inp.get("placeholder") or ""),
        ]).lower()

        if t == "hidden":
            payload[nm] = inp.get("value") or ""
        elif t == "text":
            if "captcha" in low:
                cap_field = nm
            elif rc_field is None and (
                "rc" in low or "reg" in low or "veh" in low
            ):
                rc_field = nm

    cap_img = None
    for img in form.find_all("img"):
        tagstr = " ".join(
            str(img.get(a) or "") for a in ("src", "id", "alt", "name")
        ).lower()
        if "captcha" in tagstr:
            cap_img = img
            break

    if not rc_field or not cap_field or cap_img is None:
        return None, "captcha form layout changed"

    img_src = cap_img.get("src") or ""
    if not img_src:
        return None, "captcha img src missing"
    img_url = img_src if img_src.startswith("http") else urljoin(base, img_src)

    try:
        ir = s.get(img_url, timeout=20)
        img_bytes = ir.content
    except requests.exceptions.RequestException as e:
        return None, f"captcha img fail: {e}"

    cap_text = solve_captcha_2captcha(img_bytes)
    if not cap_text:
        return None, "captcha solver key missing/failed (set CAPTCHA_API_KEY)"

    payload[rc_field] = rc
    payload[cap_field] = cap_text

    # submit button — prefer one labelled search/submit
    submit_name = None
    fallback_submit = None
    for btn in form.find_all(["button", "input"]):
        bt = (btn.get("type") or "").lower()
        is_submit = (btn.name == "button") or (bt == "submit")
        if not is_submit:
            continue
        nm = btn.get("name")
        if not nm:
            continue
        txt = (btn.get_text(" ", strip=True) or nm).lower()
        if fallback_submit is None:
            fallback_submit = nm
        if any(w in txt for w in ("search", "submit", "get", "show", "check")):
            submit_name = nm
            break
    submit_name = submit_name or fallback_submit
    if submit_name:
        for btn in form.find_all(["button", "input"]):
            if btn.get("name") == submit_name:
                payload[submit_name] = btn.get("value") or ""
                break

    action = form.get("action") or ""
    post_url = urljoin(base, action)

    try:
        p = s.post(post_url, data=payload, timeout=30)
    except requests.exceptions.RequestException as e:
        return None, f"post fail: {e}"

    ptxt = (p.text or "").lower()
    if "invalid captcha" in ptxt:
        return None, "captcha rejected"

    fields = _fields_from_html(p.text or "")
    tf = _fields_from_table(p.text or "")
    for k, v in tf.items():
        fields.setdefault(k, v)

    if fields and is_verified_vehicle_record(fields, rc):
        return fields, "ok"
    return None, "no result on parivahan page"


def fetch_parivahan(rc):
    errs = []
    try:
        f, src = _fetch_mparivahan(rc)
        if f:
            return f, src
    except Exception as e:
        errs.append(f"mparivahan: {e}")

    try:
        f, msg = _fetch_parivahan_jsf(rc)
        if f:
            return f, "parivahan(jsf)"
        if msg:
            errs.append(f"jsf: {msg}")
    except Exception as e:
        errs.append(f"jsf: {e}")

    return None, "; ".join(errs) or "no parivahan source worked"


# ─────────────────────────────────────────────────────────
#  MAIN PIPELINE
# ─────────────────────────────────────────────────────────
def get_vehicle_details(rc_number):
    rc = re.sub(r"[^A-Za-z0-9]", "", (rc_number or "").strip()).upper()
    if len(rc) < 6:
        return {
            "status": "Failed",
            "message": "Invalid RC number.",
            "Developer Info": credits,
        }

    errs = []
    fields = None
    source = None

    f, src = fetch_vahanx(rc)
    if f:
        fields, source = f, src
    else:
        errs.append(f"vahanx: {src}")

    if not fields:
        f2, src2 = fetch_parivahan(rc)
        if f2:
            fields, source = f2, src2
        else:
            errs.append(f"parivahan: {src2}")

    if not fields:
        return {
            "status": "Failed",
            "message": "Vehicle record nahi mila ya source blocked hai. RC check karo ya thodi der baad try karo.",
            "errors": errs,
            "Developer Info": credits,
        }

    structured = build_structured(fields)
    structured["Developer Info"] = {**credits, "Source": source}
    return structured


# ─────────────────────────────────────────────────────────
#  ROUTES
# ─────────────────────────────────────────────────────────
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/details=<path:rc_input>")
def api_fetch(rc_input):
    data = get_vehicle_details(rc_input)
    return Response(
        json.dumps(data, indent=4, ensure_ascii=False),
        mimetype="application/json",
    )


@app.route("/api/rc/<path:rc_input>")
def api_fetch_alt(rc_input):
    data = get_vehicle_details(rc_input)
    return Response(
        json.dumps(data, indent=4, ensure_ascii=False),
        mimetype="application/json",
    )


@app.route("/api")
def api_query():
    rc = (
        request.args.get("rc")
        or request.args.get("rc_number")
        or request.args.get("v")
        or ""
    )
    data = get_vehicle_details(rc)
    return Response(
        json.dumps(data, indent=4, ensure_ascii=False),
        mimetype="application/json",
    )


@app.route("/debug")
def debug_route():
    rc = (request.args.get("rc") or "").strip()
    if not rc:
        return Response(
            json.dumps({"usage": "/debug?rc=DL8CX1234"}, indent=2),
            mimetype="application/json",
        )
    rc = re.sub(r"[^A-Za-z0-9]", "", rc).upper()
    out = {"rc": rc}
    try:
        r = requests.get(
            f"https://vahanx.in/rc-search/{rc}",
            headers={"User-Agent": UA_MOBILE, "Referer": "https://vahanx.in/"},
            timeout=20,
        )
        txt = r.text or ""
        out["vahanx_status"] = r.status_code
        out["vahanx_len"] = len(txt)
        out["has_next_data"] = "__NEXT_DATA__" in txt
        out["blocked"] = _looks_blocked(txt)
        out["snippet"] = txt[:1500]
        nd = _extract_next_data(txt)
        if nd is not None:
            out["next_data_top_keys"] = list(nd.keys())[:20]
            out["parsed_fields"] = _fields_from_json(nd)
    except Exception as e:
        out["vahanx_error"] = str(e)
    return Response(
        json.dumps(out, indent=2, ensure_ascii=False),
        mimetype="application/json",
    )


app = app

if __name__ == "__main__":
    print("Server running on http://0.0.0.0:8080")
    app.run(host="0.0.0.0", port=8080, debug=True)
