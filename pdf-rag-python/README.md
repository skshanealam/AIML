# PDF Chat & RAG Workspace (Python + HTML/CSS)

A dark-themed Retrieval-Augmented Generation (RAG) web application for uploading any PDF (`.pdf`, `.txt`, `.md`) and asking grounded questions with inline page-level citations and source evidence inspection.

Built with **Python** and pure **HTML + CSS** (zero client-side JavaScript required).

## Features

- **Any-PDF Upload & Indexing**: Upload research papers, contracts, manuals, or reports; automatically extracts pages, splits into overlapping chunks, and scopes chat to your uploaded file.
- **Preloaded Sample Dataset**: Includes 4 multi-page Indian public policy, banking/UPI, Union Budget, and ISRO/clean-energy documents for instant testing.
- **Hybrid RAG Retrieval**: Combines Gemini vector embeddings (`gemini-embedding-2`) with BM25 lexical scoring, generating cited answers via `gemini-4-hydrogen` (with automatic `gemini-3.5-flash-lite` fallback).
- **Zero-JS Dark UI**: Pure HTML5 + CSS3 dark workspace with Knowledge Sources sidebar, Top-K selector, inline `[1]` citation links, Source Evidence panel, Documents & Chunk Inspector, and Live API Tester.
- **REST API Compatible**: Exposes `/api/health`, `/api/documents`, `/api/upload`, `/api/search`, and `/api/chat` in both zero-dependency Python (`app.py`) and Flask (`flask_app.py`).

## Quick Start (Zero External Dependencies)

Requires **Python 3.10+**.

```bash
cp .env.example .env
# Edit .env and set your GEMINI_API_KEY
python3 app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Optional: Run with Flask

```bash
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set your GEMINI_API_KEY
python flask_app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Run Tests

```bash
python3 -m unittest discover -s . -p "test_*.py" -v
```

## Upload to GitHub

```bash
git init
git add .
git commit -m "Initial commit: Python HTML/CSS PDF Chat RAG workspace"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```
