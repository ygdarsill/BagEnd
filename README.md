# BagEnd

Every housing society in a city on one map. Pick a budget (buy or rent), BHK, size, must-have amenities, how close the metro or a park should be, and **the smallest bedroom you can live with**. The societies that fit light up.

Made for Windows. It works the same on macOS and Linux. It is a personal project inspired by [kairothq/flat-finder](https://github.com/kairothq/flat-finder), used with permission. The code here is a fresh rewrite.

**Current focus: Bengaluru only.** The other cities are already set up in `data/cities.json` and can be added one at a time later with the same command (`py bagend.py city <id>`). Nothing else needs to change.

| City | Id(s) in `data/cities.json` | Order |
|---|---|---|
| Bengaluru | `bangalore` | 1 |
| Hyderabad | `hyderabad` | 2 |
| Mumbai MMR | `mumbai`, `thane`, `navi-mumbai` | 3 |
| Gurugram | `gurgaon` | 4 |
| Rest of Delhi NCR | `delhi`, `noida`, `greater-noida`, `ghaziabad`, `faridabad` | 5 |
| Kolkata | `kolkata` | 6 |
| Ranchi | `ranchi` | 7 |

## What the colours mean

- **Green**: matches everything you asked for.
- **Amber**: likely. The bedrooms read so far fit, but not every bedroom has been read.
- **Grey**: the bedrooms have not been checked yet. This is neither a pass nor a fail. It only appears when you set a bedroom size.
- **Dark**: does not match.

Prices with **~** are estimates. The card shows how each one was worked out, for example "rent = price × 2.4% / 12, the rental yield measured in Whitefield". All other numbers come from live Magicbricks listings or the developer's price. Tower shapes marked "approximate" are drawings, not data.

## Setup on Windows (once)

1. Get the code: either `git clone https://github.com/ygdarsill/BagEnd.git`, or download the ZIP from GitHub (Code, then Download ZIP) and unzip it. Git is not needed to run BagEnd.
2. In **PowerShell**, from the BagEnd folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
   ```
   It keeps things local where it can:
   - **Global, only if missing:** Python and Node.js.
   - **Local:** pytest and Pillow go into `.venv\`, and website packages go into `web\node_modules\`.
   - **Optional switches:** add `-Ocr` to also install Tesseract (only needed for `bagend.py ocr`), or `-Git` to install Git.
3. Running BagEnd itself needs no packages, so plain `py bagend.py ...` works with your normal Python.

## Build a city

```powershell
py bagend.py city bangalore
```

This runs three steps, which you can also run on their own:

| Step | Command | Time (Bengaluru-size city) | Output |
|---|---|---|---|
| 1. Crawl Magicbricks | `py bagend.py crawl bangalore` | 1 to 3 hours | `pipeline/out/bangalore/projects.json` |
| 2. OpenStreetMap | `py bagend.py osm bangalore` | 5 to 20 min | outlines, parks, metro and schools |
| 3. Build | `py bagend.py build bangalore` | under 1 min | `web/public/data/bangalore*.json` + CSVs |

- **Safe to stop.** Press Ctrl+C at any time and run the same command again. Every downloaded page is cached in `pipeline/cache/`.
- **Polite.** One request per second. If Magicbricks starts refusing (HTTP 403 or 429, or a captcha), the run stops and tells you. Wait a few hours and run it again. Don't try to work around it.
- **Fresh prices later.** `py bagend.py refresh bangalore` clears that city's cache. Then run `city` again. Once a month is plenty.
- Adding a city later: `py bagend.py city hyderabad` (several at once also works: `py bagend.py city hyderabad mumbai`)
- See what's configured and built: `py bagend.py cities`

If step 1 says "No projects found", the Magicbricks name for that city is wrong. Open `https://www.magicbricks.com/residential-projects-in-<name>-nprid` in a browser, find the right name, and fix `magicbricks` in `data/cities.json`.

## Look at it

```powershell
cd web
npm run dev
```
Open http://localhost:5173. Press `/` to search. Every filter is saved in the address bar, so you can bookmark or share a search.

## Bedroom sizes

Portals list unit sizes but not room sizes. BagEnd gets room sizes in two ways. Each unit on a card says which one was used:

1. **Checked by hand (most trusted).** Read the bedroom sizes from the builder brochure or the state RERA filing and add them to `data/verified/<city>.json`. Copy the format from `data/verified/_example.json`. Write sizes exactly as printed (`12'10"x16'4"` or `3350x3750` mm), and include the source link and page. Then run `py bagend.py build <city>`.
2. **OCR of floor plan images (free, automatic, less sure):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -Ocr   # once: installs Tesseract
   .venv\Scripts\python bagend.py ocr bangalore --limit 200   # .venv has Pillow; try a sample first
   py bagend.py build bangalore
   ```
   Tesseract reads each Magicbricks floor plan and pairs each "BEDROOM" label with the size printed under it. A plan only counts as fully read when it finds exactly as many bedrooms as the BHK. OCR makes mistakes, so spot-check a few results against the plan images.

RERA portals for room-size research:

| Area | RERA portal |
|---|---|
| Bengaluru | rera.karnataka.gov.in |
| Hyderabad | rera.telangana.gov.in |
| Mumbai MMR | maharera.maharashtra.gov.in |
| Gurugram and Faridabad | haryanarera.gov.in |
| Delhi | rera.delhi.gov.in |
| Noida, Greater Noida, Ghaziabad | up-rera.in |
| Kolkata | rera.wb.gov.in |
| Ranchi | jharera.jharkhand.gov.in |

## Put it online (Cloudflare Pages, free)

```powershell
cd web
npx wrangler login        # once, opens your browser
npm run deploy            # builds and uploads to https://bagend.pages.dev
```
To use your own domain: in Cloudflare, open Workers & Pages, then bagend, then Custom domains. Cloudflare Pages refuses files over 25 MiB, and the build warns you if a city gets close. If you'd rather not make your data public, protect the site with Cloudflare Access (free for up to 50 users).

## Downloads

- `web/public/data/<city>-societies.csv`: one row per society (prices per BHK, estimate flags, rating, amenities, metro and park distance, links). It opens directly in Excel.
- `web/public/data/<city>-units.csv`: one row per unit type, with bedroom sizes and where they came from.
- The **Export CSV** button on the site downloads whatever your current filters match.

## Tests

```powershell
.venv\Scripts\python -m pytest -q tests
cd web; npx vitest run
```

## How it is put together

```
bagend.py              command line: crawl / osm / build / ocr / city / refresh
data/cities.json       cities: Magicbricks name, map box [south, west, north, east], centre, zoom, group
data/verified/         hand-checked bedroom sizes per city
pipeline/
  fetch.py             polite cached HTTP (1 request/s, retries, stops on captcha or 403/429)
  magicbricks.py       reads the JSON embedded in Magicbricks list and project pages
  crawl.py             step 1
  osm.py               step 2: residential areas, building outlines near projects (batched), places nearby
  build.py             step 3: dedupe phases, type, prices and estimates, rooms, nearby, shapes, CSV
  pricing.py           listing medians, typo flags, rental-yield estimates
  rooms.py             room sizes as printed -> feet (ft-in, mm, m)
  plan_ocr.py          Tesseract floor plan reader
  verified.py          hand-checked rows
web/                   Vite + MapLibre site (no framework); filters.js holds all the matching rules
```

Rules the code follows: never invent a data number (unknown stays empty), label every estimate, keep a source link for every number, and crawl politely.

## Sources

Magicbricks project pages (projects, listings, ratings, reviews), OpenStreetMap contributors (ODbL: outlines and places), CARTO and Esri (basemaps), builder brochures and state RERA filings (hand-checked rows).
