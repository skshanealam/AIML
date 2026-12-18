# AI Sales Agent — Python & MySQL (India · INR & GST)

A standalone **Python (Flask) + MySQL 8** implementation of the black-and-white AI Sales Agent built for the Indian B2B market, using the `google-genai` Python SDK with live function calling against parameterized MySQL tables.

## Working Screenshots

![AI Sales Agent desktop view](../docs/screenshots/agent-demo-desktop.png)

![AI Sales Agent live action creating a ₹3,20,000 deal](../docs/screenshots/agent-live-action.png)

![AI Sales Agent mobile layout](../docs/screenshots/agent-demo-mobile.png)

## Files

- `app.py` — Flask server and JSON API (`/api/health`, `/api/data`, `/api/agent`, `/api/reset`)
- `agent.py` — Gemini function-calling agent (`google-genai`) with 10 MySQL-backed sales & GST tools
- `db.py` — Parameterized MySQL connection pool and repository (`mysql-connector-python`)
- `sales_logic.py` — Pure Python INR formatting (`₹6,80,000`, `₹27.15 L`, `₹1.25 Cr`), 18% GST math, and validation
- `schema.sql` — MySQL 8 InnoDB schema (`accounts`, `products`, `deals`, `activities`, `agent_messages`)
- `seed.sql` / `seed.py` — Indian B2B sample dataset and loader script
- `templates/index.html`, `static/style.css`, `static/app.js` — Monochrome UI with safe DOM rendering
- `test_sales_logic.py` — Unit tests (`python3 -m unittest`)

## Setup & Run Locally

### 1. Create a virtual environment and install dependencies

```bash
cd python-mysql
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure `.env`

```bash
cp .env.example .env
```

Update `GEMINI_API_KEY` and your MySQL credentials (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`).

### 3. Initialize the MySQL schema & Indian sample data

```bash
python seed.py
```

Or run manually in MySQL:

```bash
mysql -u root -p < schema.sql
mysql -u root -p < seed.sql
```

### 4. Start the Flask app

```bash
python app.py
```

Open `http://127.0.0.1:5000`.

## Run Unit Tests

```bash
python3 -m unittest test_sales_logic.py
```

## Security Notes

- All MySQL queries use parameterized placeholders (`%s`)—never string interpolation with user input.
- `GEMINI_API_KEY` and MySQL credentials stay strictly on the server via `.env`.
- The frontend renders markdown and database values with `document.createElement` and `textContent` (no `innerHTML`).
