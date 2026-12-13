# Daily ledger

## Start the backend

After setup, run this command from the repository root.

```sh
fruitsys_agent/.venv/bin/gunicorn --chdir fruitsys_agent app:app
```

Pass the bind address, port and other Gunicorn options on the command line. Allow enough time for both image requests and FruitSys. If using multiple workers, use `--preload` so they share the Flask session key. Open the address printed by Gunicorn. Press Ctrl+C to stop the server.

## First-time setup

Run locally from this directory with Python 3.10 or later.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium --only-shell
cp -n .env.example .env
chmod 600 .env
.venv/bin/gunicorn app:app
```

Fill in the ignored .env file and restart after changing secrets. For photo checks alone set report.enabled to false. Use a read-only FruitSys account for comparison. Photos leave the computer for OpenAI processing and API charges apply. The application does not archive uploads. FruitSys credentials are used by the local browser only.

## Deployment

The production URL is https://stand.zoldangyalvendeglo.hu/. Flask accepts this hostname, localhost and 127.0.0.1. When using an HTTPS reverse proxy, preserve the original Host header and keep Gunicorn reachable only by the proxy. Allow uploads up to 25 MB and set the proxy timeout to accommodate both image requests and the FruitSys lookup.

The app has no user login. Restrict access to authorized staff before exposing it publicly. Anyone with access can submit photos, incur OpenAI charges and query FruitSys through the configured account.

## Photo order

Upload the two sheets in either order. The app identifies the spirits and beer sheets from their product names and displays spirits first. Each sheet retains its original photo number, subtotal and row order. If identification is uncertain, the app keeps upload order.

Product matching ignores accents, punctuation, spacing and case. The aliases in config.json include the assumed matches Üveges üdítő → Coca Cola termékek and Magony mézes → Mézes pálinka. Adjust them if your inventory uses different products.

## Ledger settings

Edit config.json to change the model, prompt, or units. Each upload makes two independent OpenAI transcription requests, one per photo. The model copies the eight columns, date and subtotal. Both responses must contain rows before the app interprets either table or contacts FruitSys. Python reads each product’s stock and pricing units from the units map in config.json. Unrecognized units are flagged for review. Python checks opening plus delivery against the stock total, subtracts closing stock to verify consumption and checks the monetary value. The table follows the paper rows, including repeated names. FruitSys-only products are omitted. Rows with zero consumption on both sides are hidden after validation. If FruitSys is unavailable, all sheet rows remain visible. Missing matches in a successful report show zero and “Not found”. Failed lookups, incompatible units and ambiguous matches show a dash. Verify the readings before acting on discrepancies. A match does not prove that the extraction was correct.

Volumes are converted to litres and counts to db. Bottled wine defaults to 0.75 L per bottle. The bottle_litres map allows product overrides. For example, {"*": "0.75", "Example magnum": "1.5"} uses a 750 ml default. Omit the wildcard to require an explicit size. In a wine_stock row 2.35 means two bottles plus 350 ml. Use wine_stock as the source unit only for mixed bottle values. Aliases map photo names to website names. Different units and repeated names are kept separate for review.

## FruitSys setup

The app reads the handwritten date from either photo. For month and day alone, it infers the most recent occurrence using Budapest time. Missing or conflicting dates block comparison.

The local Playwright browser signs in with REPORT_USERNAME and REPORT_PASSWORD, opens Raktárkezelés → Fogyás leírása and waits for its automatic form submission. Set report.refresh to false to skip this step. It then opens Tranzakció lista, searches the date-sorted pages for Fogyás, expands the matching transaction and reads all detail rows from the Kendo grid. If no match is available, the photo calculations remain visible.

FruitSys units üveg, csésze, adag and db are treated as counts. Unrecognized packages are left separate. Configure aliases in config.json to match ingredient names to the handwritten labels. Confirm that ingredient units and recipes are comparable before interpreting a difference.

Run tests with `.venv/bin/python -m unittest -v`. The tests use fake service responses.

## After-midnight closings

FruitSys transactions from midnight through 03:59:59 Budapest time belong to the previous trading day. For example, a December 12 closing at 00:20 matches the December 11 sheet. The date on the sheet stays unchanged. Set `report.day_cutoff_hour` in `config.json` to an integer from 0 to 23 to adjust the cutoff. Zero restores calendar-day matching. Multiple matches for one trading day are flagged for review.

## Cocktail and lemonade sales

For LIMONÁDÉ, HUGO and MOJITO the browser opens Lekérdezések → Termék forgalom in Munkanap mode and selects the sheet date directly. The after-midnight cutoff only applies to transaction timestamps. Each mapping in report.sales_categories uses the category quantity once, including all flavours, without adding the product rows again. A missing category in a loaded report counts as zero. If either report fails, its quantities stay unavailable while the other report remains usable.

## Report filter

On `/`, the “Legalább 35% eltérés” switch starts on. It hides differences below 35% in either direction before rounding. Undefined percentages stay visible. Switch it off to see all rows except those with zero consumption on both sides. Switching is local to the browser and leaves the full sheet totals unchanged.
