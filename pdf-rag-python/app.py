"""Pure-Python HTTP server & REST API for the HTML/CSS PDF Chat & RAG Workspace.

Runs out-of-the-box with Python 3.11 standard library (`python3 python_app/app.py`).
"""

from __future__ import annotations

import json
import os
import re
from email.parser import BytesParser
from email.policy import default as email_default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from html_renderer import PRESETS, render_workspace_html
from store import rag_store
from zip_builder import build_project_zip_bytes

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

SOURCE_FILES = [
    ("README.md", "Setup guide and GitHub upload instructions"),
    ("app.py", "Pure-Python HTTP server, multipart PDF upload parser, and REST API endpoints"),
    ("flask_app.py", "Optional Flask wrapper sharing the exact same Python RAG store & HTML/CSS UI"),
    ("store.py", "In-memory document index, scope filters, and chat history store"),
    ("rag_engine.py", "Hybrid vector + BM25 retrieval and Gemini REST API Q&A client"),
    ("pdf_utils.py", "Pure-Python PDF 1.4/1.5 text extractor and A4 PDF binary generator"),
    ("indian_dataset.py", "Preloaded 4-document Indian public policy, FinTech, budget & science dataset"),
    ("html_renderer.py", "Pure HTML5 server-side renderer (zero client-side JavaScript)"),
    ("static/style.css", "Dark theme CSS stylesheet"),
    ("zip_builder.py", "Packages the complete standalone Python project as a downloadable ZIP archive"),
    ("test_rag.py", "Automated Python unit test suite"),
    ("requirements.txt", "Optional Python dependencies for running with Flask & pypdf locally"),
    (".env.example", "Environment variable template for GEMINI_API_KEY"),
    (".gitignore", "Git ignore rules for Python environments and secrets"),
]


def load_dotenv_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def parse_multipart_form(content_type: str, body: bytes) -> Tuple[Dict[str, str], Optional[Dict[str, Any]]]:
    """Parses multipart/form-data using Python stdlib email.parser."""
    raw_msg = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1") + body
    )
    msg = BytesParser(policy=email_default).parsebytes(raw_msg)
    fields: Dict[str, str] = {}
    uploaded_file: Optional[Dict[str, Any]] = None

    if not msg.is_multipart():
        return fields, uploaded_file

    for part in msg.iter_parts():
        disp = part.get("Content-Disposition", "")
        if not disp:
            continue
        name = part.get_param("name", header="content-disposition")
        filename = part.get_param("filename", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if filename is not None and name == "file":
            uploaded_file = {
                "filename": str(filename),
                "bytes": payload,
            }
        elif name:
            fields[str(name)] = payload.decode("utf-8", errors="replace")

    return fields, uploaded_file


def read_source_files() -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    for rel_path, desc in SOURCE_FILES:
        full_path = BASE_DIR / rel_path
        if full_path.exists():
            entries.append({
                "filename": rel_path,
                "description": desc,
                "content": full_path.read_text(encoding="utf-8", errors="replace"),
            })
    return entries


class AppState:
    api_test_preset: str = "chat"
    api_test_body: str = PRESETS["chat"]["body"]
    api_test_result: Optional[Dict[str, Any]] = None


APP_STATE = AppState()


class RagRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        payload: bytes,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: int, data: Any) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", raw)

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return b""
        if length > 25 * 1024 * 1024:
            raise ValueError("Payload exceeds 25 MB limit.")
        return self.rfile.read(length)

    def _read_form_urlencoded(self) -> Dict[str, str]:
        raw = self._read_body().decode("utf-8", errors="replace")
        parsed = parse_qs(raw, keep_blank_values=True)
        return {k: v[0] for k, v in parsed.items() if v}

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/static/style.css":
            css_path = STATIC_DIR / "style.css"
            if not css_path.exists():
                self._send_bytes(404, "text/plain", b"Not found")
                return
            self._send_bytes(200, "text/css; charset=utf-8", css_path.read_bytes())
            return

        if path == "/api/health":
            stats = rag_store.get_stats()
            self._send_json(200, {
                "status": "ok",
                "backend": "python",
                "documents": stats["documentCount"],
                "chunks": stats["chunkCount"],
                "embeddedChunks": stats["embeddedChunkCount"],
            })
            return

        if path == "/api/documents":
            self._send_json(200, {"documents": rag_store.list_documents()})
            return

        chunks_match = re.match(r"^/api/documents/([^/]+)/chunks$", path)
        if chunks_match:
            doc_id = chunks_match.group(1)
            doc = rag_store.get_document(doc_id)
            if not doc:
                self._send_json(404, {"error": "Document not found."})
                return
            self._send_json(200, {"document": doc, "chunks": rag_store.get_document_chunks(doc_id)})
            return

        pdf_match = re.match(r"^/api/documents/([^/]+)/pdf$", path)
        if pdf_match:
            doc_id = pdf_match.group(1)
            pdf_data = rag_store.get_document_pdf(doc_id)
            if not pdf_data:
                self._send_json(404, {"error": "PDF binary not available."})
                return
            self._send_bytes(
                200,
                "application/pdf",
                pdf_data["buffer"],
                {"Content-Disposition": f'inline; filename="{pdf_data["filename"]}"'},
            )
            return

        if path == "/api/flask/files":
            self._send_json(200, {"files": read_source_files()})
            return

        if path == "/download-project.zip":
            zip_bytes = build_project_zip_bytes(BASE_DIR)
            self._send_bytes(
                200,
                "application/zip",
                zip_bytes,
                {"Content-Disposition": 'attachment; filename="pdf-rag-python.zip"'},
            )
            return

        if path == "/download-file":
            rel_name = (qs.get("name", [""])[0] or "").strip()
            for entry in read_source_files():
                if entry["filename"] == rel_name:
                    dl_name = rel_name.split("/")[-1]
                    self._send_bytes(
                        200,
                        "text/plain; charset=utf-8",
                        entry["content"].encode("utf-8"),
                        {"Content-Disposition": f'attachment; filename="{dl_name}"'},
                    )
                    return
            self._send_bytes(404, "text/plain", b"File not found")
            return

        if path == "/" or path == "":
            tab = (qs.get("tab", ["chat"])[0] or "chat").strip()
            if tab not in ("chat", "corpus", "flask"):
                tab = "chat"
            panel = (qs.get("panel", ["chat"])[0] or "chat").strip()
            if panel not in ("chat", "sources", "evidence"):
                panel = "chat"
            modal = (qs.get("modal", [""])[0] or "").strip()

            cit_raw = qs.get("citation", [""])[0]
            if cit_raw.isdigit():
                rag_store.active_citation = int(cit_raw)

            docs = rag_store.list_documents()
            selected_doc_inspect = (qs.get("doc", [""])[0] or "").strip()
            if not selected_doc_inspect or not any(d["id"] == selected_doc_inspect for d in docs):
                selected_doc_inspect = docs[0]["id"] if docs else ""

            corpus_query = (qs.get("q", [""])[0] or "").strip()
            corpus_search_res = None
            if tab == "corpus" and corpus_query:
                corpus_search_res = rag_store.search(corpus_query, top_k=5)

            preset = (qs.get("preset", [APP_STATE.api_test_preset])[0] or "chat").strip()
            if preset in PRESETS and preset != APP_STATE.api_test_preset:
                APP_STATE.api_test_preset = preset
                APP_STATE.api_test_body = PRESETS[preset]["body"]
                APP_STATE.api_test_result = None

            source_files = read_source_files()
            active_file = (qs.get("file", ["app.py"])[0] or "app.py").strip()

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
                inspect_doc_id=selected_doc_inspect,
                inspect_chunks=rag_store.get_document_chunks(selected_doc_inspect) if selected_doc_inspect else [],
                corpus_query=corpus_query,
                corpus_search_res=corpus_search_res,
                api_preset=APP_STATE.api_test_preset,
                api_body=APP_STATE.api_test_body,
                api_result=APP_STATE.api_test_result,
                source_files=source_files,
                active_source_file=active_file,
            )
            rag_store.last_error = None
            self._send_bytes(200, "text/html; charset=utf-8", html_str.encode("utf-8"))
            return

        self._send_bytes(404, "text/plain", b"Not Found")

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        # HTML Form Endpoints
        if path == "/upload":
            try:
                ctype = self.headers.get("Content-Type", "")
                raw = self._read_body()
                fields, file_info = parse_multipart_form(ctype, raw)
                if not file_info or not file_info["bytes"]:
                    rag_store.last_error = "Please choose a PDF, TXT, or Markdown file to upload."
                    self._redirect("/?tab=chat&modal=upload")
                    return
                chunk_words = int(fields.get("chunkWords", "150") or "150")
                rag_store.add_uploaded_file(
                    raw_bytes=file_info["bytes"],
                    filename=file_info["filename"],
                    title=fields.get("title", ""),
                    category=fields.get("category", ""),
                    chunk_words=chunk_words,
                )
                self._redirect("/?tab=chat")
            except Exception as exc:
                rag_store.last_error = str(exc)
                self._redirect("/?tab=chat&modal=upload")
            return

        if path == "/chat":
            form = self._read_form_urlencoded()
            question = (form.get("question") or "").strip()
            if question:
                try:
                    rag_store.run_chat(question, record_in_ui=True)
                except Exception:
                    pass
            self._redirect("/?tab=chat")
            return

        if path == "/chat/clear":
            rag_store.clear_chat()
            self._redirect("/?tab=chat")
            return

        if path == "/scope/toggle":
            form = self._read_form_urlencoded()
            doc_id = form.get("docId", "")
            panel = form.get("panel", "chat")
            rag_store.toggle_doc(doc_id)
            self._redirect(f"/?tab=chat&panel={panel}")
            return

        if path == "/scope/toggle-all":
            form = self._read_form_urlencoded()
            panel = form.get("panel", "chat")
            rag_store.toggle_all_docs()
            self._redirect(f"/?tab=chat&panel={panel}")
            return

        if path == "/scope/topk":
            form = self._read_form_urlencoded()
            panel = form.get("panel", "chat")
            try:
                rag_store.set_top_k(int(form.get("topK", "5")))
            except ValueError:
                pass
            self._redirect(f"/?tab=chat&panel={panel}")
            return

        del_form_match = re.match(r"^/documents/([^/]+)/delete$", path)
        if del_form_match:
            form = self._read_form_urlencoded()
            tab = form.get("tab", "chat")
            panel = form.get("panel", "chat")
            rag_store.remove_uploaded_document(del_form_match.group(1))
            self._redirect(f"/?tab={tab}&panel={panel}")
            return

        if path == "/api-test":
            form = self._read_form_urlencoded()
            preset = form.get("preset", "chat")
            if preset not in PRESETS:
                preset = "chat"
            APP_STATE.api_test_preset = preset
            body_str = form.get("body", "")
            APP_STATE.api_test_body = body_str

            import time as _time

            t0 = _time.time()
            try:
                if preset == "documents":
                    res_obj = {"documents": rag_store.list_documents()}
                    status_code = 200
                elif preset == "search":
                    parsed_body = json.loads(body_str or "{}")
                    res = rag_store.search(
                        query=str(parsed_body.get("query", "")).strip(),
                        doc_ids=parsed_body.get("docIds"),
                        top_k=int(parsed_body.get("topK", 5)),
                    )
                    res_obj = {"citations": res["citations"], "retrievalMs": res["retrievalMs"]}
                    status_code = 200
                else:
                    parsed_body = json.loads(body_str or "{}")
                    res_obj = rag_store.run_chat(
                        question=str(parsed_body.get("question", "")).strip(),
                        doc_ids=parsed_body.get("docIds"),
                        top_k=int(parsed_body.get("topK", 5)),
                        record_in_ui=False,
                    )
                    status_code = 200
            except Exception as exc:
                status_code = 400
                res_obj = {"error": str(exc)}

            APP_STATE.api_test_result = {
                "status": status_code,
                "latencyMs": int((_time.time() - t0) * 1000),
                "payload": json.dumps(res_obj, indent=2, ensure_ascii=False),
            }
            self._redirect(f"/?tab=flask&preset={preset}#api-response")
            return

        # JSON REST API Endpoints
        if path == "/api/upload":
            try:
                ctype = self.headers.get("Content-Type", "")
                raw = self._read_body()
                fields, file_info = parse_multipart_form(ctype, raw)
                if not file_info or not file_info["bytes"]:
                    self._send_json(400, {"error": "No PDF file provided under form field 'file'."})
                    return
                chunk_words = int(fields.get("chunkWords", "150") or "150")
                doc = rag_store.add_uploaded_file(
                    raw_bytes=file_info["bytes"],
                    filename=file_info["filename"],
                    title=fields.get("title", ""),
                    category=fields.get("category", ""),
                    chunk_words=chunk_words,
                )
                self._send_json(201, {"document": doc})
            except Exception as exc:
                self._send_json(422, {"error": str(exc)})
            return

        if path == "/api/search":
            try:
                body = json.loads(self._read_body().decode("utf-8") or "{}")
                query = (body.get("query") or "").strip()
                if not query:
                    self._send_json(400, {"error": "Query is required."})
                    return
                res = rag_store.search(
                    query=query,
                    doc_ids=body.get("docIds"),
                    top_k=int(body.get("topK") or 5),
                )
                self._send_json(200, {"citations": res["citations"], "retrievalMs": res["retrievalMs"]})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        if path == "/api/chat":
            try:
                body = json.loads(self._read_body().decode("utf-8") or "{}")
                question = (body.get("question") or "").strip()
                if not question:
                    self._send_json(400, {"error": "Question is required."})
                    return
                result = rag_store.run_chat(
                    question=question,
                    doc_ids=body.get("docIds"),
                    history=body.get("history"),
                    top_k=int(body.get("topK") or 5),
                    record_in_ui=False,
                )
                self._send_json(200, result)
            except Exception as exc:
                self._send_json(502, {"error": str(exc)})
            return

        self._send_json(404, {"error": "Not found"})

    def do_DELETE(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        del_match = re.match(r"^/api/documents/([^/]+)$", path)
        if del_match:
            doc_id = del_match.group(1)
            if rag_store.remove_uploaded_document(doc_id):
                self._send_json(200, {"deleted": True, "docId": doc_id})
            else:
                self._send_json(400, {"error": "Only uploaded documents can be removed."})
            return
        self._send_json(404, {"error": "Not found"})


def main() -> None:
    load_dotenv_file(BASE_DIR / ".env")
    load_dotenv_file(BASE_DIR.parent / ".env")
    rag_store.init()
    port = int(os.getenv("PYTHON_PORT") or os.getenv("PORT") or "5000")
    server = ThreadingHTTPServer(("0.0.0.0", port), RagRequestHandler)
    print(f"Python RAG HTML/CSS server listening on http://0.0.0.0:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
