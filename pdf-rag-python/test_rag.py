"""Unit tests for the pure-Python RAG engine and PDF extractor/generator."""

import unittest

from indian_dataset import INDIAN_DATASET
from pdf_utils import build_dataset_pdf_bytes, extract_document_pages
from rag_engine import (
    chunk_document_pages,
    cosine_similarity,
    format_citation_context,
    hybrid_retrieve,
    tokenize_text,
)


class RagEngineTests(unittest.TestCase):
    def test_tokenize_normalizes_currency_and_keeps_articles(self):
        tokens = tokenize_text("Article 32 grants ₹1,000 relief under UPI Lite.")
        self.assertIn("article", tokens)
        self.assertIn("32", tokens)
        self.assertIn("inr", tokens)
        self.assertIn("upi", tokens)

    def test_chunk_pages_preserves_page_numbers(self):
        pages = [
            {
                "pageNumber": 2,
                "sectionTitle": "Architecture",
                "text": " ".join([f"Sentence number {i} covers distributed caching." for i in range(45)]),
            }
        ]
        meta = {
            "id": "doc-1",
            "title": "Test PDF",
            "filename": "test.pdf",
            "category": "Tech",
        }
        chunks = chunk_document_pages(pages, meta, max_words=60, overlap_words=10)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(c["pageNumber"] == 2 for c in chunks))

    def test_cosine_similarity_exact_alignment(self):
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [1.0, 0.0]), 1.0, places=5)
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0, places=5)

    def test_hybrid_retrieve_respects_doc_filter(self):
        chunks = []
        for entry in INDIAN_DATASET:
            chunks.extend(chunk_document_pages(entry["pages"], entry["meta"]))

        results = hybrid_retrieve(
            "Chandrayaan-3 Vikram lander Shiv Shakti Point",
            chunks,
            doc_ids=["in-isro-clean-energy"],
            top_k=3,
        )
        self.assertTrue(results)
        self.assertTrue(all(r["chunk"]["docId"] == "in-isro-clean-energy" for r in results))
        self.assertIn("Shiv Shakti Point", results[0]["chunk"]["text"])

    def test_pure_python_pdf_roundtrip(self):
        pdf_bytes = build_dataset_pdf_bytes(INDIAN_DATASET[1])
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        pages = extract_document_pages(pdf_bytes, "rbi.pdf")
        self.assertEqual(len(pages), 4)
        self.assertIn("Unified Payments Interface", pages[0]["text"])

    def test_format_citation_context(self):
        ctx = format_citation_context([
            {
                "citationIndex": 1,
                "chunk": {
                    "docTitle": "Sample PDF",
                    "filename": "sample.pdf",
                    "pageNumber": 3,
                    "sectionTitle": "Overview",
                    "text": "Test evidence passage.",
                },
            }
        ])
        self.assertIn("[1] Source: Sample PDF (File: sample.pdf, Page 3, Section: Overview)", ctx)

    def test_html_renderer_has_no_scripts_and_no_project_name(self):
        from html_renderer import render_workspace_html

        html_out = render_workspace_html(
            tab="chat",
            panel="chat",
            modal="upload",
            documents=[{
                **INDIAN_DATASET[0]["meta"],
                "chunkCount": 4,
                "wordCount": 500,
                "hasEmbeddings": False,
            }],
            selected_doc_ids=["in-constitution-rights"],
            top_k=5,
            messages=[],
            active_citation=None,
            error_banner=None,
            inspect_doc_id="in-constitution-rights",
            inspect_chunks=[],
            corpus_query="",
            corpus_search_res=None,
            api_preset="chat",
            api_body="{}",
            api_result=None,
            source_files=[],
            active_source_file="app.py",
        )
        self.assertNotIn("<script", html_out.lower())
        self.assertNotIn("IndicaRAG", html_out)
        self.assertIn('/static/style.css', html_out)
        self.assertIn('Index PDF into Knowledge Base', html_out)

    def test_parse_multipart_form_extracts_pdf_and_fields(self):
        from app import parse_multipart_form

        boundary = "----TestBoundary123"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="title"\r\n\r\n'
            "My Spec\r\n"
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="spec.txt"\r\n'
            "Content-Type: text/plain\r\n\r\n"
            "Kubernetes pods scale automatically.\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        fields, file_info = parse_multipart_form(
            f"multipart/form-data; boundary={boundary}", body
        )
        self.assertEqual(fields.get("title"), "My Spec")
        self.assertIsNotNone(file_info)
        self.assertEqual(file_info["filename"], "spec.txt")
        self.assertIn(b"Kubernetes pods", file_info["bytes"])

    def test_build_project_zip_contains_required_files(self):
        import io
        import zipfile
        from pathlib import Path
        from zip_builder import build_project_zip_bytes

        base_dir = Path(__file__).resolve().parent
        raw_zip = build_project_zip_bytes(base_dir)
        self.assertTrue(raw_zip.startswith(b"PK"))

        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            names = set(zf.namelist())
            for expected in (
                "pdf-rag-python/README.md",
                "pdf-rag-python/.gitignore",
                "pdf-rag-python/.env.example",
                "pdf-rag-python/requirements.txt",
                "pdf-rag-python/app.py",
                "pdf-rag-python/flask_app.py",
                "pdf-rag-python/rag_engine.py",
                "pdf-rag-python/pdf_utils.py",
                "pdf-rag-python/html_renderer.py",
                "pdf-rag-python/static/style.css",
                "pdf-rag-python/test_rag.py",
            ):
                self.assertIn(expected, names)
            self.assertNotIn("pdf-rag-python/.env", names)


if __name__ == "__main__":
    unittest.main()
