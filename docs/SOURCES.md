# Sources

Candidate list lives in `sources/sources.json`. Each crawl run probes every candidate; the probe result is saved in `docs/stats/latest_vtex.json`.

| Platform | Crawler | Status |
|---|---|---|
| VTEX (Éxito, Carulla, Olímpica?, Jumbo?, Metro?, pharmacies…) | `crawler/vtex.py` | Éxito confirmed 2026-12-18 (public catalog API: EAN, brand, categories, 2 images/item) |
| Non-VTEX stores (D1, Ara, Alkosto, Farmatodo, Cruz Verde, PriceSmart, Rappi…) | to build per platform | pending |
| Open Food Facts (Colombia + world, for EAN overlap) | bulk dump | pending |
| Brand websites (Nutresa, Alpina, Colombina, Postobón, Unilever, P&G, Colgate…) | to build | pending |

Rules: polite rate (~1.5 req/s per site), public pages/APIs only, no logins. Facts are extracted; photos are referenced by link, not republished.
