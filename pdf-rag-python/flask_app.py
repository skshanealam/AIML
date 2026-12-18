"""Optional Flask wrapper sharing the exact same Python RAG store & pure HTML/CSS UI.

Run locally with:
    pip install -r requirements.txt
    export GEMINI_API_KEY="your-key"
    python flask_app.py
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, redirect, request, send_from_directory

from app import APP_STATE, BASE_DIR, STATIC_DIR, read_source_files
from html_renderer import PRESETS, render_workspace_html
from store import rag_store
from zip_builder import build_project_zip_bytes

load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

app = Flask(__name__, static_folder=str(STATIC_DIR))
rag_store.init()


@app.get("/static/<path:filename>")
def serve_static(filename: str):
    return send_from_directory(str(STATIC_DIR), filename)


@app.get("/download-project.zip")
def download_project_zip():
    zip_bytes = build_project_zip_bytes(BASE_DIR)
    return Response(
        zip_bytes,
        mimetype="application/zip",
        headers={"Content-Disposition": 'attachment; filename="pdf-rag-python.zip"'},
    )


@app.get("/")
def index():
    tab = request.args.get("tab", "chat")
    if tab not in ("chat", "corpus", "flask"):
        tab = "chat"
    panel = request.args.get("panel", "chat")
    if panel not in ("chat", "sources", "evidence"):
        panel = "chat"
    modal = request.args.get("modal", "")
    cit_raw = request.args.get("citation", "")
    if cit_raw.isdigit():
        rag_store.active_citation = int(cit_raw)

    docs = rag_store.list_documents()
    inspect_doc_id = request.args.get("doc", "")
    if not inspect_doc_id or not any(d["id"] == inspect_doc_id for d in docs):
        inspect_doc_id = docs[0]["id"] if docs else ""

    corpus_query = request.args.get("q", "").strip()
    corpus_search_res = rag_store.search(corpus_query, top_k=5) if (tab == "corpus" and corpus_query) else None

    preset = request.args.get("preset", APP_STATE.api_test_preset)
    if preset in PRESETS and preset != APP_STATE.api_test_preset:
        APP_STATE.api_test_preset = preset
        APP_STATE.api_test_body = PRESETS[preset]["body"]
        APP_STATE.api_test_result = None

    html_str = render_workspace_html(
        tab=tab,
        panel=panel,
        modal=modal,
        documents=docs,
        selected_doc_ids=list(rag_store.selected_doc_ids),
        top_k=rag_store.top_k,
        messages=list(rag_store.messages),
        active_citation=rag_store.active_citation,
        error_banner=rag_store.last_error,
        inspect_doc_id=inspect_doc_id,
        inspect_chunks=rag_store.get_document_chunks(inspect_doc_id) if inspect_doc_id else [],
        corpus_query=corpus_query,
        corpus_search_res=corpus_search_res,
        api_preset=APP_STATE.api_test_preset,
        api_body=APP_STATE.api_test_body,
        api_result=APP_STATE.api_test_result,
        source_files=read_source_files(),
        active_source_file=request.args.get("file", "app.py"),
    )
    rag_store.last_error = None
    return Response(html_str, mimetype="text/html")


@app.post("/upload")
def form_upload():
    uploaded = request.files.get("file")
    if not uploaded:
        rag_store.last_error = "Please choose a PDF, TXT, or Markdown file to upload."
        return redirect("/?tab=chat&modal=upload", code=303)
    try:
        rag_store.add_uploaded_file(
            raw_bytes=uploaded.read(),
            filename=uploaded.filename or "uploaded_document.pdf",
            title=request.form.get("title", ""),
            category=request.form.get("category", ""),
            chunk_words=int(request.form.get("chunkWords", "150") or "150"),
        )
        return redirect("/?tab=chat", code=303)
    except Exception as exc:
        rag_store.last_error = str(exc)
        return redirect("/?tab=chat&modal=upload", code=303)


@app.post("/chat")
def form_chat():
    question = (request.form.get("question") or "").strip()
    if question:
        try:
            rag_store.run_chat(question, record_in_ui=True)
        except Exception:
            pass
    return redirect("/?tab=chat", code=303)


@app.post("/chat/clear")
def form_clear():
    rag_store.clear_chat()
    return redirect("/?tab=chat", code=303)


@app.post("/scope/toggle")
def form_toggle():
    rag_store.toggle_doc(request.form.get("docId", ""))
    return redirect(f"/?tab=chat&panel={request.form.get('panel', 'chat')}", code=303)


@app.post("/scope/toggle-all")
def form_toggle_all():
    rag_store.toggle_all_docs()
    return redirect(f"/?tab=chat&panel={request.form.get('panel', 'chat')}", code=303)


@app.post("/scope/topk")
def form_topk():
    try:
        rag_store.set_top_k(int(request.form.get("topK", "5")))
    except ValueError:
        pass
    return redirect(f"/?tab=chat&panel={request.form.get('panel', 'chat')}", code=303)


@app.post("/documents/<doc_id>/delete")
def form_delete_doc(doc_id: str):
    rag_store.remove_uploaded_document(doc_id)
    tab = request.form.get("tab", "chat")
    panel = request.form.get("panel", "chat")
    return redirect(f"/?tab={tab}&panel={panel}", code=303)


@app.get("/api/health")
def api_health():
    stats = rag_store.get_stats()
    return jsonify({"status": "ok", "backend": "flask", **stats})


@app.get("/api/documents")
def api_documents():
    return jsonify({"documents": rag_store.list_documents()})


@app.get("/api/documents/<doc_id>/chunks")
def api_doc_chunks(doc_id: str):
    doc = rag_store.get_document(doc_id)
    if not doc:
        return jsonify({"error": "Document not found"}), 404
    return jsonify({"document": doc, "chunks": rag_store.get_document_chunks(doc_id)})


@app.get("/api/documents/<doc_id>/pdf")
def api_doc_pdf(doc_id: str):
    pdf_data = rag_store.get_document_pdf(doc_id)
    if not pdf_data:
        return jsonify({"error": "PDF binary not available"}), 404
    return Response(
        pdf_data["buffer"],
        mimetype="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{pdf_data["filename"]}"'},
    )


@app.post("/api/upload")
def api_upload():
    uploaded = request.files.get("file")
    if not uploaded:
        return jsonify({"error": "No PDF file provided"}), 400
    doc = rag_store.add_uploaded_file(
        raw_bytes=uploaded.read(),
        filename=uploaded.filename or "uploaded_document.pdf",
        title=request.form.get("title", ""),
        category=request.form.get("category", ""),
        chunk_words=int(request.form.get("chunkWords", "150") or "150"),
    )
    return jsonify({"document": doc}), 201


@app.post("/api/search")
def api_search():
    body = request.get_json(silent=True) or {}
    query = (body.get("query") or "").strip()
    if not query:
        return jsonify({"error": "Query is required."}), 400
    res = rag_store.search(query, doc_ids=body.get("docIds"), top_k=int(body.get("topK") or 5))
    return jsonify({"citations": res["citations"], "retrievalMs": res["retrievalMs"]})


@app.post("/api/chat")
def api_chat():
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify({"error": "Question is required."}), 400
    res = rag_store.run_chat(
        question=question,
        doc_ids=body.get("docIds"),
        history=body.get("history"),
        top_k=int(body.get("topK") or 5),
        record_in_ui=False,
    )
    return jsonify(res)


if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
