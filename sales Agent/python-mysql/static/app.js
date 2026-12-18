(() => {
  const QUICK_PROMPTS = [
    "Which open deals in Mumbai and Bengaluru are closing soon?",
    "Create a ₹3,20,000 Proposal deal for Kaveri Textiles closing 2027-01-20.",
    "Move Sahyadri Retail to Negotiation and log a WhatsApp follow-up for 2026-12-22.",
    "Draft a short WhatsApp quote message for Narmada MedTech with 18% GST.",
  ];

  let state = null;
  let activeTab = "deals";
  let sending = false;
  let prevDealIds = new Set();
  let prevDealStages = new Map();
  let highlightedDealIds = new Set();

  const messagesEl = document.getElementById("messages");
  const errorEl = document.getElementById("error-banner");
  const promptGridEl = document.getElementById("prompt-grid");
  const formEl = document.getElementById("chat-form");
  const inputEl = document.getElementById("prompt-input");
  const sendBtn = document.getElementById("send-btn");
  const resetBtn = document.getElementById("reset-btn");
  const recordsListEl = document.getElementById("records-list");
  const tabsEl = document.getElementById("tabs");

  function formatInr(amount) {
    const val = Math.round(Number(amount || 0));
    const neg = val < 0;
    const digits = String(Math.abs(val));
    if (digits.length <= 3) return `${neg ? "-" : ""}₹${digits}`;
    const lastThree = digits.slice(-3);
    let rest = digits.slice(0, -3);
    const parts = [];
    while (rest.length > 2) {
      parts.unshift(rest.slice(-2));
      rest = rest.slice(0, -2);
    }
    if (rest) parts.unshift(rest);
    return `${neg ? "-" : ""}₹${parts.join(",")},${lastThree}`;
  }

  function appendInlineMarkdown(parent, text) {
    const tokens = String(text || "").split(/(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)/g);
    for (const token of tokens) {
      if (token.startsWith("**") && token.endsWith("**") && token.length > 4) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        parent.appendChild(strong);
      } else if (token.startsWith("*") && token.endsWith("*") && token.length > 2) {
        const em = document.createElement("em");
        em.textContent = token.slice(1, -1);
        parent.appendChild(em);
      } else if (token.startsWith("`") && token.endsWith("`") && token.length > 2) {
        const code = document.createElement("code");
        code.className = "md-code";
        code.textContent = token.slice(1, -1);
        parent.appendChild(code);
      } else if (token) {
        parent.appendChild(document.createTextNode(token));
      }
    }
  }

  function renderMarkdown(container, markdown) {
    const lines = String(markdown || "").split("\n");
    let i = 0;

    while (i < lines.length) {
      const trimmed = lines[i].trim();
      if (!trimmed) {
        i += 1;
        continue;
      }

      if (
        trimmed.includes("|") &&
        i + 1 < lines.length &&
        /^\|?[\s:|-]+\|[\s:|-]+\|?$/.test(lines[i + 1].trim())
      ) {
        const rows = [trimmed];
        i += 2;
        while (i < lines.length && lines[i].trim().includes("|")) {
          rows.push(lines[i].trim());
          i += 1;
        }
        const parsed = rows.map((row) =>
          row.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim())
        );
        const wrap = document.createElement("div");
        wrap.className = "table-wrap";
        const table = document.createElement("table");
        const thead = document.createElement("thead");
        const headRow = document.createElement("tr");
        for (const h of parsed[0] || []) {
          const th = document.createElement("th");
          appendInlineMarkdown(th, h);
          headRow.appendChild(th);
        }
        thead.appendChild(headRow);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");
        for (const row of parsed.slice(1)) {
          const tr = document.createElement("tr");
          for (const cell of row) {
            const td = document.createElement("td");
            if (/^₹?[\d,]+(\.\d+)?%?$/.test(cell.replace(/\*\*/g, "").trim())) {
              td.className = "num";
            }
            appendInlineMarkdown(td, cell);
            tr.appendChild(td);
          }
          tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        wrap.appendChild(table);
        container.appendChild(wrap);
        continue;
      }

      if (/^[-*]\s+/.test(trimmed)) {
        const ul = document.createElement("ul");
        ul.className = "md-list";
        while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
          const li = document.createElement("li");
          appendInlineMarkdown(li, lines[i].trim().replace(/^[-*]\s+/, ""));
          ul.appendChild(li);
          i += 1;
        }
        container.appendChild(ul);
        continue;
      }

      const p = document.createElement("p");
      p.className = "md-p";
      appendInlineMarkdown(p, trimmed);
      container.appendChild(p);
      i += 1;
    }
  }

  function showError(message) {
    if (!message) {
      errorEl.hidden = true;
      errorEl.textContent = "";
      return;
    }
    errorEl.textContent = `Error: ${message}`;
    errorEl.hidden = false;
  }

  function renderMessages() {
    messagesEl.replaceChildren();
    for (const msg of state.messages || []) {
      const article = document.createElement("article");
      if (msg.role === "user") {
        article.className = "msg-user-wrap";
        const bubble = document.createElement("div");
        bubble.className = "msg-user";
        bubble.textContent = msg.content;
        article.appendChild(bubble);
      } else {
        article.className = "msg-assistant";
        const author = document.createElement("p");
        author.className = "msg-author";
        author.textContent = "Sales Agent";
        article.appendChild(author);

        if (Array.isArray(msg.steps) && msg.steps.length > 0) {
          const box = document.createElement("div");
          box.className = "steps-box";
          const title = document.createElement("p");
          title.className = "steps-title";
          title.textContent = "Steps executed";
          box.appendChild(title);

          const ol = document.createElement("ol");
          ol.className = "steps-list";
          for (const step of msg.steps) {
            const li = document.createElement("li");
            const left = document.createElement("span");
            left.appendChild(document.createTextNode(`${step.step}. ${step.action} `));
            const inp = document.createElement("span");
            inp.className = "step-input";
            inp.textContent = `(${step.input_summary || ""})`;
            left.appendChild(inp);

            const right = document.createElement("span");
            right.className = "step-result";
            right.textContent = step.result_summary || "";

            li.appendChild(left);
            li.appendChild(right);
            ol.appendChild(li);
          }
          box.appendChild(ol);
          article.appendChild(box);
        }

        const body = document.createElement("div");
        renderMarkdown(body, msg.content);
        article.appendChild(body);
      }
      messagesEl.appendChild(article);
    }

    if (sending) {
      const pending = document.createElement("div");
      pending.className = "msg-assistant";
      const author = document.createElement("p");
      author.className = "msg-author";
      author.textContent = "Sales Agent";
      const note = document.createElement("p");
      note.className = "md-p";
      note.textContent = "Running MySQL lookups and preparing your response...";
      pending.appendChild(author);
      pending.appendChild(note);
      messagesEl.appendChild(pending);
    }

    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function renderRecords() {
    const summary = state.summary || {};
    document.getElementById("kpi-open").textContent = summary.open_formatted || "₹0";
    document.getElementById("kpi-forecast").textContent = summary.forecast_formatted || "₹0";
    document.getElementById("kpi-won").textContent = summary.won_formatted || "₹0";

    document.getElementById("count-deals").textContent = String((state.deals || []).length);
    document.getElementById("count-accounts").textContent = String((state.accounts || []).length);
    document.getElementById("count-products").textContent = String((state.products || []).length);
    document.getElementById("count-activities").textContent = String((state.activities || []).length);

    recordsListEl.replaceChildren();
    const items = state[activeTab] || [];
    for (const row of items) {
      const li = document.createElement("li");
      li.className = "record-item";

      if (activeTab === "deals") {
        if (highlightedDealIds.has(row.id)) li.classList.add("highlight");
        const top = document.createElement("div");
        top.className = "record-top";
        const title = document.createElement("p");
        title.className = "record-title";
        title.textContent = row.title;
        if (highlightedDealIds.has(row.id)) {
          const tag = document.createElement("span");
          tag.className = "record-tag";
          tag.textContent = "Updated";
          title.appendChild(tag);
        }
        const amount = document.createElement("span");
        amount.className = "record-amount";
        amount.textContent = formatInr(row.amount);
        top.appendChild(title);
        top.appendChild(amount);

        const meta = document.createElement("p");
        meta.className = "record-meta";
        meta.textContent = `${row.account_name} · ${row.stage}${row.expected_close_date ? ` · ${row.expected_close_date}` : ""}`;

        const note = document.createElement("p");
        note.className = "record-note";
        note.textContent = row.next_step || "";

        li.appendChild(top);
        li.appendChild(meta);
        if (row.next_step) li.appendChild(note);
      } else if (activeTab === "accounts") {
        const title = document.createElement("p");
        title.className = "record-title";
        title.textContent = row.name;
        const meta = document.createElement("p");
        meta.className = "record-meta";
        meta.textContent = `${row.segment} · ${row.industry} · ${row.city}`;
        const note = document.createElement("p");
        note.className = "record-note";
        note.textContent = `${row.contact_name}${row.contact_email ? ` (${row.contact_email})` : ""}`;
        li.appendChild(title);
        li.appendChild(meta);
        li.appendChild(note);
      } else if (activeTab === "products") {
        const top = document.createElement("div");
        top.className = "record-top";
        const title = document.createElement("p");
        title.className = "record-title";
        title.textContent = row.name;
        const price = document.createElement("span");
        price.className = "record-amount";
        price.textContent = formatInr(row.unit_price);
        top.appendChild(title);
        top.appendChild(price);

        const meta = document.createElement("p");
        meta.className = "record-meta";
        meta.textContent = `${row.sku} · ${row.category} · ${row.billing_unit}`;
        const note = document.createElement("p");
        note.className = "record-note";
        note.textContent = row.description || "";
        li.appendChild(top);
        li.appendChild(meta);
        li.appendChild(note);
      } else if (activeTab === "activities") {
        const top = document.createElement("div");
        top.className = "record-top";
        const title = document.createElement("p");
        title.className = "record-title";
        title.textContent = row.subject;
        const status = document.createElement("span");
        status.className = "record-meta";
        status.textContent = row.status;
        top.appendChild(title);
        top.appendChild(status);

        const meta = document.createElement("p");
        meta.className = "record-meta";
        meta.textContent = `${row.activity_type}${row.account_name ? ` · ${row.account_name}` : ""}${row.due_date ? ` · Due ${row.due_date}` : ""}`;
        li.appendChild(top);
        li.appendChild(meta);
      }

      recordsListEl.appendChild(li);
    }
  }

  function applySnapshot(data, trackDiff) {
    const nextIds = new Set();
    const nextStages = new Map();
    const changed = new Set();

    for (const deal of data.deals || []) {
      nextIds.add(deal.id);
      nextStages.set(deal.id, deal.stage);
      if (trackDiff && (!prevDealIds.has(deal.id) || prevDealStages.get(deal.id) !== deal.stage)) {
        changed.add(deal.id);
      }
    }

    prevDealIds = nextIds;
    prevDealStages = nextStages;
    if (trackDiff) highlightedDealIds = changed;
    else highlightedDealIds = new Set();

    state = data;
    renderMessages();
    renderRecords();
  }

  async function loadData() {
    showError("");
    const res = await fetch("/api/data");
    const data = await res.json();
    if (!res.ok) {
      showError(data.error || "Could not load records from MySQL.");
      return;
    }
    applySnapshot(data, false);
  }

  async function sendMessage(text) {
    const trimmed = String(text || "").trim();
    if (!trimmed || sending) return;
    sending = true;
    showError("");
    sendBtn.disabled = true;
    resetBtn.disabled = true;
    renderMessages();

    try {
      const res = await fetch("/api/agent", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: trimmed }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || "Agent request failed.");
      } else {
        applySnapshot(data, true);
      }
    } catch {
      showError("Network error while contacting the Flask backend.");
    } finally {
      sending = false;
      resetBtn.disabled = false;
      sendBtn.disabled = !inputEl.value.trim();
      renderMessages();
    }
  }

  function initPrompts() {
    for (const prompt of QUICK_PROMPTS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "prompt-btn";
      btn.textContent = prompt;
      btn.title = prompt;
      btn.addEventListener("click", () => sendMessage(prompt));
      promptGridEl.appendChild(btn);
    }
  }

  inputEl.addEventListener("input", () => {
    sendBtn.disabled = sending || !inputEl.value.trim();
  });

  formEl.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = inputEl.value.trim();
    if (!text) return;
    inputEl.value = "";
    sendBtn.disabled = true;
    sendMessage(text);
  });

  resetBtn.addEventListener("click", async () => {
    showError("");
    resetBtn.disabled = true;
    try {
      const res = await fetch("/api/reset", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || "Reset failed.");
      } else {
        applySnapshot(data, false);
      }
    } finally {
      resetBtn.disabled = false;
    }
  });

  tabsEl.addEventListener("click", (event) => {
    const btn = event.target.closest(".tab");
    if (!btn) return;
    activeTab = btn.dataset.tab;
    for (const tab of tabsEl.querySelectorAll(".tab")) {
      const isActive = tab.dataset.tab === activeTab;
      tab.classList.toggle("active", isActive);
      tab.setAttribute("aria-selected", String(isActive));
    }
    if (state) renderRecords();
  });

  initPrompts();
  loadData();
})();
