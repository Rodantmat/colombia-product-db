"""Own label reader (no paid AI): OCR (Tesseract spa+eng for text, RapidOCR boxes for table layout) + rule parser.
Extracts ingredients, allergen statements (contains / may contain), sanitary registration, warning seals, claims,
nutrition per 100 g/ml and per serving (inline text form and two-column table form), serving size, net quantity.
Usage (library): parse_image(path_or_bytes) -> dict ; CLI: python ocr_reader.py img1.jpg [img2 ...]
"""
import re
import sys
import unicodedata

import cv2
import numpy as np
import pytesseract

try:
    from rapidocr_onnxruntime import RapidOCR
    _RAPID = RapidOCR()
except Exception:  # table parsing degrades to text-only
    _RAPID = None


def strip_acc(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def load(img):
    if isinstance(img, (bytes, bytearray)):
        a = cv2.imdecode(np.frombuffer(img, np.uint8), cv2.IMREAD_COLOR)
    else:
        a = cv2.imread(img)
    if a is None:
        return None
    h, w = a.shape[:2]
    s = 2000 / max(h, w)
    return cv2.resize(a, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)


def ocr_text(a):
    g = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
    txt = pytesseract.image_to_string(g, lang="spa+eng", config="--psm 3")
    # white-on-dark labels: also try inverted and keep the richer result
    inv = pytesseract.image_to_string(255 - g, lang="spa+eng", config="--psm 3")
    return txt if len(re.findall(r"[a-zA-Z]{3,}", txt)) >= len(re.findall(r"[a-zA-Z]{3,}", inv)) else inv


# ---------------------------------------------------------------- nutrient vocabulary
NUTR = [  # key, regex on accent-free lowercase label
    ("energy_kcal", r"calor[i1]as|energ[i1]a|kcal|calories"),
    ("fat_g", r"grasa total|grasa(?! sat| trans| mono| poli)|total fat|lipidos|fat\b"),
    ("saturated_fat_g", r"saturad|sat\.? fat|grasa sat"),
    ("trans_fat_g", r"trans"),
    ("carbohydrates_g", r"carbohidrato|carb\.|hidratos de carbono|carbohydrate"),
    ("fiber_g", r"fibra|fiber|fibre"),
    ("sugars_g", r"azucares totales|azucar(?!es anad)|total sugars|sugars"),
    ("added_sugars_g", r"anadid|added sugar"),
    ("protein_g", r"prote[i1]na|protein"),
    ("sodium_mg", r"sodio|sodium"),
    ("polyols_g", r"polialcohol|sugar alcohol"),
    ("cholesterol_mg", r"colesterol|cholesterol"),
]
NUM = r"(?P<lt><\s*)?(?P<v>\d{1,4}(?:[.,]\d{1,3})?)\s*(?P<u>mg|g|kcal|kj|ug|µg|mcg)?"


def to_num(s):
    s = s.replace(",", ".")
    if s.count(".") > 1:
        s = s.replace(".", "", s.count(".") - 1)
    try:
        return float(s)
    except ValueError:
        return None


def norm_unit(key, val, unit):
    if val is None:
        return None
    unit = (unit or "").lower()
    if key.endswith("_mg"):
        return val * 1000 if unit == "g" else val
    if key.endswith("_g"):
        return val / 1000 if unit == "mg" else val
    if key == "energy_kcal" and unit == "kj":
        return round(val / 4.184, 1)
    return val


def parse_inline(txt):
    """'Información Nutricional (100 g): Calorías 292 kcal, Grasa 20 g, ...' and the (porción) twin."""
    t = strip_acc(txt).lower().replace("\n", " ")
    out = {}
    m100 = re.search(r"(informacion nutricional|nutrition facts)\s*\(?\s*(100\s*(g|ml)|por 100)", t)
    mpor = re.search(r"(informacion nutricional|nutrition facts)\s*\(?\s*porci", t)
    segs = []
    if m100:
        end = mpor.start() if mpor and mpor.start() > m100.start() else len(t)
        segs.append(("per_100", t[m100.end():end][:600]))
    if mpor:
        segs.append(("per_serving", t[mpor.end():][:600]))
    for name, seg in segs:
        d = {}
        for key, rx in NUTR:
            m = re.search(r"(" + rx + r")[^0-9<]{0,20}" + NUM, seg)
            if m:
                v = norm_unit(key, to_num(m.group("v")), m.group("u") or ("mg" if key.endswith("_mg") else "g"))
                if v is not None:
                    d[key] = v
        if len(d) >= 3:
            out[name] = d
    return out


def parse_table(a):
    """Two-column table ('Por 100 g' | 'Por porción') using RapidOCR boxes: match label rows to numbers by y,
    pick the number under the per-100 column header by x."""
    if _RAPID is None:
        return {}
    res, _ = _RAPID(a)
    if not res:
        return {}
    boxes = []
    for pts, text, conf in res:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        boxes.append(dict(t=strip_acc(text).lower(), x=(min(xs) + max(xs)) / 2, y=(min(ys) + max(ys)) / 2,
                          h=max(ys) - min(ys), x0=min(xs), x1=max(xs)))
    col100 = [b for b in boxes if re.search(r"100\s*(g|ml)|per 100|por 100", b["t"])]
    colpor = [b for b in boxes if re.search(r"porcion|serving", b["t"]) and not re.search(r"numero|tamano|size|servings", b["t"])]
    if not col100:
        return {}
    x100 = col100[0]["x"]
    xpor = colpor[0]["x"] if colpor else None
    out100, outpor = {}, {}
    for key, rx in NUTR:
        labs = [b for b in boxes if re.search(rx, b["t"]) and not re.match(r"^[<\d]", b["t"])]
        for lab in labs[:1]:
            row = [b for b in boxes if abs(b["y"] - lab["y"]) < max(lab["h"], 18) * 0.8 and b["x0"] > lab["x0"] and b is not lab]
            nums = []
            for b in row:
                m = re.search(NUM, b["t"])
                if m and m.group("v"):
                    nums.append((b["x"], norm_unit(key, to_num(m.group("v")), m.group("u") or ("mg" if key.endswith("_mg") else "g"))))
            # numbers glued inside the label box itself (e.g. 'sodio 231mg')
            m = re.search(rx + r"[^0-9]{0,15}" + NUM, lab["t"])
            if m and not nums and m.group("v"):
                nums.append((x100, norm_unit(key, to_num(m.group("v")), m.group("u") or ("mg" if key.endswith("_mg") else "g"))))
            if nums:
                n100 = min(nums, key=lambda n: abs(n[0] - x100))
                out100[key] = n100[1]
                if xpor is not None:
                    npor = min(nums, key=lambda n: abs(n[0] - xpor))
                    if npor is not n100:
                        outpor[key] = npor[1]
    r = {}
    if len(out100) >= 3:
        r["per_100"] = out100
    if len(outpor) >= 3:
        r["per_serving"] = outpor
    return r


STOP = r"(contiene\b|puede contener|registro|reg\.? san|notificaci|fabricado|elaborado|importado|distribuido|conservese|consumase|" \
       r"informacion nutricional|nutrition|modo de|preparaci|lote|vence|industria colombiana|mantengase|advertencia|ingredients:)"


def parse_text(txt):
    raw = " ".join(txt.split())
    t = strip_acc(raw).lower()
    out = {}
    m = re.search(r"ingredientes?\s*[:;.]?\s*", t)
    if m:
        rest = raw[m.end():m.end() + 1500]
        e = re.search(STOP, strip_acc(rest).lower())
        ing = rest[:e.start()] if e else rest[:600]
        ing = ing.strip(" .,:;")
        if len(ing) >= 8:
            out["ingredients"] = ing
    m = re.search(r"contiene\s*:?\s*([a-z ,y]{3,80}?)\.", t)
    if m:
        out["allergens_contains"] = [x.strip() for x in re.split(r",| y ", m.group(1)) if x.strip()]
    m = re.search(r"(puede contener( trazas de)?|elaborado en una planta (que|donde)[^.]{0,40}(procesa|usa|maneja)|se procesa en una planta que usa|"
                  r"manufacturado en una planta que procesa)\s*([^.]{3,160})\.", t)
    if m:
        out["allergens_traces"] = [x.strip() for x in re.split(r",| y ", m.group(5)) if x.strip()][:12]
    m = re.search(r"\b((?:rsa|nsa|rsaa|nsaa|psa|rsia|nsoc|nsoh|nsob|sd|invima)\s*[-]?\s*[a-z]?\d{2,8}(?:[-\s]\d{2,8})?(?:[-\s](?:\d{4}|\d{2}[a-z]{2}|[a-z]{2}))?(?:-r\d)?)\b", t)
    if m:
        out["registro_sanitario"] = m.group(1).upper().replace(" ", "")
    seals = re.findall(r"exceso en\s+(sodio|azucares|grasas saturadas|grasas trans)", t)
    if "contiene edulcorante" in t:
        seals.append("contiene edulcorante")
    if seals:
        out["warning_seals"] = sorted({("exceso en " + s) if not s.startswith("contiene") else s for s in seals})
    m = re.search(r"(cont(?:enido)?\.?\s*neto|peso neto|net wt)\s*:?\s*(\d+[.,]?\d*)\s*(kg|g|ml|l|oz)\b", t)
    if m:
        out["net_quantity"] = f"{m.group(2)} {m.group(3)}"
    m = re.search(r"(tamano de (la )?porcion|porcion|serving size)\s*:?\s*([^,;]{0,40}?\(?\s*(?:aprox\.?\s*)?(\d+[.,]?\d*)\s*(g|ml)\)?)", t)
    if m:
        out["serving_size"] = m.group(3).strip()
        out["serving_g"] = to_num(m.group(4))
    m = re.search(r"(porciones por envase|numero de porciones|servings? per container|porciones)\s*:?\s*(aprox\.?\s*)?(\d+[.,]?\d*)", t)
    if m:
        out["servings_per_pack"] = to_num(m.group(3))
    claims = re.findall(r"(sin gluten|gluten free|sin lactosa|libre de lactosa|deslactosad\w*|sin azucar(?: anadida)?|sin sellos|sin conservantes|"
                        r"sin colorantes?(?: artificiales)?|sin edulcorantes?|sin soya|kosher|kasher|halal|organico|vegano|vegan|"
                        r"apto para diabeticos|free of:?[^.]{0,80}|libre de [a-z ]{3,30})", t)
    if claims:
        out["claims"] = sorted(set(c.strip() for c in claims))[:20]
    return out


def parse_image(img):
    a = load(img)
    if a is None:
        return {"error": "unreadable"}
    txt = ocr_text(a)
    out = parse_text(txt)
    nut = parse_inline(txt)
    if "per_100" not in nut:
        tab = parse_table(a)
        for k, v in tab.items():
            nut.setdefault(k, v)
    if nut.get("per_100"):
        out["nutrition_per_100"] = nut["per_100"]
    if nut.get("per_serving"):
        out["nutrition_per_serving"] = nut["per_serving"]
    if "nutrition_per_100" not in out and out.get("nutrition_per_serving") and out.get("serving_g"):
        f = 100.0 / out["serving_g"]
        out["nutrition_per_100"] = {k: round(v * f, 2) for k, v in out["nutrition_per_serving"].items()}
        out["per_100_derived_from_serving"] = True
    out["label_visible"] = bool(out.get("ingredients") or out.get("nutrition_per_100") or out.get("registro_sanitario"))
    out["ocr_chars"] = len(txt)
    out["ocr_text"] = " ".join(txt.split())[:4000]
    return out


if __name__ == "__main__":
    import json
    for p in sys.argv[1:]:
        r = parse_image(p)
        r.pop("ocr_text", None)
        print("=====", p)
        print(json.dumps(r, ensure_ascii=False, indent=1))
