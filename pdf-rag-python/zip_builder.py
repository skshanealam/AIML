"""Builds a clean, GitHub-ready ZIP archive of the complete Python + HTML/CSS project."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import List

ARCHIVE_ROOT = "pdf-rag-python"

PROJECT_FILES: List[str] = [
    "README.md",
    ".gitignore",
    ".env.example",
    "requirements.txt",
    "app.py",
    "flask_app.py",
    "store.py",
    "rag_engine.py",
    "pdf_utils.py",
    "indian_dataset.py",
    "html_renderer.py",
    "zip_builder.py",
    "test_rag.py",
    "static/style.css",
]


def build_project_zip_bytes(base_dir: Path) -> bytes:
    """Packages all Python, HTML/CSS, test, and GitHub project files into an in-memory ZIP."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path in PROJECT_FILES:
            full_path = base_dir / rel_path
            if full_path.exists() and full_path.is_file():
                zf.write(full_path, arcname=f"{ARCHIVE_ROOT}/{rel_path}")
    return buf.getvalue()
