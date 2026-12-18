"""Generic VTEX catalog crawler.

Usage: python crawler/vtex.py <source_id> <base_url> <out.jsonl.gz>

Pulls the public category tree, keeps grocery / personal care / cleaning /
baby / pet / beauty / drinks branches, and pages every leaf category through
/api/catalog_system/pub/products/search. Categories over the 2,500-result
window are split by price ranges until each slice fits.
Writes one normalized JSON record per SKU (item) to a gzipped JSONL file.
"""
import gzip, json, re, sys, time, unicodedata
from datetime import datetime, timezone
import requests

KEEP = ["mercado", "despensa", "alimento", "comida", "bebida", "lacteo", "carne", "pollo", "pescado",
        "fruta", "verdura", "panader", "reposter", "congelad", "snack", "pasabocas", "dulce", "chocolat",
        "aseo", "limpieza", "hogar y limpieza", "cuidado personal", "belleza", "cuidado facial", "cuidado capilar",
        "cuidado corporal", "higiene", "bebe", "mascota", "charcuter", "refrigerad", "huevo", "cafe", "te ",
        "cereal", "licor", "vino", "cerveza", "drogueria", "salud", "farmacia", "maquillaje", "perfum", "dermo",
        "proteccion solar", "panal", "papel", "detergente", "desodorante", "cuidado oral", "nutricion", "suplemento",
        "organico", "saludable", "gourmet", "abarrote", "granos", "enlatado", "conserva", "salsa", "aceite",
        "pañal", "pañitos", "toallas", "afeitar", "cuidado del bebe", "alimentacion"]
DROP = ["tecnolog", "celular", "televisor", "moda", "ropa", "calzado", "electrodom", "mueble", "colchon",
        "juguete", "deporte", "vehicul", "llanta", "ferreter", "herramienta", "papeleria", "libro", "instrumento",
        "servicio", "garantia", "recarga", "tarjeta", "bono", "movilidad", "disfraz", "navidad", "jardin",
        "camping", "piscina", "decoracion", "computador", "audio", "consola", "impresora", "maleta", "bolso"]

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (compatible; colombia-product-db/1.0; +https://github.com/Rodantmat/colombia-product-db)",
                  "Accept": "application/json"})
DELAY = 0.6


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return s


def get(url, params=None, tries=5):
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=40)
            if r.status_code in (200, 206):
                time.sleep(DELAY)
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(5 * (i + 1)); continue
            return r
        except requests.RequestException:
            time.sleep(5 * (i + 1))
    return None


def keep_branch(path_names):
    joined = norm(" / ".join(path_names))
    if any(d in joined for d in DROP):
        return False
    return any(k in joined for k in KEEP)


def leaves(tree, path=(), ids=()):
    for n in tree:
        p = path + (n["name"],)
        i = ids + (str(n["id"]),)
        kids = n.get("children") or []
        if kids:
            yield from leaves(kids, p, i)
        else:
            yield "/" + "/".join(i) + "/", p


def total_of(r):
    m = re.search(r"/(\d+)$", r.headers.get("resources", "") or "")
    return int(m.group(1)) if m else None


def search(base, fq, frm, to, extra=None):
    params = [("fq", f) for f in fq] + [("_from", frm), ("_to", to)]
    if extra:
        params += extra
    return get(f"{base}/api/catalog_system/pub/products/search", params)


def slices(base, cat_fq):
    """Yield fq lists, each with <=2500 results, splitting by price if needed."""
    r = search(base, [cat_fq], 0, 0)
    if r is None or r.status_code not in (200, 206):
        return
    n = total_of(r)
    if n is None:  # header missing: page until an empty page (max 2,500)
        try:
            n = 2500 if r.json() else 0
        except ValueError:
            n = 0
    if n == 0:
        return
    if n <= 2500:
        yield [cat_fq], n; return
    stack = [(0, 100_000_000)]
    while stack:
        lo, hi = stack.pop()
        pf = f"P:[{lo} TO {hi}]"
        rr = search(base, [cat_fq, pf], 0, 0)
        c = total_of(rr) if rr is not None else 0
        if not c:
            continue
        if c <= 2500 or hi - lo <= 1:
            yield [cat_fq, pf], c
        else:
            mid = (lo + hi) // 2
            stack += [(lo, mid), (mid + 1, hi)]


def spec_dict(p):
    out = {}
    for name in p.get("allSpecifications") or []:
        v = p.get(name)
        if v is not None:
            out[name] = v
    return out


def records(p, source, base):
    specs = spec_dict(p)
    for it in p.get("items") or []:
        price = None
        seller = None
        try:
            s0 = it["sellers"][0]
            seller = s0.get("sellerName")
            price = s0["commertialOffer"].get("Price")
        except (KeyError, IndexError, TypeError):
            pass
        yield {
            "source": source,
            "source_product_id": p.get("productId"),
            "source_sku_id": it.get("itemId"),
            "ean": (it.get("ean") or "").strip() or None,
            "name": it.get("nameComplete") or p.get("productName"),
            "brand": p.get("brand"),
            "categories": p.get("categories"),
            "link": p.get("link"),
            "images": [im.get("imageUrl") for im in it.get("images") or [] if im.get("imageUrl")],
            "description": p.get("description") or None,
            "specs": specs,
            "measurement_unit": it.get("measurementUnit"),
            "unit_multiplier": it.get("unitMultiplier"),
            "price_cop": price,
            "seller": seller,
            "crawled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }


def main():
    source, base, out = sys.argv[1], sys.argv[2].rstrip("/"), sys.argv[3]
    r = get(f"{base}/api/catalog_system/pub/category/tree/5")
    if r is None or r.status_code != 200:
        print(f"[{source}] category tree unavailable: {getattr(r,'status_code',None)}"); sys.exit(2)
    tree = r.json()
    cats = [(cid, p) for cid, p in leaves(tree) if keep_branch(p)]
    print(f"[{source}] {len(cats)} leaf categories kept")
    seen = set(); n_rec = 0; n_ean = 0
    with gzip.open(out, "wt", encoding="utf-8") as f:
        for i, (cid, path) in enumerate(cats):
            got = 0
            for fq, cnt in slices(base, f"C:{cid}"):
                for frm in range(0, min(cnt, 2500), 50):
                    rr = search(base, fq, frm, frm + 49)
                    if rr is None or rr.status_code not in (200, 206):
                        break
                    try:
                        prods = rr.json()
                    except ValueError:
                        break
                    if not prods:
                        break
                    for p in prods:
                        for rec in records(p, source, base):
                            key = rec["source_sku_id"]
                            if key in seen:
                                continue
                            seen.add(key)
                            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                            n_rec += 1; got += 1
                            if rec["ean"]:
                                n_ean += 1
            print(f"[{source}] {i+1}/{len(cats)} {' > '.join(path)}: +{got} (total {n_rec})", flush=True)
    stats = {"source": source, "base": base, "categories": len(cats), "skus": n_rec, "with_ean": n_ean,
             "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    print(json.dumps(stats))
    with open(out + ".stats.json", "w") as sf:
        json.dump(stats, sf)


if __name__ == "__main__":
    main()
