"""Pure HTML5 server-side renderer (zero client-side JavaScript)."""

from __future__ import annotations

import html
import json
import re
from typing import Any, Dict, List, Optional

PRESETS: Dict[str, Dict[str, str]] = {
    "chat": {
        "method": "POST",
        "path": "/api/chat",
        "description": "Run grounded RAG Q&A against uploaded PDFs & sample dataset",
        "body": json.dumps(
            {
                "question": "What is the UPI Lite offline limit and when did RBI launch Retail Digital Rupee?",
                "docIds": ["in-rbi-upi-payments"],
                "topK": 4,
            },
            indent=2,
        ),
    },
    "search": {
        "method": "POST",
        "path": "/api/search",
        "description": "Retrieve ranked chunks using Gemini embeddings + BM25 lexical scoring",
        "body": json.dumps(
            {
                "query": "Chandrayaan-3 Vikram lander Shiv Shakti Point",
                "topK": 3,
            },
            indent=2,
        ),
    },
    "documents": {
        "method": "GET",
        "path": "/api/documents",
        "description": "List all uploaded PDFs and sample documents with chunk counts",
        "body": "",
    },
}

GENERAL_PDF_PROMPTS = [
    {
        "topic": "Executive Summary",
        "question": "Summarize the main purpose, key sections, and conclusions of the active PDF document.",
    },
    {
        "topic": "Facts & Figures",
        "question": "Extract all important numbers, dates, names, and metrics mentioned in this document with page citations.",
    },
    {
        "topic": "Key Takeaways",
        "question": "What are the most important recommendations, rules, or action items stated in this PDF?",
    },
    {
        "topic": "Definitions & Terms",
        "question": "List and explain the core concepts, requirements, or technical terms covered in this file.",
    },
]

SAMPLE_PROMPTS = [
    {
        "topic": "Sample · Constitutional Law",
        "question": "What are the five writs under Article 32 and how did Article 21 expand under Supreme Court rulings?",
    },
    {
        "topic": "Sample · Digital Payments",
        "question": "How do UPI Lite and UPI 123PAY work, and how does the Retail Digital Rupee (e₹-R) integrate with UPI QR?",
    },
    {
        "topic": "Sample · Union Budget",
        "question": "What is India’s fiscal deficit target, infrastructure capex allocation, and PM Surya Ghar rooftop solar subsidy?",
    },
    {
        "topic": "Sample · Space & Energy",
        "question": "Summarize Chandrayaan-3 scientific findings, Aditya-L1 orbit details, and India’s 2030 Green Hydrogen target.",
    },
]

# Inline Lucide-style SVG icons
ICON_UPLOAD = '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>'
ICON_FILE = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>'
ICON_EXT = '<svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>'
ICON_TRASH = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>'
ICON_LAYERS = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>'
ICON_RESET = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>'
ICON_SEND = '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>'
ICON_BOOK = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>'
ICON_SEARCH = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>'
ICON_PLAY = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="5 3 19 12 5 21 5 3"/></svg>'
ICON_DOWNLOAD = '<svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>'
ICON_CHECK = '<svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>'


def esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _render_inline(text: str, available_indices: set[int]) -> str:
    tokens = re.split(r"(\[\d+\]|\*\*[^*]+\*\*)", text)
    out: List[str] = []
    for tok in tokens:
        cit_m = re.match(r"^\[(\d+)\]$", tok)
        if cit_m:
            num = int(cit_m.group(1))
            if num in available_indices:
                out.append(
                    f'<a href="/?tab=chat&citation={num}&panel=evidence#evidence" '
                    f'class="citation-chip" title="Inspect source passage [{num}]">[{num}]</a>'
                )
                continue
        bold_m = re.match(r"^\*\*([^*]+)\*\*$", tok)
        if bold_m:
            out.append(f'<strong class="answer-strong">{esc(bold_m.group(1))}</strong>')
            continue
        out.append(esc(tok))
    return "".join(out)


def _render_answer_html(text: str, citations: List[Dict[str, Any]]) -> str:
    blocks = [b for b in re.split(r"\n{2,}", text or "") if b.strip()]
    available = {int(c["citationIndex"]) for c in citations}
    parts: List[str] = []

    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        has_bullets = any(re.match(r"^\s*([*-]|\d+\.)\s+", ln) for ln in lines)
        if not has_bullets:
            parts.append(f'<p class="answer-p">{_render_inline(" ".join(lines), available)}</p>')
            continue

        list_items: List[str] = []
        for ln in lines:
            bm = re.match(r"^\s*([*-]|\d+\.)\s+(.*)$", ln)
            if bm:
                marker = bm.group(1)
                content = bm.group(2)
                bullet_char = marker if re.match(r"^\d+\.$", marker) else "•"
                list_items.append(
                    '<div class="answer-bullet-row">'
                    f'<span class="answer-bullet-mark">{esc(bullet_char)}</span>'
                    f'<div class="answer-bullet-body">{_render_inline(content, available)}</div>'
                    "</div>"
                )
            else:
                list_items.append(f'<p class="answer-p">{_render_inline(ln, available)}</p>')
        parts.append(f'<div class="answer-list">{"".join(list_items)}</div>')

    return "".join(parts)


def _render_doc_row(doc: Dict[str, Any], selected_ids: set[str], panel: str) -> str:
    doc_id = doc["id"]
    checked = doc_id in selected_ids
    row_cls = "doc-row is-checked" if checked else "doc-row"
    chk_cls = "checkbox-btn is-checked" if checked else "checkbox-btn"
    chk_inner = ICON_CHECK if checked else ""

    remove_html = ""
    if doc.get("sourceType") == "uploaded_pdf":
        remove_html = (
            f'<form method="POST" action="/documents/{esc(doc_id)}/delete" class="inline-form">'
            f'<input type="hidden" name="tab" value="chat" />'
            f'<input type="hidden" name="panel" value="{esc(panel)}" />'
            f'<button type="submit" class="doc-remove-btn" aria-label="Remove {esc(doc["title"])}">'
            f"{ICON_TRASH}<span>Remove</span></button></form>"
        )

    return (
        f'<div class="{row_cls}">'
        '  <div class="doc-row-inner">'
        '    <form method="POST" action="/scope/toggle" class="inline-form">'
        f'      <input type="hidden" name="docId" value="{esc(doc_id)}" />'
        f'      <input type="hidden" name="panel" value="{esc(panel)}" />'
        f'      <button type="submit" class="{chk_cls}" role="checkbox" aria-checked="{"true" if checked else "false"}" '
        f'aria-label="Toggle {esc(doc["title"])}">{chk_inner}</button>'
        "    </form>"
        '    <div class="doc-row-body">'
        f'      <form method="POST" action="/scope/toggle" class="inline-form block-form">'
        f'        <input type="hidden" name="docId" value="{esc(doc_id)}" />'
        f'        <input type="hidden" name="panel" value="{esc(panel)}" />'
        f'        <button type="submit" class="doc-title-btn">{esc(doc["title"])}</button>'
        "      </form>"
        '      <div class="doc-meta-line">'
        f'        <span>{esc(doc["category"])}</span><span aria-hidden="true">·</span>'
        f'        <span>{doc["pageCount"]} pp</span><span aria-hidden="true">·</span>'
        f'        <span>{doc["chunkCount"]} chunks</span>'
        "      </div>"
        '      <div class="doc-actions-line">'
        f'        <a href="/api/documents/{esc(doc_id)}/pdf" target="_blank" rel="noreferrer" class="doc-pdf-link">'
        f"          {ICON_FILE}<span>PDF</span>{ICON_EXT}</a>"
        f"        {remove_html}"
        "      </div>"
        "    </div>"
        "  </div>"
        "</div>"
    )


def _render_chat_view(
    *,
    panel: str,
    documents: List[Dict[str, Any]],
    selected_doc_ids: List[str],
    top_k: int,
    messages: List[Dict[str, Any]],
    active_citation: Optional[int],
) -> str:
    selected_set = set(selected_doc_ids)
    uploaded_docs = [d for d in documents if d.get("sourceType") == "uploaded_pdf"]
    sample_docs = [d for d in documents if d.get("sourceType") != "uploaded_pdf"]
    all_selected = len(documents) > 0 and len(selected_doc_ids) == len(documents)

    latest_asst = next(
        (m for m in reversed(messages) if m.get("role") == "assistant" and m.get("citations")),
        None,
    )
    active_citations: List[Dict[str, Any]] = latest_asst.get("citations", []) if latest_asst else []
    selected_cit = next(
        (c for c in active_citations if c["citationIndex"] == active_citation),
        active_citations[0] if active_citations else None,
    )

    uploaded_section = (
        '<div class="doc-list">'
        + "".join(_render_doc_row(d, selected_set, panel) for d in uploaded_docs)
        + "</div>"
        if uploaded_docs
        else (
            '<div class="sidebar-empty">'
            '<p class="sidebar-empty-text">No custom PDFs uploaded yet. Upload any PDF to chat strictly against your file.</p>'
            '<a href="/?tab=chat&modal=upload" class="link-accent">Upload a PDF file</a>'
            "</div>"
        )
    )

    sample_section = '<div class="doc-list">' + "".join(
        _render_doc_row(d, selected_set, panel) for d in sample_docs
    ) + "</div>"

    topk_buttons = "".join(
        f'<form method="POST" action="/scope/topk" class="topk-form">'
        f'<input type="hidden" name="topK" value="{k}" />'
        f'<input type="hidden" name="panel" value="{esc(panel)}" />'
        f'<button type="submit" class="topk-btn {"is-active" if top_k == k else ""}">Top {k}</button>'
        f"</form>"
        for k in (3, 5, 8)
    )

    sidebar_html = f"""
    <aside aria-label="Knowledge base document filters" class="sidebar {"is-mobile-active" if panel == "sources" else ""}">
      <div class="panel-header">
        <div>
          <h2 class="panel-title">Knowledge Sources</h2>
          <p class="panel-subtitle">{len(selected_doc_ids)} of {len(documents)} active</p>
        </div>
        <form method="POST" action="/scope/toggle-all" class="inline-form">
          <input type="hidden" name="panel" value="{esc(panel)}" />
          <button type="submit" class="link-accent-btn">{"Deselect all" if all_selected else "Select all"}</button>
        </form>
      </div>
      <div class="sidebar-scroll">
        <div class="sidebar-section-bar">
          <span>Your Uploaded PDFs</span>
          <span class="mono-count">{len(uploaded_docs)}</span>
        </div>
        {uploaded_section}
        <div class="sidebar-section-bar">
          <span>Sample Dataset (India)</span>
          <span class="mono-count">{len(sample_docs)}</span>
        </div>
        {sample_section}
      </div>
      <div class="sidebar-footer">
        <div>
          <span class="field-label-sm">Passages per query</span>
          <div class="topk-grid">{topk_buttons}</div>
        </div>
        <a href="/?tab=chat&modal=upload" class="btn btn-secondary btn-full">
          {ICON_UPLOAD}<span>Add Custom PDF</span>
        </a>
      </div>
    </aside>
    """

    prompts = GENERAL_PDF_PROMPTS if uploaded_docs else SAMPLE_PROMPTS
    prompt_heading = (
        "Suggested questions for your uploaded PDF"
        if uploaded_docs
        else "Or test immediately with the included sample dataset"
    )

    if not messages:
        prompt_cards = "".join(
            f'<form method="POST" action="/chat" class="prompt-card-form">'
            f'<input type="hidden" name="question" value="{esc(p["question"])}" />'
            f'<button type="submit" class="prompt-card">'
            f'<div class="prompt-topic">{esc(p["topic"])}</div>'
            f'<p class="prompt-question">{esc(p["question"])}</p>'
            f"</button></form>"
            for p in prompts
        )
        chat_body = f"""
        <div class="empty-state">
          <div class="empty-hero">
            <h1 class="hero-title">Upload any PDF and ask grounded questions</h1>
            <p class="hero-subtitle">
              Index research papers, contracts, resumes, manuals, or reports of any kind.
              Answers cite exact page numbers and passages from your active documents.
            </p>
            <div class="hero-cta-row">
              <a href="/?tab=chat&modal=upload" class="btn btn-primary">{ICON_UPLOAD}<span>Upload Any PDF</span></a>
              <span class="hero-hint">Supports .pdf, .txt, and .md · Automatically scopes chat to your uploaded file</span>
            </div>
          </div>
          <div class="starter-section">
            <div class="starter-label">{esc(prompt_heading)}</div>
            <div class="starter-grid">{prompt_cards}</div>
          </div>
        </div>
        """
    else:
        rendered_msgs: List[str] = []
        for msg in messages:
            if msg["role"] == "user":
                rendered_msgs.append(
                    f'<div class="msg-user-wrap"><div class="msg-user">{esc(msg["content"])}</div></div>'
                )
            elif msg.get("error"):
                rendered_msgs.append(
                    '<div role="alert" class="alert-error">'
                    '<div class="alert-title">Unable to generate grounded response</div>'
                    f'<div class="alert-body">{esc(msg["error"])}</div>'
                    "</div>"
                )
            else:
                cits = msg.get("citations") or []
                mode_label = (
                    "Hybrid vector + BM25" if msg.get("retrievalMode") == "hybrid" else "BM25 lexical"
                )
                inspect_link = ""
                if cits:
                    first_idx = cits[0]["citationIndex"]
                    inspect_link = (
                        f'<a href="/?tab=chat&citation={first_idx}&panel=evidence#evidence" class="inspect-link">'
                        f"{ICON_BOOK}<span>Inspect {len(cits)} sources</span></a>"
                    )
                rendered_msgs.append(
                    '<article class="msg-assistant">'
                    f'  <div class="msg-assistant-body">{_render_answer_html(msg["content"], cits)}</div>'
                    '  <div class="msg-assistant-footer">'
                    '    <div class="msg-meta">'
                    f'      <span>{esc(msg.get("model", "gemini-4-hydrogen"))}</span>'
                    '      <span aria-hidden="true">·</span>'
                    f'      <span>{esc(mode_label)}</span>'
                    '      <span aria-hidden="true">·</span>'
                    f'      <span>{msg.get("retrievalMs", 0)} ms retrieval</span>'
                    "    </div>"
                    f"    {inspect_link}"
                    "  </div>"
                    "</article>"
                )
        chat_body = f'<div class="messages-thread">{"".join(rendered_msgs)}</div>'

    clear_btn = (
        '<form method="POST" action="/chat/clear" class="inline-form">'
        f'<button type="submit" class="btn-clear">{ICON_RESET}<span>Clear chat</span></button>'
        "</form>"
        if messages
        else ""
    )

    composer_disabled = "disabled" if not selected_doc_ids else ""
    composer_placeholder = (
        "Select a document in Sources..."
        if not selected_doc_ids
        else "Ask a question about your PDFs..."
    )

    main_html = f"""
    <main class="chat-main {"is-mobile-active" if panel == "chat" else ""}">
      <div class="sub-toolbar">
        <div class="scope-indicator">
          {ICON_LAYERS}
          <span class="truncate">Active scope: {len(selected_doc_ids)} of {len(documents)} PDFs · Top {top_k} passages</span>
        </div>
        {clear_btn}
      </div>
      <div class="chat-scroll">{chat_body}</div>
      <div class="composer-bar">
        <form method="POST" action="/chat" class="composer-form">
          <div class="composer-input-wrap">
            <label for="rag-question-input" class="sr-only">Ask a question about your active PDFs</label>
            <textarea id="rag-question-input" name="question" rows="1" required {composer_disabled}
              placeholder="{esc(composer_placeholder)}" class="composer-textarea"></textarea>
          </div>
          <button type="submit" {composer_disabled} class="btn btn-primary composer-send-btn">
            {ICON_SEND}<span>Ask</span>
          </button>
        </form>
      </div>
    </main>
    """

    if not active_citations:
        evidence_body = (
            '<div class="evidence-empty">'
            f'<div class="evidence-empty-icon">{ICON_BOOK}</div>'
            '<p class="evidence-empty-title">No passages retrieved yet</p>'
            '<p class="evidence-empty-desc">Ask a question about an uploaded PDF or the sample dataset to inspect ranked chunks, page numbers, and scores.</p>'
            "</div>"
        )
    else:
        selected_card = ""
        if selected_cit:
            selected_card = f"""
            <div class="evidence-selected">
              <div class="evidence-selected-top">
                <div class="min-w-0">
                  <div class="evidence-cit-label">Citation [{selected_cit["citationIndex"]}] · Page {selected_cit["pageNumber"]}</div>
                  <h3 class="evidence-doc-title">{esc(selected_cit["docTitle"])}</h3>
                  <p class="evidence-section">{esc(selected_cit["sectionTitle"])}</p>
                </div>
                <a href="/api/documents/{esc(selected_cit["docId"])}/pdf" target="_blank" rel="noreferrer" class="btn btn-secondary btn-xs">
                  {ICON_FILE}<span>Open PDF</span>{ICON_EXT}
                </a>
              </div>
              <p class="evidence-excerpt-box">{esc(selected_cit["fullText"])}</p>
              <div class="metrics-grid">
                <div class="metric-box">
                  <span class="metric-label">Match Score</span>
                  <span class="metric-val">{selected_cit["combinedScore"] * 100:.1f}%</span>
                </div>
                <div class="metric-box">
                  <span class="metric-label">Semantic</span>
                  <span class="metric-val">{selected_cit["semanticScore"]:.2f}</span>
                </div>
                <div class="metric-box">
                  <span class="metric-label">BM25 Lexical</span>
                  <span class="metric-val">{selected_cit["lexicalScore"]:.2f}</span>
                </div>
              </div>
            </div>
            """

        ranked_items = "".join(
            f'<a href="/?tab=chat&citation={item["citationIndex"]}&panel=evidence#evidence" '
            f'class="ranked-item {"is-selected" if selected_cit and selected_cit["citationIndex"] == item["citationIndex"] else ""}">'
            '  <div class="ranked-item-top">'
            f'    <span class="ranked-item-name">[{item["citationIndex"]}] {esc(item["filename"])}</span>'
            f'    <span class="ranked-item-score">p.{item["pageNumber"]} · {item["combinedScore"] * 100:.0f}%</span>'
            "  </div>"
            f'  <p class="ranked-item-excerpt">{esc(item["excerpt"])}</p>'
            "</a>"
            for item in active_citations
        )
        evidence_body = (
            '<div class="evidence-scroll">'
            + selected_card
            + '<div class="ranked-list">'
            + f'<div class="ranked-list-header">{ICON_SEARCH}<span>All ranked passages</span></div>'
            + ranked_items
            + "</div></div>"
        )

    evidence_html = f"""
    <aside id="evidence" aria-label="Retrieved source evidence" class="evidence-panel {"is-mobile-active" if panel == "evidence" else ""}">
      <div class="panel-header">
        <div>
          <h2 class="panel-title">Source Evidence</h2>
          <p class="panel-subtitle">{"%d retrieved PDF passages" % len(active_citations) if active_citations else "Page-level citations appear here"}</p>
        </div>
      </div>
      {evidence_body}
    </aside>
    """

    mobile_switcher = f"""
    <div class="mobile-switcher">
      <a href="/?tab=chat&panel=chat" class="mobile-tab {"is-active" if panel == "chat" else ""}">Chat</a>
      <a href="/?tab=chat&panel=sources" class="mobile-tab {"is-active" if panel == "sources" else ""}">Sources ({len(selected_doc_ids)})</a>
      <a href="/?tab=chat&panel=evidence" class="mobile-tab {"is-active" if panel == "evidence" else ""}">Evidence ({len(active_citations)})</a>
    </div>
    """

    return f'<div class="workspace-shell">{mobile_switcher}{sidebar_html}{main_html}{evidence_html}</div>'


def _render_corpus_view(
    *,
    documents: List[Dict[str, Any]],
    inspect_doc_id: str,
    inspect_chunks: List[Dict[str, Any]],
    corpus_query: str,
    corpus_search_res: Optional[Dict[str, Any]],
) -> str:
    total_pages = sum(d["pageCount"] for d in documents)
    total_chunks = sum(d["chunkCount"] for d in documents)
    total_words = sum(d["wordCount"] for d in documents)
    active_doc = next((d for d in documents if d["id"] == inspect_doc_id), None)

    search_results_html = ""
    if corpus_search_res is not None:
        hits = corpus_search_res.get("citations", [])
        if hits:
            hit_rows = "".join(
                '<div class="search-hit">'
                '  <div class="search-hit-top">'
                f'    <span class="search-hit-title">[{h["citationIndex"]}] {esc(h["docTitle"])} · Page {h["pageNumber"]}</span>'
                f'    <span class="search-hit-score">Combined {h["combinedScore"] * 100:.1f}% · Sem {h["semanticScore"]:.2f} · BM25 {h["lexicalScore"]:.2f}</span>'
                "  </div>"
                f'  <p class="search-hit-text">{esc(h["fullText"])}</p>'
                "</div>"
                for h in hits
            )
            search_results_html = (
                '<div class="search-results">'
                f'<div class="search-results-meta">Top {len(hits)} matching passages ({corpus_search_res.get("retrievalMs", 0)} ms)</div>'
                f'<div class="divide-list">{hit_rows}</div>'
                "</div>"
            )
        else:
            search_results_html = '<div class="search-results"><p class="text-muted">No matching chunks found.</p></div>'

    table_rows = []
    for doc in documents:
        is_selected = doc["id"] == inspect_doc_id
        del_btn = ""
        if doc.get("sourceType") == "uploaded_pdf":
            del_btn = (
                f'<form method="POST" action="/documents/{esc(doc["id"])}/delete" class="inline-form">'
                '<input type="hidden" name="tab" value="corpus" />'
                f'<button type="submit" class="table-remove-btn">{ICON_TRASH}<span>Remove</span></button>'
                "</form>"
            )
        table_rows.append(
            f'<tr class="table-row {"is-selected" if is_selected else ""}">'
            "  <td>"
            f'    <a href="/?tab=corpus&doc={esc(doc["id"])}#chunks" class="table-doc-link">'
            f'      <div class="table-doc-title">{esc(doc["title"])}</div>'
            f'      <div class="table-doc-sub">{esc(doc["filename"])} · {esc(doc["authorOrMinistry"])}</div>'
            "    </a>"
            "  </td>"
            f'  <td class="nowrap">{esc(doc["category"])}</td>'
            f'  <td class="num">{doc["pageCount"]}</td>'
            f'  <td class="num">{doc["chunkCount"]}</td>'
            f'  <td class="num">{doc["wordCount"]:,}</td>'
            '  <td class="actions-cell">'
            '    <div class="table-actions">'
            f'      <a href="/api/documents/{esc(doc["id"])}/pdf" target="_blank" rel="noreferrer" class="table-pdf-link">'
            f"        {ICON_FILE}<span>View PDF</span>{ICON_EXT}</a>"
            f"      {del_btn}"
            "    </div>"
            "  </td>"
            "</tr>"
        )

    chunks_section = ""
    if active_doc:
        chunk_rows = "".join(
            '<div class="chunk-item">'
            '  <div class="chunk-item-top">'
            f'    <span class="chunk-item-label">Chunk {c["chunkIndex"] + 1} · Page {c["pageNumber"]} · {esc(c["sectionTitle"])}</span>'
            f'    <span class="mono-muted">{c["wordCount"]} words</span>'
            "  </div>"
            f'  <p class="chunk-item-text">{esc(c["text"])}</p>'
            "</div>"
            for c in inspect_chunks
        )
        chunks_section = f"""
        <section id="chunks" aria-label="Extracted document chunks" class="card overflow-hidden">
          <div class="card-header">
            <div>
              <h2 class="panel-title">Extracted Chunks · {esc(active_doc["title"])}</h2>
              <p class="panel-subtitle">{esc(active_doc["summary"])}</p>
            </div>
            <span class="mono-muted">{len(inspect_chunks)} chunks</span>
          </div>
          <div class="divide-list">{chunk_rows}</div>
        </section>
        """

    return f"""
    <main class="page-scroll">
      <div class="page-container">
        <div class="page-header-row">
          <div>
            <h1 class="page-title">Documents &amp; Chunk Inspector</h1>
            <p class="page-subtitle">Inspect extracted pages, vector chunks, and PDF files across your uploaded PDFs and sample documents.</p>
          </div>
          <a href="/?tab=corpus&modal=upload" class="btn btn-primary">{ICON_UPLOAD}<span>Index New PDF</span></a>
        </div>

        <div class="stats-strip">
          <div class="stat-cell"><span class="stat-label">Indexed Documents</span><span class="stat-value">{len(documents)}</span></div>
          <div class="stat-cell"><span class="stat-label">Total PDF Pages</span><span class="stat-value">{total_pages}</span></div>
          <div class="stat-cell"><span class="stat-label">Vector &amp; BM25 Chunks</span><span class="stat-value">{total_chunks}</span></div>
          <div class="stat-cell"><span class="stat-label">Indexed Words</span><span class="stat-value">{total_words:,}</span></div>
        </div>

        <section aria-label="Corpus chunk search" class="card card-pad">
          <form method="GET" action="/" class="search-form">
            <input type="hidden" name="tab" value="corpus" />
            <div class="search-input-wrap">
              <label for="corpus-search-input" class="sr-only">Search chunks across all PDFs</label>
              <span class="search-icon">{ICON_SEARCH}</span>
              <input id="corpus-search-input" type="text" name="q" value="{esc(corpus_query)}"
                placeholder="Search across all uploaded PDFs and sample documents..." class="input search-input" />
            </div>
            <button type="submit" class="btn btn-primary">Run Search</button>
          </form>
          {search_results_html}
        </section>

        <section aria-label="Document inventory" class="card overflow-hidden">
          <div class="card-header">
            <h2 class="panel-title">Indexed PDF Documents</h2>
            <span class="panel-subtitle">Click any document to inspect extracted chunks</span>
          </div>
          <div class="table-wrap">
            <table class="doc-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Category</th>
                  <th class="num">Pages</th>
                  <th class="num">Chunks</th>
                  <th class="num">Words</th>
                  <th class="num">Actions</th>
                </tr>
              </thead>
              <tbody>{"".join(table_rows)}</tbody>
            </table>
          </div>
        </section>

        {chunks_section}
      </div>
    </main>
    """


def _render_flask_view(
    *,
    api_preset: str,
    api_body: str,
    api_result: Optional[Dict[str, Any]],
    source_files: List[Dict[str, str]],
    active_source_file: str,
) -> str:
    spec = PRESETS.get(api_preset, PRESETS["chat"])
    preset_tabs = "".join(
        f'<a href="/?tab=flask&preset={k}" class="seg-tab {"is-active" if api_preset == k else ""}">'
        f'{PRESETS[k]["method"]} {PRESETS[k]["path"]}</a>'
        for k in ("chat", "search", "documents")
    )

    py_snippet = (
        f'import requests\n\nresp = requests.get("http://127.0.0.1:5000{spec["path"]}")\nprint(resp.json())'
        if spec["method"] == "GET"
        else f'import requests\n\npayload = {api_body or "{}"}\nresp = requests.post("http://127.0.0.1:5000{spec["path"]}", json=payload)\nprint(resp.json())'
    )

    body_editor = ""
    if spec["method"] == "POST":
        body_editor = (
            '<div>'
            '<label for="api-json-payload" class="field-label">Request JSON Body</label>'
            f'<textarea id="api-json-payload" name="body" rows="7" class="code-textarea">{esc(api_body)}</textarea>'
            "</div>"
        )

    response_box = (
        f'<pre class="code-block code-success">{esc(api_result["payload"])}</pre>'
        if api_result
        else '<div class="response-empty">Click &ldquo;Run Test Request&rdquo; to inspect the live JSON response payload and retrieved citations.</div>'
    )
    status_meta = (
        f'<span class="mono-muted">HTTP {api_result["status"]} · {api_result["latencyMs"]} ms</span>'
        if api_result
        else ""
    )

    active_file = next(
        (f for f in source_files if f["filename"] == active_source_file),
        source_files[0] if source_files else None,
    )
    file_tabs = "".join(
        f'<a href="/?tab=flask&preset={esc(api_preset)}&file={esc(f["filename"])}#source-viewer" '
        f'class="seg-tab mono {"is-active" if active_file and active_file["filename"] == f["filename"] else ""}">'
        f'{esc(f["filename"])}</a>'
        for f in source_files
    )

    file_viewer = ""
    if active_file:
        file_viewer = (
            '<div class="card-pad">'
            f'<p class="panel-subtitle mb-3">{esc(active_file["description"])}</p>'
            f'<pre class="code-block code-tall">{esc(active_file["content"])}</pre>'
            "</div>"
        )

    download_link = (
        f'<a href="/download-file?name={esc(active_file["filename"])}" class="btn btn-secondary btn-xs">'
        f"{ICON_DOWNLOAD}<span>Download</span></a>"
        if active_file
        else ""
    )

    return f"""
    <main class="page-scroll">
      <div class="page-container">
        <div class="page-header-row">
          <div>
            <h1 class="page-title">Python &amp; Flask RAG API Studio</h1>
            <p class="page-subtitle">
              Pure Python backend serving HTML/CSS UI alongside REST endpoints (<code class="inline-code">/api/documents</code>,
              <code class="inline-code">/api/upload</code>, <code class="inline-code">/api/search</code>, <code class="inline-code">/api/chat</code>).
              Run live test requests below or download the complete GitHub-ready project archive.
            </p>
          </div>
          <a href="/download-project.zip" download="pdf-rag-python.zip" class="btn btn-primary">{ICON_DOWNLOAD}<span>Download Project (.zip)</span></a>
        </div>

        <section aria-label="Interactive API tester" class="card overflow-hidden">
          <form method="POST" action="/api-test">
            <input type="hidden" name="preset" value="{esc(api_preset)}" />
            <div class="card-header wrap-gap">
              <div class="seg-bar">{preset_tabs}</div>
              <button type="submit" class="btn btn-primary">{ICON_PLAY}<span>Run Test Request</span></button>
            </div>
            <div class="api-grid">
              <div class="api-col">
                <p class="field-desc">{esc(spec["description"])}</p>
                {body_editor}
                <div>
                  <span class="field-label">Python Client Example</span>
                  <pre class="code-block">{esc(py_snippet)}</pre>
                </div>
              </div>
              <div id="api-response" class="api-col api-col-muted">
                <div class="api-resp-header">
                  <span class="field-label">Live JSON Response</span>
                  {status_meta}
                </div>
                {response_box}
              </div>
            </div>
          </form>
        </section>

        <section id="source-viewer" aria-label="Python backend source files" class="card overflow-hidden">
          <div class="card-header wrap-gap">
            <div class="seg-bar wrap-seg">{file_tabs}</div>
            {download_link}
          </div>
          {file_viewer}
        </section>
      </div>
    </main>
    """


def _render_upload_modal(tab: str, error_banner: Optional[str]) -> str:
    err_html = (
        f'<div role="alert" class="alert-error"><div class="alert-body">{esc(error_banner)}</div></div>'
        if error_banner
        else ""
    )
    return f"""
    <div role="dialog" aria-modal="true" aria-labelledby="upload-modal-title" class="modal-backdrop">
      <div class="modal-card">
        <div class="modal-header">
          <h2 id="upload-modal-title" class="panel-title">Index PDF into Knowledge Base</h2>
          <a href="/?tab={esc(tab)}" aria-label="Close upload dialog" class="modal-close">✕</a>
        </div>
        <form method="POST" action="/upload" enctype="multipart/form-data" class="modal-body">
          <div class="dropzone">
            <div class="dropzone-icon">{ICON_UPLOAD}</div>
            <label for="pdf-upload-input" class="dropzone-label">Choose a PDF, TXT, or Markdown file</label>
            <input id="pdf-upload-input" type="file" name="file" accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown" required class="file-input" />
            <p class="dropzone-hint">Supports .pdf, .txt, and .md up to 20 MB</p>
          </div>
          <div class="modal-fields-grid">
            <div>
              <label for="upload-doc-title" class="field-label">Document Title</label>
              <input id="upload-doc-title" type="text" name="title" placeholder="Optional custom title" class="input" />
            </div>
            <div>
              <label for="upload-doc-category" class="field-label">Category</label>
              <input id="upload-doc-category" type="text" name="category" value="Uploaded PDF" class="input" />
            </div>
          </div>
          <div>
            <span class="field-label">Chunk Window Size</span>
            <div class="radio-seg">
              <label class="radio-pill"><input type="radio" name="chunkWords" value="120" /><span>120 words</span></label>
              <label class="radio-pill"><input type="radio" name="chunkWords" value="150" checked /><span>150 words</span></label>
              <label class="radio-pill"><input type="radio" name="chunkWords" value="220" /><span>220 words</span></label>
            </div>
          </div>
          {err_html}
          <div class="modal-footer">
            <a href="/?tab={esc(tab)}" class="btn btn-secondary">Cancel</a>
            <button type="submit" class="btn btn-primary">Extract &amp; Index PDF</button>
          </div>
        </form>
      </div>
    </div>
    """


def render_workspace_html(
    *,
    tab: str,
    panel: str,
    modal: str,
    documents: List[Dict[str, Any]],
    selected_doc_ids: List[str],
    top_k: int,
    messages: List[Dict[str, Any]],
    active_citation: Optional[int],
    error_banner: Optional[str],
    inspect_doc_id: str,
    inspect_chunks: List[Dict[str, Any]],
    corpus_query: str,
    corpus_search_res: Optional[Dict[str, Any]],
    api_preset: str,
    api_body: str,
    api_result: Optional[Dict[str, Any]],
    source_files: List[Dict[str, str]],
    active_source_file: str,
) -> str:
    if tab == "corpus":
        main_content = _render_corpus_view(
            documents=documents,
            inspect_doc_id=inspect_doc_id,
            inspect_chunks=inspect_chunks,
            corpus_query=corpus_query,
            corpus_search_res=corpus_search_res,
        )
    elif tab == "flask":
        main_content = _render_flask_view(
            api_preset=api_preset,
            api_body=api_body,
            api_result=api_result,
            source_files=source_files,
            active_source_file=active_source_file,
        )
    else:
        main_content = _render_chat_view(
            panel=panel,
            documents=documents,
            selected_doc_ids=selected_doc_ids,
            top_k=top_k,
            messages=messages,
            active_citation=active_citation,
        )

    modal_html = _render_upload_modal(tab, error_banner) if modal == "upload" else ""
    banner_html = (
        f'<div role="alert" class="top-error-banner">{esc(error_banner)}</div>'
        if (error_banner and modal != "upload")
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>PDF Chat &amp; Flask RAG Studio</title>
  <meta name="description" content="Pure Python, HTML, and CSS Retrieval-Augmented Generation PDF chat workspace." />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400..700;1,9..40,400..700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@500;600;700&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/static/style.css" />
</head>
<body>
  <div class="app-root">
    <header class="topbar">
      <nav aria-label="Workspace navigation" class="topnav">
        <a href="/?tab=chat" class="nav-link {"is-active" if tab == "chat" else ""}">
          <span class="label-short">Chat</span>
          <span class="label-long">PDF Chat</span>
        </a>
        <a href="/?tab=corpus" class="nav-link {"is-active" if tab == "corpus" else ""}">
          <span class="label-short">Docs</span>
          <span class="label-long">Documents</span>
        </a>
        <a href="/?tab=flask" class="nav-link {"is-active" if tab == "flask" else ""}">
          <span class="label-short">Flask</span>
          <span class="label-long">Flask API</span>
        </a>
      </nav>
      <div class="topbar-actions">
        <a href="/download-project.zip" download="pdf-rag-python.zip" class="btn btn-secondary btn-zip-top" title="Download complete Python + HTML/CSS project ZIP for local run & GitHub">
          {ICON_DOWNLOAD}
          <span class="label-short">ZIP</span>
          <span class="label-long">Download ZIP</span>
        </a>
        <a href="/?tab={esc(tab)}&modal=upload" class="btn btn-primary btn-upload-top">
          {ICON_UPLOAD}
          <span class="label-short">Upload</span>
          <span class="label-long">Upload PDF</span>
        </a>
      </div>
    </header>
    {banner_html}
    {main_content}
    {modal_html}
  </div>
</body>
</html>
"""
