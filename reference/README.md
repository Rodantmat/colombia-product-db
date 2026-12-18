# Reference data

- `additives.json` — 727 food additives (E/INS numbers) with names (en/es/fr/pt synonyms), functional classes, vegan/vegetarian flags,
  EFSA re-evaluation date/link/ADI and EFSA overexposure-risk level (high/moderate/no). Built by `build_additives.py` from the
  Open Food Facts additives taxonomy (https://github.com/openfoodfacts/openfoodfacts-server, taxonomies/additives.txt),
  licensed ODbL 1.0 — attribution: Open Food Facts contributors. Loaded into `cpdb.additives` by `loader/load_reference.py`.
