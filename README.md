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

## Team workflow

- Never work on `main`. Create a branch per Jira task: `feature/SCRUM-12-transaction-ledger`
- Start every commit message with the Jira key: `SCRUM-12 add ledger table`
- `git pull origin main` before you start, push your branch, open a pull request.
- Never commit `.env` or API keys.
