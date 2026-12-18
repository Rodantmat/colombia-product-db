"""Parse Open Food Facts additives taxonomy (ODbL) into a compact dictionary for cpdb.additives."""
import json, re, sys
src = open(sys.argv[1], encoding="utf-8").read().split("\n\n")
out = []
for block in src:
    lines = [l for l in block.strip().splitlines() if l and not l.startswith("#")]
    names, props = {}, {}
    parent = []
    for l in lines:
        if l.startswith("<"):
            parent.append(l[1:].strip()); continue
        m = re.match(r"^([a-z_]+):([a-z]{2}(?:-[a-z]{2})?):\s*(.*)$", l)
        if m and m.group(1) not in ("en","es","fr","pt") and len(m.group(1))>2:
            props[m.group(1)] = m.group(3).strip(); continue
        m = re.match(r"^([a-z]{2}):\s*(.*)$", l)
        if m:
            names[m.group(1)] = [x.strip() for x in m.group(2).split(",") if x.strip()]
    if "en" not in names or not re.match(r"^E\d", names["en"][0], re.I):
        continue
    code = names["en"][0].upper().replace(" ", "")
    out.append({
        "code": code,
        "ins": re.sub(r"^E", "", code),
        "name_en": names["en"][1] if len(names["en"]) > 1 else code,
        "name_es": names.get("es", [None, None])[1] if len(names.get("es", [])) > 1 else None,
        "synonyms": sorted({s for lang in ("en", "es", "fr", "pt") for s in names.get(lang, [])}),
        "parent": parent[0] if parent else None,
        "classes": [c.strip().replace("en:", "") for c in props.get("additives_classes", "").split(",") if c.strip()],
        "vegan": props.get("vegan"), "vegetarian": props.get("vegetarian"),
        "overexposure_risk": (props.get("efsa_evaluation_overexposure_risk") or "").replace("en:", "") or None,
        "anses_of_interest": props.get("anses_additives_of_interest") == "yes",
        "from_palm_oil": props.get("from_palm_oil"),
        "sweetener": props.get("sweetener") or props.get("non_nutritive_sweetener"),
        "efsa_date": props.get("efsa_evaluation_date"), "efsa_url": props.get("efsa_evaluation_url"),
        "efsa_adi": props.get("efsa_evaluation_adi"),
        "wikidata": props.get("wikidata"),
    })
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False)
print(len(out), "additives;", sum(1 for a in out if a["overexposure_risk"]), "with risk;",
      {r: sum(1 for a in out if a["overexposure_risk"] == r) for r in ("high", "moderate", "no")})
print(out[0]); print([a for a in out if a["code"] == "E250"])
