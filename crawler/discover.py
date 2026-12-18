"""Probe candidate stores for a crawlable public catalog (VTEX / Shopify / WooCommerce), checking robots.txt first.
Never retries around blocks; a 403/429/challenge is reported and the site is skipped. 1 request per second.
Usage: python crawler/discover.py candidates.txt out.json   (one domain per line)
"""
import json, re, sys, time, urllib.request, urllib.robotparser

UA = "colombia-product-db/1.0 (+https://github.com/Rodantmat/colombia-product-db)"
PROBES = {"vtex": "/api/catalog_system/pub/category/tree/1", "shopify": "/products.json?limit=2",
          "woocommerce": "/wp-json/wc/store/v1/products?per_page=2"}


def get(url):
    time.sleep(1)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/plain,*/*"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read(400000).decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, "", url
    except Exception as e:
        return None, type(e).__name__, url


out = []
for dom in [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")]:
    base = "https://" + dom
    rec = {"domain": dom, "platform": None, "robots_ok": None, "status": None, "note": ""}
    st, body, final = get(base + "/")
    rec["status"] = st
    if st != 200 or "Just a moment" in body or "cf-chl" in body:
        rec["note"] = f"home {st} {body[:40] if st is None else ''}".strip()
        out.append(rec); print(rec, flush=True); continue
    base = re.match(r"https?://[^/]+", final).group(0)
    rb = urllib.robotparser.RobotFileParser()
    rst, rbody, _ = get(base + "/robots.txt")
    rb.parse(rbody.splitlines() if rst == 200 else [])
    for plat, path in PROBES.items():
        if not rb.can_fetch(UA, base + path) or not rb.can_fetch("*", base + path):
            rec["note"] += f" robots-disallows-{plat}"; continue
        st, body, _ = get(base + path)
        try:
            j = json.loads(body)
        except Exception:
            continue
        if plat == "vtex" and isinstance(j, list) and j and "id" in j[0]:
            rec.update(platform="vtex", sample=[c.get("name") for c in j[:12]])
        elif plat == "shopify" and isinstance(j, dict) and "products" in j:
            p = j["products"]
            rec.update(platform="shopify", sample=[x.get("title") for x in p[:2]],
                       barcode=[v.get("barcode") for x in p[:2] for v in x.get("variants", [])][:3])
        elif plat == "woocommerce" and isinstance(j, list) and j and "sku" in j[0]:
            rec.update(platform="woocommerce", sample=[x.get("name") for x in j[:2]], sku=[x.get("sku") for x in j[:2]])
        if rec["platform"]:
            break
    rec["robots_ok"] = "ClaudeBot" not in rbody and "GPTBot" not in rbody or rb.can_fetch("ClaudeBot", base + "/")
    rec["base"] = base
    out.append(rec); print(rec, flush=True)
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
