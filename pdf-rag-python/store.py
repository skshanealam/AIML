"""In-memory RAG knowledge base store and chat workspace state."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from indian_dataset import INDIAN_DATASET
from pdf_utils import build_dataset_pdf_bytes, extract_document_pages
from rag_engine import (
    chunk_document_pages,
    embed_single_query,
    embed_texts_batch,
    generate_grounded_answer,
    hybrid_retrieve,
)


class RagStore:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.documents: Dict[str, Dict[str, Any]] = {}
        self.chunks: List[Dict[str, Any]] = []
        self.uploaded_pdfs: Dict[str, bytes] = {}
        self.selected_doc_ids: List[str] = []
        self.top_k: int = 5
        self.messages: List[Dict[str, Any]] = []
        self.active_citation: Optional[int] = None
        self.last_error: Optional[str] = None
        self.seeded = False

    def init(self) -> None:
        with self.lock:
            if self.seeded:
                return
            for entry in INDIAN_DATASET:
                meta = dict(entry["meta"])
                doc_chunks = chunk_document_pages(entry["pages"], meta, max_words=150, overlap_words=30)
                meta["chunkCount"] = len(doc_chunks)
                meta["wordCount"] = sum(c["wordCount"] for c in doc_chunks)
                meta["hasEmbeddings"] = False
                meta["createdAt"] = datetime.now(timezone.utc).isoformat()
                self.documents[meta["id"]] = meta
                self.chunks.extend(doc_chunks)
                self.selected_doc_ids.append(meta["id"])
            self.seeded = True

        threading.Thread(target=self._embed_initial_corpus, daemon=True).start()

    def _embed_initial_corpus(self) -> None:
        with self.lock:
            pending = [c for c in self.chunks if c.get("embedding") is None]
        if not pending:
            return
        embeddings = embed_texts_batch([c["text"] for c in pending])
        with self.lock:
            embedded_docs = set()
            for chunk, vec in zip(pending, embeddings):
                if vec is not None:
                    chunk["embedding"] = vec
                    embedded_docs.add(chunk["docId"])
            for doc_id in embedded_docs:
                if doc_id in self.documents:
                    self.documents[doc_id]["hasEmbeddings"] = True

    def list_documents(self) -> List[Dict[str, Any]]:
        with self.lock:
            docs = list(self.documents.values())
            docs.sort(
                key=lambda d: (0 if d.get("sourceType") == "uploaded_pdf" else 1, d.get("createdAt", ""))
            )
            return [dict(d) for d in docs]

    def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            doc = self.documents.get(doc_id)
            return dict(doc) if doc else None

    def get_document_chunks(self, doc_id: str) -> List[Dict[str, Any]]:
        with self.lock:
            return [
                {k: v for k, v in c.items() if k != "embedding"}
                for c in self.chunks
                if c["docId"] == doc_id
            ]

    def get_document_pdf(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            doc = self.documents.get(doc_id)
            if not doc:
                return None
            if doc_id in self.uploaded_pdfs:
                return {"filename": doc["filename"], "buffer": self.uploaded_pdfs[doc_id]}
        for entry in INDIAN_DATASET:
            if entry["meta"]["id"] == doc_id:
                return {"filename": entry["meta"]["filename"], "buffer": build_dataset_pdf_bytes(entry)}
        return None

    def get_stats(self) -> Dict[str, int]:
        with self.lock:
            return {
                "documentCount": len(self.documents),
                "chunkCount": len(self.chunks),
                "embeddedChunkCount": sum(1 for c in self.chunks if c.get("embedding") is not None),
            }

    def add_uploaded_file(
        self,
        raw_bytes: bytes,
        filename: str,
        title: str = "",
        category: str = "",
        chunk_words: int = 150,
    ) -> Dict[str, Any]:
        pages = extract_document_pages(raw_bytes, filename)
        clean_title = (title or "").strip() or (
            filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip() or "Uploaded PDF"
        )
        clean_category = (category or "").strip() or "Uploaded PDF"
        doc_id = f"upload-{uuid.uuid4().hex[:10]}"
        safe_words = chunk_words if chunk_words in (120, 150, 220) else 150

        meta: Dict[str, Any] = {
            "id": doc_id,
            "title": clean_title,
            "filename": filename or "uploaded_document.pdf",
            "category": clean_category,
            "sourceType": "uploaded_pdf",
            "authorOrMinistry": "User Upload",
            "year": str(datetime.now().year),
            "pageCount": len(pages),
            "summary": (pages[0]["text"][:190] + "...") if pages else "",
            "createdAt": datetime.now(timezone.utc).isoformat(),
        }

        doc_chunks = chunk_document_pages(pages, meta, max_words=safe_words, overlap_words=30)
        embeddings = embed_texts_batch([c["text"] for c in doc_chunks])
        for chunk, vec in zip(doc_chunks, embeddings):
            chunk["embedding"] = vec

        meta["chunkCount"] = len(doc_chunks)
        meta["wordCount"] = sum(c["wordCount"] for c in doc_chunks)
        meta["hasEmbeddings"] = any(v is not None for v in embeddings)

        with self.lock:
            self.documents[doc_id] = meta
            self.chunks.extend(doc_chunks)
            if (filename or "").lower().endswith(".pdf"):
                self.uploaded_pdfs[doc_id] = raw_bytes
            # Automatically scope chat strictly to the uploaded PDF
            self.selected_doc_ids = [doc_id]
            self.last_error = None
        return dict(meta)

    def remove_uploaded_document(self, doc_id: str) -> bool:
        with self.lock:
            doc = self.documents.get(doc_id)
            if not doc or doc.get("sourceType") != "uploaded_pdf":
                return False
            del self.documents[doc_id]
            self.chunks = [c for c in self.chunks if c["docId"] != doc_id]
            self.uploaded_pdfs.pop(doc_id, None)
            self.selected_doc_ids = [d for d in self.selected_doc_ids if d != doc_id]
            if not self.selected_doc_ids and self.documents:
                self.selected_doc_ids = list(self.documents.keys())
            return True

    def toggle_doc(self, doc_id: str) -> None:
        with self.lock:
            if doc_id not in self.documents:
                return
            if doc_id in self.selected_doc_ids:
                self.selected_doc_ids = [d for d in self.selected_doc_ids if d != doc_id]
            else:
                self.selected_doc_ids.append(doc_id)

    def toggle_all_docs(self) -> None:
        with self.lock:
            all_ids = list(self.documents.keys())
            if len(self.selected_doc_ids) == len(all_ids):
                self.selected_doc_ids = []
            else:
                self.selected_doc_ids = all_ids

    def set_top_k(self, k: int) -> None:
        with self.lock:
            if k in (3, 5, 8):
                self.top_k = k

    def search(
        self, query: str, doc_ids: Optional[List[str]] = None, top_k: int = 5
    ) -> Dict[str, Any]:
        t0 = time.time()
        q_vec = embed_single_query(query)
        with self.lock:
            pool = list(self.chunks)
        retrieved = hybrid_retrieve(
            query,
            pool,
            query_embedding=q_vec,
            doc_ids=doc_ids if doc_ids else None,
            top_k=max(1, min(12, top_k)),
        )
        retrieval_ms = int((time.time() - t0) * 1000)
        citations = [
            {
                "citationIndex": r["citationIndex"],
                "chunkId": r["chunk"]["id"],
                "docId": r["chunk"]["docId"],
                "docTitle": r["chunk"]["docTitle"],
                "filename": r["chunk"]["filename"],
                "category": r["chunk"]["category"],
                "pageNumber": r["chunk"]["pageNumber"],
                "sectionTitle": r["chunk"]["sectionTitle"],
                "excerpt": r["chunk"]["text"][:220],
                "fullText": r["chunk"]["text"],
                "semanticScore": r["semanticScore"],
                "lexicalScore": r["lexicalScore"],
                "combinedScore": r["combinedScore"],
            }
            for r in retrieved
        ]
        return {"retrieved": retrieved, "citations": citations, "retrievalMs": retrieval_ms}

    def run_chat(
        self,
        question: str,
        doc_ids: Optional[List[str]] = None,
        history: Optional[List[Dict[str, str]]] = None,
        top_k: Optional[int] = None,
        record_in_ui: bool = False,
    ) -> Dict[str, Any]:
        active_ids = doc_ids if doc_ids is not None else list(self.selected_doc_ids)
        k = top_k if top_k is not None else self.top_k

        if record_in_ui:
            with self.lock:
                self.messages.append({
                    "id": f"user-{int(time.time() * 1000)}",
                    "role": "user",
                    "content": question,
                })
                hist_snapshot = [
                    {"role": m["role"], "content": m["content"]}
                    for m in self.messages[:-1]
                    if not m.get("error")
                ]
        else:
            hist_snapshot = history or []

        search_res = self.search(question, doc_ids=active_ids, top_k=k)
        retrieved = search_res["retrieved"]
        citations = search_res["citations"]
        retrieval_ms = search_res["retrievalMs"]

        try:
            gen = generate_grounded_answer(question, retrieved, hist_snapshot)
            has_sem = any(r["semanticScore"] > 0 for r in retrieved)
            mode = "hybrid" if has_sem else "lexical"
            payload = {
                "answer": gen["answer"],
                "model": gen["model"],
                "retrievalMs": retrieval_ms,
                "generationMs": gen["generationMs"],
                "retrievalMode": mode,
                "citations": citations,
                "backend": "python",
            }
            if record_in_ui:
                with self.lock:
                    self.messages.append({
                        "id": f"asst-{int(time.time() * 1000)}",
                        "role": "assistant",
                        "content": gen["answer"],
                        "citations": citations,
                        "retrievalMs": retrieval_ms,
                        "generationMs": gen["generationMs"],
                        "model": gen["model"],
                        "retrievalMode": mode,
                    })
                    self.active_citation = citations[0]["citationIndex"] if citations else None
            return payload
        except Exception as exc:
            if record_in_ui:
                with self.lock:
                    self.messages.append({
                        "id": f"err-{int(time.time() * 1000)}",
                        "role": "assistant",
                        "content": "",
                        "error": str(exc),
                    })
            raise

    def clear_chat(self) -> None:
        with self.lock:
            self.messages = []
            self.active_citation = None


rag_store = RagStore()
