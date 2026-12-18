"""Pure-Python Hybrid RAG Engine (Chunking, BM25, Vector Cosine, and Gemini REST API)."""

from __future__ import annotations

import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

EMBEDDING_MODEL = "gemini-embedding-2"
CHAT_MODEL = "gemini-4-hydrogen"
FALLBACK_CHAT_MODEL = "gemini-3.5-flash-lite"

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were",
    "will", "with", "this", "these", "those", "what", "which", "who", "how",
    "when", "where", "why", "can", "could", "should", "would", "into", "about",
}


def get_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key == "MY_GEMINI_API_KEY":
        return ""
    return key


def tokenize_text(text: str) -> List[str]:
    cleaned = text.lower().replace("₹", " inr ")
    cleaned = re.sub(r"[^a-z0-9\s-]", " ", cleaned)
    tokens = [t.strip("-") for t in cleaned.split() if len(t.strip("-")) > 1]
    return [t for t in tokens if t not in STOP_WORDS]


def chunk_document_pages(
    pages: List[Dict[str, Any]],
    doc_meta: Dict[str, Any],
    max_words: int = 150,
    overlap_words: int = 30,
) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    counter = 0

    for page in pages:
        cleaned = re.sub(r"\s+", " ", page.get("text", "")).strip()
        if not cleaned:
            continue

        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
        current: List[str] = []

        for sentence in sentences:
            words = sentence.split()
            if len(current) + len(words) > max_words and current:
                chunk_text = " ".join(current)
                chunks.append({
                    "id": f"{doc_meta['id']}-c{counter + 1}",
                    "docId": doc_meta["id"],
                    "docTitle": doc_meta["title"],
                    "filename": doc_meta["filename"],
                    "category": doc_meta["category"],
                    "pageNumber": page["pageNumber"],
                    "sectionTitle": page.get("sectionTitle") or f"Page {page['pageNumber']}",
                    "chunkIndex": counter,
                    "text": chunk_text,
                    "wordCount": len(current),
                    "embedding": None,
                })
                counter += 1
                overlap = current[-overlap_words:] if overlap_words > 0 else []
                current = overlap + words
            else:
                current.extend(words)

        if current:
            chunk_text = " ".join(current)
            chunks.append({
                "id": f"{doc_meta['id']}-c{counter + 1}",
                "docId": doc_meta["id"],
                "docTitle": doc_meta["title"],
                "filename": doc_meta["filename"],
                "category": doc_meta["category"],
                "pageNumber": page["pageNumber"],
                "sectionTitle": page.get("sectionTitle") or f"Page {page['pageNumber']}",
                "chunkIndex": counter,
                "text": chunk_text,
                "wordCount": len(current),
                "embedding": None,
            })
            counter += 1

    return chunks


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    return (dot / denom) if denom > 0 else 0.0


def compute_bm25_scores(query: str, chunks: List[Dict[str, Any]]) -> List[float]:
    q_terms = tokenize_text(query)
    if not q_terms or not chunks:
        return [0.0 for _ in chunks]

    doc_tokens = [
        tokenize_text(f"{c['docTitle']} {c['sectionTitle']} {c['text']}") for c in chunks
    ]
    avg_len = sum(len(t) for t in doc_tokens) / max(1, len(doc_tokens))
    total_docs = len(chunks)
    k1, b = 1.5, 0.75

    idf: Dict[str, float] = {}
    for term in set(q_terms):
        df = sum(1 for tokens in doc_tokens if term in tokens)
        idf[term] = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))

    scores: List[float] = []
    for tokens in doc_tokens:
        if not tokens:
            scores.append(0.0)
            continue
        score = 0.0
        for term in q_terms:
            tf = tokens.count(term)
            if tf == 0:
                continue
            num = tf * (k1 + 1.0)
            den = tf + k1 * (1.0 - b + b * (len(tokens) / max(1.0, avg_len)))
            score += idf[term] * (num / den)
        scores.append(score)
    return scores


def _post_gemini_json(path: str, payload: Dict[str, Any], timeout: int = 35) -> Dict[str, Any]:
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not configured on the server. Add your Gemini API key in Settings > Secrets."
        )
    url = f"https://generativelanguage.googleapis.com/v1beta/{path}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": "aistudio-build",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="ignore")
        readable = body_text
        try:
            parsed = json.loads(body_text)
            readable = parsed.get("error", {}).get("message", body_text)
        except Exception:
            pass
        raise RuntimeError(f"HTTP {exc.code}: {readable}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting Gemini API: {exc.reason}") from exc


def embed_texts_batch(texts: List[str]) -> List[Optional[List[float]]]:
    if not get_api_key() or not texts:
        return [None for _ in texts]

    results: List[Optional[List[float]]] = []
    batch_size = 20
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        try:
            resp = _post_gemini_json(
                f"models/{EMBEDDING_MODEL}:batchEmbedContents",
                {
                    "requests": [
                        {
                            "model": f"models/{EMBEDDING_MODEL}",
                            "content": {"parts": [{"text": t}]},
                        }
                        for t in batch
                    ]
                },
                timeout=20,
            )
            embs = resp.get("embeddings", [])
            for j in range(len(batch)):
                vals = embs[j].get("values") if j < len(embs) else None
                results.append(vals if isinstance(vals, list) else None)
        except Exception:
            results.extend([None for _ in batch])
    return results


def embed_single_query(query: str) -> Optional[List[float]]:
    if not get_api_key() or not query.strip():
        return None
    try:
        resp = _post_gemini_json(
            f"models/{EMBEDDING_MODEL}:embedContent",
            {
                "model": f"models/{EMBEDDING_MODEL}",
                "content": {"parts": [{"text": query}]},
            },
            timeout=12,
        )
        vals = resp.get("embedding", {}).get("values")
        return vals if isinstance(vals, list) else None
    except Exception:
        return None


def hybrid_retrieve(
    query: str,
    chunks: List[Dict[str, Any]],
    query_embedding: Optional[List[float]] = None,
    doc_ids: Optional[List[str]] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    allowed = set(doc_ids) if doc_ids else None
    pool = [c for c in chunks if allowed is None or c["docId"] in allowed]
    if not pool:
        return []

    lexical_raw = compute_bm25_scores(query, pool)
    max_lex = max([0.0001] + lexical_raw)

    ranked: List[Dict[str, Any]] = []
    for idx, chunk in enumerate(pool):
        lex_score = min(1.0, lexical_raw[idx] / max_lex)
        sem_score = 0.0
        has_vec = bool(query_embedding and chunk.get("embedding"))
        if has_vec:
            sem_score = max(0.0, cosine_similarity(query_embedding, chunk["embedding"]))

        combined = (0.68 * sem_score + 0.32 * lex_score) if has_vec else lex_score
        ranked.append({
            "chunk": chunk,
            "semanticScore": round(sem_score, 4),
            "lexicalScore": round(lex_score, 4),
            "combinedScore": round(combined, 4),
        })

    ranked.sort(key=lambda item: item["combinedScore"], reverse=True)
    selected = ranked[: max(1, top_k)]
    for idx, item in enumerate(selected, start=1):
        item["citationIndex"] = idx
    return selected


def format_citation_context(retrieved: List[Dict[str, Any]]) -> str:
    blocks = []
    for item in retrieved:
        c = item["chunk"]
        blocks.append(
            f"[{item['citationIndex']}] Source: {c['docTitle']} "
            f"(File: {c['filename']}, Page {c['pageNumber']}, Section: {c['sectionTitle']})\n"
            f"{c['text']}"
        )
    return "\n\n".join(blocks)


def generate_grounded_answer(
    question: str,
    retrieved: List[Dict[str, Any]],
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    context_block = format_citation_context(retrieved)
    hist_list = (history or [])[-6:]
    recent_history = "\n".join(
        f"{'User' if m.get('role') == 'user' else 'Assistant'}: {m.get('content', '')}"
        for m in hist_list
    )

    prompt_parts = []
    if recent_history:
        prompt_parts.append(f"Recent conversation:\n{recent_history}\n")
    prompt_parts.append(f"Retrieved PDF passages:\n{context_block}\n")
    prompt_parts.append(f"User question: {question}")
    prompt = "\n".join(prompt_parts)

    system_instruction = (
        "You are a precise document-grounded PDF research assistant. "
        "Answer strictly using the provided Retrieved PDF passages from the active documents. "
        "Cite your claims inline with bracketed numbers like [1] or [2] matching the numbered passages. "
        "Preserve exact figures, units, dates, section references, and terminology from the source PDF. "
        "If the passages do not contain enough evidence to answer part of the question, state that clearly instead of guessing."
    )

    attempts = [
        (CHAT_MODEL, True),
        (FALLBACK_CHAT_MODEL, False),
    ]
    last_error: Optional[Exception] = None

    for idx, (model_name, use_low_thinking) in enumerate(attempts):
        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        }
        if use_low_thinking:
            payload["generationConfig"] = {"thinkingConfig": {"thinkingLevel": "LOW"}}

        t0 = time.time()
        try:
            resp = _post_gemini_json(f"models/{model_name}:generateContent", payload, timeout=40)
            candidates = resp.get("candidates", [])
            text_parts = []
            if candidates:
                for part in candidates[0].get("content", {}).get("parts", []):
                    if not part.get("thought") and isinstance(part.get("text"), str):
                        text_parts.append(part["text"])
            answer = "".join(text_parts).strip()
            if not answer:
                raise RuntimeError("The model returned an empty response. Please try again.")
            return {
                "answer": answer,
                "model": model_name,
                "generationMs": int((time.time() - t0) * 1000),
            }
        except Exception as exc:
            last_error = exc
            msg = str(exc).upper()
            retryable = any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"))
            if idx < len(attempts) - 1 and retryable:
                time.sleep(0.5)
                continue
            raise

    raise RuntimeError(str(last_error) if last_error else "Failed to generate answer.")
