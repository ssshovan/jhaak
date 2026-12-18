# Jhaak – Group Buying Platform

*Jhaak e kino, kom e kino* (buy in a flock, pay less).
CSE471 Lab Project, Section 03, Group 04.

| Member | ID | GitHub |
|---|---|---|
| Shadman Sakib Shovan | 23301530 | [@ssshovan](https://github.com/ssshovan) |
| Khan Areeb Ahmed | 23301412 | [@masterwhiff6982](https://github.com/masterwhiff6982) |
| Md. Tanzimul Islam | 22201287 | [@Tanzim2002](https://github.com/Tanzim2002) |

**Stack:** Python 3.11, Flask, Jinja, Bootstrap 5, MySQL (Flask-SQLAlchemy + Flask-Migrate).

---

## Run it on your PC

1. Start **MySQL** from the XAMPP Control Panel and create the database (phpMyAdmin → New → `jhaak_db`, collation `utf8mb4_unicode_ci`). Use a new, empty database: Flask-Migrate manages every table in it and would try to drop tables it does not know.
2. In a terminal inside this folder:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
```

3. Open `.env`, set a `SECRET_KEY`, and check `DATABASE_URL` (add `:3307` after `localhost` if your XAMPP MySQL uses port 3307).
4. Create the tables and start the app:

```powershell
flask --app run.py db upgrade
python run.py
```

Open http://127.0.0.1:5000

---

## Host it online (free)

Render runs the app, TiDB Cloud holds the database (MySQL compatible), Cloudinary keeps product images.

| Render setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt` |
| Start command | `flask --app run.py db upgrade && gunicorn run:app --workers 1 --threads 8 --timeout 120` |
| Environment | `PYTHON_VERSION=3.11.9`, `SECRET_KEY`, `DATABASE_URL`, `CLOUDINARY_URL`, and the Stripe, Telegram and Gemini settings from `.env` |

- Keep **1 worker**: the deal-closing job runs inside the app, and 2 workers would run it twice.
- `DATABASE_URL` looks like `mysql+pymysql://USER:PASSWORD@HOST:4000/jhaak_db`. Encryption is switched on automatically for TiDB Cloud.

## Project structure (MVC)

```
run.py               start the app
config.py            settings, read from .env
migrations/          database schema history (Flask-Migrate)
app/
  __init__.py        create_app(): connects extensions, registers blueprints
  extensions.py      db, migrate, login_manager, csrf
  models/       (M)  one file per table
  templates/    (V)  base.html + one folder per feature
  routes/       (C)  one Blueprint per feature
  forms/             form fields + validation
  services/          business logic and external APIs
  utils/             small helpers (decorators, ...)
  static/            css, js, images
```

## Where to change what

| I want to... | Change this |
|---|---|
| add a column to a table | the model in `app/models/`, then `flask --app run.py db migrate -m "msg"` and `flask --app run.py db upgrade` |
| add a field to a form | the form class in `app/forms/` and the template that shows it |
| add a new page / URL | a function with `@bp.route(...)` in `app/routes/<feature>.py` + a template |
| change the navbar or footer | `app/templates/partials/_navbar.html`, `app/templates/base.html` |
| change colours, fonts, radius | `app/static/css/jhaak.css` (`:root` tokens, same names as the Figma variables `--jh-*`) |

### Products and catalog (Module 1 – Shovan)

| I want to... | Change this |
|---|---|
| add a product field (e.g. brand) | `Product` in `app/models/product.py` → migrate → `ProductForm` in `app/forms/product_forms.py` → `_fill_from_form()` in `app/services/product_service.py` → `templates/seller_products/form.html` (+ card/detail to show it) |
| add a category | a new migration with `op.bulk_insert(...)` (see the first products migration) |
| change the image limit or allowed types | `MAX_IMAGES_PER_PRODUCT`, `ALLOWED_EXTENSIONS` in `app/services/image_service.py` |
| change tag rules | `normalize_tags()`, `MAX_TAGS` in `app/services/product_service.py` |
| add a catalog filter | in `app/services/catalog_service.py`: add the key in `read_filters()`, `filters_to_args()`, `remove_filter()`, `filter_chips()`, then the `WHERE` in `build_query()`; add the input to the sidebar in `templates/catalog/index.html` |
| add a sort option | the `SORTS` dict in `app/services/catalog_service.py` |
| change products per page | `PER_PAGE` in `app/services/catalog_service.py` |
| change the product card | `templates/partials/_product_card.html` (used by catalog, home and related products) |

### Group deals (Module 2 – Shovan)

| I want to... | Change this |
|---|---|
| change a deal rule (group size, deadline range, tier checks) | `check_deal()` and the constants at the top of `app/services/deal_service.py` |
| allow more than 3 tiers | `MAX_TIERS` in `deal_service.py` + add `tier4_buyers` / `tier4_price` to `DealForm` in `app/forms/deal_forms.py` |
| change how the current price / progress is worked out | the properties on `Deal` in `app/models/deal.py` (`current_tier`, `next_tier`, `progress_percent`, ...) |
| add a sort option on Group deals | the `DEAL_SORTS` dict in `deal_service.py` |
| change the deal page | `templates/deals/detail.html`; the countdown is `static/js/countdown.js` |
| connect the Join button to payment | `templates/deals/_join_button.html` (last branch) |
| change when a seller may cancel a deal | `can_cancel()` in `deal_service.py` (now: open and nobody joined) |
| change the seller's deal pages | `app/routes/seller_deals.py`, `templates/seller_deals/`, live preview in `static/js/deal_form.js` |

### Telegram deal alerts (Module 3 – Shovan)

Setup: create a bot with **@BotFather** in Telegram, then add to `.env`:
`TELEGRAM_BOT_TOKEN=...` and `TELEGRAM_BOT_USERNAME=YourBotName`. Without a token alerts are still saved in-app.

How linking works: Connect → one-time link `t.me/<bot>?start=JHK...` → the buyer taps Start → "check status" reads the bot's messages (`getUpdates`), finds `/start JHK...` and saves the chat id. No public URL / webhook is needed.

| I want to... | Change this |
|---|---|
| change an alert's wording | `progress_text()` in `app/services/notification_service.py` |
| add a new alert type | `ALERT_TYPES` in `notification_service.py` + an `alert_<type>` column in `TelegramLink` (`app/models/notification.py`) + migrate |
| change how long the one-time link works | `LINK_MINUTES` in `notification_service.py` |
| send an alert from somewhere else | `notification_service.notify(user, deal, "deal_progress", title, message)` |
| change where join alerts are sent | step 6 in `_record_validated_join()` in `app/routes/payments.py` |
| change the Alert settings / Notifications pages | `app/routes/account.py`, `templates/account/` |
| add a tab on Notifications | the `TABS` dict in `notification_service.py` |

### Gemini AI search (Module 3 – Shovan)

Setup: `GEMINI_API_KEY=...` (from https://aistudio.google.com/apikey) and `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env`.

How it works: the buyer's sentence goes to `/catalog/ai` → Gemini returns **only filters** (category, min/max price, tags) as JSON → every value is checked against our database → we redirect to the normal catalog with those filters. Products always come from our own `products` table, so Gemini can't invent anything. If Gemini is down, simple keyword rules do the same job.

| I want to... | Change this |
|---|---|
| change what Gemini is asked | the `prompt` in `gemini_parse()` in `app/services/gemini_service.py` |
| change the example questions | `AI_EXAMPLES` in `app/routes/catalog.py` |
| teach the keyword fallback new words | `CATEGORY_WORDS` in `gemini_service.py` |
| change how long we wait for Gemini | `timeout=` in `ask_gemini()` |
| use another Gemini model | `GEMINI_MODEL` in `.env` |

### Gemini product writer for sellers (Module 3 – Shovan)

On Add/Edit product the seller lists key specs → "Generate with AI" → the page calls `POST /seller/products/ai-draft` (JSON) → Gemini writes a description + tags → they fill the form for the seller to review. Nothing is saved until "Save product"; price and stock are never sent to Gemini.

| I want to... | Change this |
|---|---|
| change how the description is written (length, tone) | the `prompt` in `write_product()` in `app/services/gemini_service.py` |
| change what the page does with the draft | part 4 of `app/static/js/product_form.js` |
| change the AI card | the "Write description & tags with AI" section of `templates/seller_products/form.html` |

### Deal result alerts (Module 3 – Shovan)

When a deal closes, call **`notification_service.notify_deal_result(deal)`** right after setting `deal.status` to `"successful"` or `"failed"` (e.g. in the scheduled closing job or the admin "Close now"). Every buyer gets "Deal successful" (final tier price + refund of the difference) or "Deal failed — full refund started", in-app and on Telegram.
For a demo: `flask --app run.py send-deal-result <deal_id>` sends them for a deal that is already closed.

| I want to... | Change this |
|---|---|
| change the result wording | `result_text()` in `app/services/notification_service.py` |

## Team workflow

- Never work on `main`. Create a branch per Jira task: `feature/SCRUM-12-transaction-ledger`
- Start every commit message with the Jira key: `SCRUM-12 add ledger table`
- `git pull origin main` before you start, push your branch, open a pull request.
- Never commit `.env` or API keys.
