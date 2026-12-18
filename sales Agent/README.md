# AI Sales Agent — Working Example (India · INR & GST)

A clean, monochrome (black-and-white) working example of an AI Sales Agent built for the Indian B2B market. Ask it to check customer accounts, compute 18% GST quotes in INR, create or update pipeline deals, or log follow-ups—and watch every tool call execute live beside an updating records panel.

> **Looking for the Python + MySQL version?** A complete standalone **Flask + MySQL 8 + `google-genai`** implementation (`app.py`, `agent.py`, `db.py`, `schema.sql`, `seed.sql`, `seed.py`, `requirements.txt`, unit tests, and monochrome UI) is ready in [`./python-mysql/`](./python-mysql/README.md).

## Screenshots

### Desktop View — Pre-loaded 18% GST Quote Example
![AI Sales Agent desktop view showing the black-and-white interface, step-by-step tool trace, 18% GST quote table, and INR pipeline panel](./docs/screenshots/agent-demo-desktop.png)

### Live Agent Action — Creating a New Deal
![AI Sales Agent live action creating a ₹3,20,000 Proposal deal for Kaveri Textiles and updating open pipeline totals](./docs/screenshots/agent-live-action.png)

### Mobile View
![AI Sales Agent mobile responsive layout](./docs/screenshots/agent-demo-mobile.png)

## What It Demonstrates

- **Step-by-step agent execution:** Every response shows the exact tool calls performed (for example, searching accounts, checking the catalog, computing GST, or creating a deal).
- **Indian market localization:** Formatted in INR (`₹`) with lakhs/crores summaries (`L` / `Cr`), 18% GST breakdowns, NEFT/GSTIN notes, and Indian city sample accounts (Mumbai, Hyderabad, Bengaluru, Pune, Chennai, Gurugram).
- **Live synchronized records panel:** Deals, Customers, Catalog, and Tasks tabs update in real time as the agent acts, marking modified or newly created entries as `Updated` or `New`.
- **Two modes:**
  - **Instant Interactive Example:** Opens directly into a stateless demo backed by Gemini function calling (`POST /api/demo-agent`) against request-scoped Indian sample data.
  - **Saved Cloud Workspace (optional):** Click **Sign in to save** to persist accounts, products, deals, tasks, and chat history in **Cloud SQL (PostgreSQL)** via Drizzle ORM and Firebase Authentication.

> **Database Note:** Cloud SQL in this environment provisions **PostgreSQL** (`drizzle-orm/pg-core`), rather than MySQL. The schema lives in `src/db/schema.ts`.

## Tech Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Lucide Icons
- **Backend:** Express, TypeScript (`tsx server.ts`)
- **AI Agent:** `@google/genai` Interactions API (`gemini-helium`) with server-side function calling (10 sales & GST tools)
- **Database:** Cloud SQL for PostgreSQL + Drizzle ORM (`drizzle-kit` migrations)
- **Auth:** Firebase Authentication (Google Sign-In) with server-side token verification (`firebase-admin`)
- **Tests:** Node built-in test runner (`node:test`)

## Getting Started

### 1. Install dependencies

```bash
npm install
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and fill in your credentials (never commit `.env`):

```bash
cp .env.example .env
```

Required variables:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Server-side Gemini API key used by the sales agent routes |
| `APP_URL` | Public URL where the app is hosted (default `http://localhost:3000`) |
| `SQL_HOST` | PostgreSQL host or Cloud SQL Unix socket path (for signed-in mode) |
| `SQL_USER` | PostgreSQL application user |
| `SQL_PASSWORD` | PostgreSQL application password |
| `SQL_DB_NAME` | PostgreSQL database name |
| `SQL_ADMIN_USER` | Admin user for schema pushes with `drizzle-kit` |
| `SQL_ADMIN_PASSWORD` | Admin password for schema pushes with `drizzle-kit` |

### 3. Push the database schema (optional, for signed-in mode)

```bash
npx drizzle-kit push --config=src/db/drizzle.config.ts
```

### 4. Run the app

```bash
npm run dev
```

The server starts on `http://localhost:3000` (Express API + Vite middleware in development).

## Scripts

- `npm run dev` — Start the Express + Vite development server
- `npm run build` — Build the production frontend bundle into `dist/`
- `npm start` — Run the server (`tsx server.ts`)
- `npm run lint` — Run TypeScript type checking (`tsc --noEmit`)
- `npx tsx --test src/utils/salesLogic.test.ts` — Run unit tests (INR formatting, GST math, CSV sanitization, pipeline aggregation, validation)

## API Overview

**Public stateless demo routes** (no database access):
- `GET /api/health` — Health check
- `GET /api/demo-data` — Initial Indian B2B sample dataset
- `POST /api/demo-agent` — Runs the Gemini function-calling agent against the request-scoped dataset and returns the updated state + `steps` trace

**Protected persistent routes** (require Firebase Bearer token):
- `GET /api/bootstrap`, `POST /api/seed`, `GET /api/summary`
- CRUD: `/api/accounts`, `/api/products`, `/api/deals`, `/api/activities`
- Agent chat: `GET /api/agent/messages`, `DELETE /api/agent/messages`, `POST /api/agent/chat`

## Security Notes

- `GEMINI_API_KEY` and all PostgreSQL credentials stay strictly server-side.
- All persistent database endpoints require a verified Firebase ID token via `requireAuth` and scope records to the authenticated user.
- Agent responses render through a safe React Markdown component without `dangerouslySetInnerHTML`.
- CSV export values are sanitized against formula injection.
- `firebase-applet-config.json` contains only public Firebase web client configuration identifiers; keep private `.env` files out of version control.

## License

MIT — see [LICENSE](./LICENSE).
