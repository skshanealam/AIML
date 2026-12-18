"""Pure-Python PDF text extractor and multi-page PDF binary generator.

Uses pypdf automatically when installed, and falls back to a built-in pure-Python
PDF parser (zlib stream decompression + BT/ET text operator decoding) so PDF upload
and viewing work out of the box with zero external dependencies.
"""

from __future__ import annotations

import io
import re
import zlib
from typing import Any, Dict, List

_PDF_CACHE: Dict[str, bytes] = {}


def sanitize_winansi(text: str) -> str:
    replacements = {
        "₹": "Rs. ",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "—": "-",
        "–": "-",
        "°": " deg ",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return re.sub(r"[^\x20-\x7E\n]", " ", text)


def _escape_pdf_literal(text: str) -> str:
    return (
        sanitize_winansi(text)
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def _wrap_lines(text: str, max_chars: int) -> List[str]:
    words = sanitize_winansi(text).split()
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > max_chars:
            if current:
                lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def build_dataset_pdf_bytes(entry: Dict[str, Any]) -> bytes:
    """Builds a valid multi-page A4 PDF 1.4 binary using pure Python."""
    doc_id = entry["meta"]["id"]
    if doc_id in _PDF_CACHE:
        return _PDF_CACHE[doc_id]

    meta = entry["meta"]
    pages = entry["pages"]
    total_pages = len(pages)

    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog, 2: Pages (placeholders overwritten once page IDs known)
    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font_regular_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    )
    font_bold_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"
    )

    page_ids: List[int] = []

    for page_data in pages:
        commands: List[str] = []
        cursor_y = 786

        # Header title
        title_text = _escape_pdf_literal(meta["title"])
        commands.append(
            f"BT /F2 13 Tf 50 {cursor_y} Td ({title_text}) Tj ET"
        )
        cursor_y -= 18

        sub_text = _escape_pdf_literal(
            f"{meta['authorOrMinistry']} | {meta['category']} | Page {page_data['pageNumber']} of {total_pages}"
        )
        commands.append(
            f"BT /F1 9 Tf 50 {cursor_y} Td ({sub_text}) Tj ET"
        )
        cursor_y -= 12

        # Horizontal divider
        commands.append(f"0.8 w 50 {cursor_y} m 545 {cursor_y} l S")
        cursor_y -= 24

        section_title = page_data.get("sectionTitle", "")
        if section_title:
            for h_line in _wrap_lines(section_title, 72):
                commands.append(
                    f"BT /F2 11.5 Tf 50 {cursor_y} Td ({_escape_pdf_literal(h_line)}) Tj ET"
                )
                cursor_y -= 17
            cursor_y -= 6

        for line in _wrap_lines(page_data["text"], 84):
            if cursor_y < 60:
                break
            commands.append(
                f"BT /F1 10.5 Tf 50 {cursor_y} Td ({_escape_pdf_literal(line)}) Tj ET"
            )
            cursor_y -= 16

        stream_bytes = "\n".join(commands).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )

        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 595.28 841.89] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids_ref = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(page_ids)} >>".encode("ascii")
    )

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: List[int] = [0]
    for idx, obj_body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{idx} 0 obj\n".encode("ascii"))
        out.write(obj_body)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))

    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )

    pdf_bytes = out.getvalue()
    _PDF_CACHE[doc_id] = pdf_bytes
    return pdf_bytes


def _decode_pdf_literal(raw: bytes) -> str:
    """Decodes PDF literal string bytes inside (...) handling escapes and octals."""
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == 92 and i + 1 < n:  # backslash
            nxt = raw[i + 1]
            if nxt == ord("n"):
                out.append(10)
                i += 2
            elif nxt == ord("r"):
                out.append(13)
                i += 2
            elif nxt == ord("t"):
                out.append(9)
                i += 2
            elif nxt == ord("b"):
                out.append(8)
                i += 2
            elif nxt == ord("f"):
                out.append(12)
                i += 2
            elif nxt in (ord("("), ord(")"), ord("\\")):
                out.append(nxt)
                i += 2
            elif nxt in (10, 13):
                i += 2
                if nxt == 13 and i < n and raw[i] == 10:
                    i += 1
            elif 48 <= nxt <= 55:  # octal
                oct_digits = bytes([nxt])
                j = i + 2
                while j < n and len(oct_digits) < 3 and 48 <= raw[j] <= 55:
                    oct_digits += bytes([raw[j]])
                    j += 1
                out.append(int(oct_digits, 8) & 0xFF)
                i = j
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return out.decode("latin-1", errors="replace")


def _extract_text_from_content_stream(stream_data: bytes, require_bt: bool = False) -> str:
    """Extracts readable text from a PDF content stream using BT/ET & Tj/TJ operators."""
    parts: List[str] = []
    text_blocks = re.findall(rb"BT(.*?)ET", stream_data, flags=re.DOTALL)
    if require_bt and not text_blocks:
        return ""
    targets = text_blocks if text_blocks else [stream_data]

    for block in targets:
        i = 0
        n = len(block)
        block_tokens: List[str] = []
        while i < n:
            b = block[i]
            if b == 40:  # '('
                depth = 1
                start = i + 1
                j = start
                while j < n and depth > 0:
                    if block[j] == 92:
                        j += 2
                        continue
                    if block[j] == 40:
                        depth += 1
                    elif block[j] == 41:
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                decoded = _decode_pdf_literal(block[start:j])
                if decoded:
                    block_tokens.append(decoded)
                i = j + 1
            elif b == 60 and (i + 1 >= n or block[i + 1] != 60):
                end = block.find(b">", i + 1)
                if end != -1:
                    hex_str = re.sub(rb"\s+", b"", block[i + 1 : end])
                    if len(hex_str) % 2 == 1:
                        hex_str += b"0"
                    try:
                        raw_bytes = bytes.fromhex(hex_str.decode("ascii"))
                        if len(raw_bytes) >= 2 and raw_bytes[0] == 0:
                            decoded = raw_bytes.decode("utf-16-be", errors="ignore")
                        else:
                            decoded = raw_bytes.decode("latin-1", errors="ignore")
                        if decoded:
                            block_tokens.append(decoded)
                    except Exception:
                        pass
                    i = end + 1
                else:
                    i += 1
            else:
                i += 1
        if block_tokens:
            parts.append("".join(block_tokens))

    joined = " ".join(parts)
    return re.sub(r"\s+", " ", joined).strip()


def _decompress_stream_body(obj_body: bytes) -> Optional[bytes]:
    sm = re.search(rb"stream\r?\n(.*?)\r?\n?endstream", obj_body, flags=re.DOTALL)
    if not sm:
        return None
    raw_stream = sm.group(1)
    if b"/FlateDecode" in obj_body or b"/Fl" in obj_body:
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                return zlib.decompress(raw_stream, wbits)
            except Exception:
                continue
    try:
        return zlib.decompress(raw_stream)
    except Exception:
        return raw_stream


def _extract_pages_pure_python(file_bytes: bytes) -> List[Dict[str, Any]]:
    """Extracts pages from PDF 1.4/1.5+ binaries without external libraries."""
    obj_map: Dict[int, bytes] = {}
    for match in re.finditer(rb"(\d+)\s+\d+\s+obj\b(.*?)endobj", file_bytes, flags=re.DOTALL):
        obj_num = int(match.group(1))
        obj_map[obj_num] = match.group(2)

    # Unpack PDF 1.5 /Type /ObjStm compressed object streams
    for body in list(obj_map.values()):
        if re.search(rb"/Type\s*/ObjStm\b", body):
            first_m = re.search(rb"/First\s+(\d+)", body)
            n_m = re.search(rb"/N\s+(\d+)", body)
            decompressed = _decompress_stream_body(body)
            if first_m and n_m and decompressed:
                first_off = int(first_m.group(1))
                count = int(n_m.group(1))
                header_tokens = decompressed[:first_off].decode("ascii", errors="ignore").split()
                pairs = []
                for idx in range(0, min(len(header_tokens) - 1, count * 2), 2):
                    try:
                        pairs.append((int(header_tokens[idx]), int(header_tokens[idx + 1])))
                    except ValueError:
                        pass
                body_slice = decompressed[first_off:]
                for idx, (inner_id, inner_off) in enumerate(pairs):
                    end_off = pairs[idx + 1][1] if idx + 1 < len(pairs) else len(body_slice)
                    obj_map[inner_id] = body_slice[inner_off:end_off]

    def read_stream_text(obj_body: bytes) -> str:
        if re.search(rb"/Type\s*/(ObjStm|XRef|Metadata)\b|/Subtype\s*/(Image|XML)\b", obj_body):
            return ""
        data = _decompress_stream_body(obj_body)
        if not data:
            return ""
        return _extract_text_from_content_stream(data, require_bt=False)

    page_texts: List[str] = []
    for obj_num in sorted(obj_map.keys()):
        body = obj_map[obj_num]
        if re.search(rb"/Type\s*/Page\b(?!s)", body):
            texts_for_page: List[str] = []
            arr_m = re.search(rb"/Contents\s*\[(.*?)\]", body, flags=re.DOTALL)
            if arr_m:
                refs = re.findall(rb"(\d+)\s+\d+\s+R", arr_m.group(1))
                for r in refs:
                    ref_body = obj_map.get(int(r))
                    if ref_body:
                        t = read_stream_text(ref_body)
                        if t:
                            texts_for_page.append(t)
            else:
                single_m = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R", body)
                if single_m:
                    ref_body = obj_map.get(int(single_m.group(1)))
                    if ref_body:
                        t = read_stream_text(ref_body)
                        if t:
                            texts_for_page.append(t)
            combined = re.sub(r"\s+", " ", " ".join(texts_for_page)).strip()
            if combined:
                page_texts.append(combined)

    if not page_texts:
        for body in obj_map.values():
            if re.search(rb"/Type\s*/(ObjStm|XRef|Metadata)\b|/Subtype\s*/(Image|XML)\b", body):
                continue
            data = _decompress_stream_body(body)
            if data:
                t = _extract_text_from_content_stream(data, require_bt=True)
                if t and len(t) > 10:
                    page_texts.append(t)

    pages: List[Dict[str, Any]] = []
    for idx, text in enumerate(page_texts, start=1):
        first_sentence = text.split(".")[0].strip()[:68]
        pages.append({
            "pageNumber": idx,
            "sectionTitle": first_sentence or f"Page {idx}",
            "text": text,
        })
    return pages


def extract_document_pages(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """Extracts page-indexed text from PDF, TXT, or Markdown files."""
    lower = (filename or "").lower()
    if lower.endswith(".txt") or lower.endswith(".md"):
        text = file_bytes.decode("utf-8", errors="ignore").strip()
        words = text.split()
        if not words:
            raise ValueError("The uploaded text file is empty.")
        pages: List[Dict[str, Any]] = []
        words_per_page = 450
        for idx in range(0, len(words), words_per_page):
            slice_text = " ".join(words[idx : idx + words_per_page])
            first_sentence = slice_text.split(".")[0].strip()[:68]
            pages.append({
                "pageNumber": len(pages) + 1,
                "sectionTitle": first_sentence or f"Section {len(pages) + 1}",
                "text": slice_text,
            })
        return pages

    # Try pypdf if available locally
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(io.BytesIO(file_bytes))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            extracted = re.sub(r"\s+", " ", (page.extract_text() or "").strip())
            if extracted:
                first_sentence = extracted.split(".")[0].strip()[:68]
                pages.append({
                    "pageNumber": idx,
                    "sectionTitle": first_sentence or f"Page {idx}",
                    "text": extracted,
                })
        if pages:
            return pages
    except ImportError:
        pass
    except Exception:
        pass

    pages = _extract_pages_pure_python(file_bytes)
    if not pages:
        raise ValueError(
            "No extractable text was found in this PDF. Please upload a text-based PDF, .txt, or .md file."
        )
    return pages
