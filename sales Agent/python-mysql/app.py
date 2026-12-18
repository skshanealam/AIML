"""Flask web server for the Python + MySQL AI Sales Agent (India · INR & GST)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

import db  # noqa: E402
from agent import run_agent_turn  # noqa: E402

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "stack": "python-flask-mysql"})


@app.get("/api/data")
def get_data():
    try:
        return jsonify(db.get_workspace_snapshot())
    except Exception:
        return jsonify({"error": "Could not load records from MySQL. Verify .env and run seed.py."}), 500


@app.post("/api/reset")
def reset_data():
    try:
        db.reset_to_seed_data()
        return jsonify(db.get_workspace_snapshot())
    except Exception:
        return jsonify({"error": "Could not reset MySQL sample records. Check database credentials."}), 500


@app.post("/api/agent")
def chat_with_agent():
    payload = request.get_json(silent=True) or {}
    message = str(payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Message is required."}), 400
    if len(message) > 2000:
        return jsonify({"error": "Message is too long (max 2,000 characters)."}), 400

    try:
        history = db.list_messages()
        db.append_message("user", message)
        result = run_agent_turn(message, history)
        db.append_message("assistant", result["reply"], result["steps"])
        snapshot = db.get_workspace_snapshot()
        return jsonify(
            {
                "reply": result["reply"],
                "steps": result["steps"],
                "data_mutated": result["data_mutated"],
                **snapshot,
            }
        )
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 500
    except Exception as exc:
        msg = str(exc)
        if "API_KEY" in msg or "401" in msg or "403" in msg:
            return jsonify({"error": "Could not authenticate with Gemini. Check GEMINI_API_KEY in .env."}), 500
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            return jsonify({"error": "Model rate limit reached. Please wait a moment and try again."}), 429
        return jsonify({"error": "Agent request failed. Check server logs and MySQL connection."}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
