# Daily ledger

Upload two pub ledger photos in either order. OpenAI transcribes them, Python checks the calculations and Playwright compares consumption with FruitSys.

## Setup

From the repository root with Python 3.10+ and a POSIX shell, run

```sh
cd fruitsys_agent
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
chmod 600 .env
```

Set `OPENAI_API_KEY`, `REPORT_USERNAME` and `REPORT_PASSWORD` in `.env`. For photo checks alone, set `report.enabled` to `false` in `config.json`.

## Start locally

From `fruitsys_agent/`, run

```sh
.venv/bin/python -m playwright install chromium --only-shell
.venv/bin/gunicorn app:app
```

Open the address printed by Gunicorn. From the repository root, use `fruitsys_agent/.venv/bin/gunicorn --chdir fruitsys_agent app:app`.

## Deployment

For https://stand.zoldangyalvendeglo.hu/, preserve the Host header, allow 25 MB uploads and restrict access to staff. The app has no login. Photos go to OpenAI and incur API charges.

Set Gunicorn options on the command line. Use `--preload` with multiple workers to share the session key. Allow time for two AI requests and FruitSys, for example `--timeout 1200` and Nginx `proxy_read_timeout 1250s;`.

### Playwright on Ubuntu or Debian

Replace `YOUR_SERVICE_NAME` with the systemd unit. Confirm its service account before installing Chromium.

```sh
cd /var/zoldangyal/fruitsys_agent
SERVICE=YOUR_SERVICE_NAME
SERVICE_USER=$(systemctl show "$SERVICE" --property=User --value)
echo "$SERVICE_USER"
sudo .venv/bin/python -m playwright install-deps chromium
sudo -u "$SERVICE_USER" -H .venv/bin/python -m playwright install chromium --only-shell
```

Use the same browser cache as the service. Verify Chromium and restart Gunicorn.

```sh
sudo -u "$SERVICE_USER" -H .venv/bin/python - <<'PY'
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    print(browser.version)
    browser.close()
PY
sudo systemctl restart "$SERVICE"
```

If FruitSys data is missing, check the logs and Node libraries.

```sh
sudo journalctl -u "$SERVICE" -n 50 --no-pager --full
ldd .venv/lib/python*/site-packages/playwright/driver/node | grep 'not found'
```

If `libatomic.so.1` is missing, run `sudo apt install libatomic1` and retry.

## Ledger settings

Edit `config.json` for the model, prompt, aliases, units and bottle sizes. Bottled wine uses 0.75 L bottles, so `2,35` means 1.85 L.

- Transactions before 04:00 Budapest time count toward the previous day. Adjust `report.day_cutoff_hour` as needed.
- Lemonade, Hugo and Mojito use Termék forgalom for the sheet date. Other drinks use Tranzakció lista.
- Turn off “Csak jelentős eltérések” to see smaller differences. Rows with zero consumption on both sides stay hidden.

Edit `significance.json` to adjust the filter. It hides a row if either rule applies.

- The smaller consumption exceeds `ratio_percent` percent of the larger one. At 65, 9 vs 10 is hidden and 13 vs 20 stays visible unless a unit allowance applies.
- The absolute difference is at most the allowance in `tolerances`. Defaults are 1 piece (`db`), 3 cl or 1 dl. Use the pricing unit from `config.json`. Units without an allowance have zero tolerance.

The displayed percentage still uses FruitSys as its reference. Rows with unavailable comparisons stay visible.

Run tests from `fruitsys_agent/` with `.venv/bin/python -m unittest -v`.
