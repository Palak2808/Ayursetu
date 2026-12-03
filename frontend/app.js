/* AyurSetu frontend: dependency-free single-page app. */
(() => {
  "use strict";

  const $ = (sel, el = document) => el.querySelector(sel);
  const view = $("#view");
  const state = { diseases: [], yogas: [], health: null };

  // ---------------------------------------------------------------- utils
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(path, opts = {}) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json", ...(opts.headers || {}) }, ...opts });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `${res.status} ${res.statusText}`);
    return body;
  }

  const store = {
    get(k) { try { return window.sessionStorage.getItem(k) || ""; } catch { return ""; } },
    set(k, v) { try { window.sessionStorage.setItem(k, v); } catch { /* storage unavailable */ } },
  };

  function toast(msg) {
    const t = document.createElement("div");
    t.className = "toast";
    t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 2200);
  }

  const STATUS_TEXT = { verified: "Expert verified", unverified: "Unverified", demo_unverified: "Demo · unverified", rejected: "Rejected" };
  const badge = (s) => `<span class="badge ${esc(s)}" title="${s === "verified" ? "Checked by an expert reviewer" : "Not yet checked against the printed edition by an expert"}">${esc(STATUS_TEXT[s] || s)}</span>`;
  const pending = (what) => `<span class="pending">${esc(what)} not given in the book for this verse</span>`;
  const clip = (t, n = 360) => { t = String(t || "").replace(/\s+/g, " ").trim(); return t.length > n ? t.slice(0, n).replace(/\s\S*$/, "") + " …" : t; };
  const trOf = (p) => p.english ? { label: "English translation (from the book)", text: p.english, cls: "" }
    : p.hindi ? { label: "Hindi translation (from the book)", text: p.hindi, cls: "hindi" }
    : p.interpretation ? { label: "Interpretation", text: p.interpretation, cls: "" } : null;
  const notDoc = `<span class="pending">Not documented in the indexed sources</span>`;
  const shortText = (name) => (name || "").replace(" Samhita", "");

  // Minimal, safe markdown: bold, italic, "- " lists, "> " quotes and [S#] citation buttons.
  function md(text) {
    const inline = (s) => esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*(?!\s)(.+?)\*(?=[\s).,:;]|$)/g, "$1<em>$2</em>")
      .replace(/(^|[\s(])_(?!\s)(.+?)_(?=[\s).,:;]|$)/g, "$1<em>$2</em>")
      .replace(/\[(S\d+)\]/g, '<button class="cite" data-cite="$1">$1</button>');
    const out = [];
    let list = false;
    for (const raw of String(text || "").split("\n")) {
      const line = raw.trimEnd();
      if (/^\s*-\s+/.test(line)) {
        if (!list) { out.push("<ul>"); list = true; }
        out.push(`<li>${inline(line.replace(/^\s*-\s+/, ""))}</li>`);
        continue;
      }
      if (list) { out.push("</ul>"); list = false; }
      if (!line.trim()) continue;
      if (line.startsWith(">")) out.push(`<blockquote>${inline(line.replace(/^>\s?/, ""))}</blockquote>`);
      else out.push(`<p>${inline(line)}</p>`);
    }
    if (list) out.push("</ul>");
    return out.join("");
  }

  // ---------------------------------------------------------------- sidebar
  async function loadSidebar() {
    try {
      [state.diseases, state.yogas] = await Promise.all([api("/api/diseases"), api("/api/yogas")]);
    } catch (e) {
      $("#disease-list").innerHTML = `<span class="dim">Could not load: ${esc(e.message)}</span>`;
      return;
    }
    const renderDiseases = (q = "") => {
      q = q.trim().toLowerCase();
      $("#disease-list").innerHTML = state.diseases
        .filter((d) => !q || [d.name, d.name_sa, ...(d.aliases || [])].join(" ").toLowerCase().includes(q))
        .map((d) => `<a href="#/disease/${esc(d.id)}" data-id="${esc(d.id)}" title="${esc(d.name_sa || "")}">${esc(d.name)} <span class="count">${d.n_refs}</span></a>`).join("")
        || '<span class="dim" style="font-size:12px">No match</span>';
    };
    renderDiseases();
    $("#disease-filter").addEventListener("input", (e) => renderDiseases(e.target.value));
    $("#disease-count").textContent = `${state.diseases.length} diseases`;
    $("#yoga-list").innerHTML = `<a href="#/yogas">Browse ${state.yogas.length} formulations <span class="count">→</span></a>`;
    api("/api/health").then((h) => {
      state.health = h;
      const model = h.backend === "extractive" ? "database answers" : h.backend.replace(/^.*?:/, "");
      $("#status-pill").textContent = `${h.stats.passages} passages · ${model}`;
      $("#status-pill").title = `Lexical: ${h.retrieval.lexical}\nVector: ${h.retrieval.vector}`;
    }).catch(() => { $("#status-pill").textContent = "server offline"; });
  }

  function markActive(viewName, id) {
    document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === viewName));
    document.querySelectorAll("#disease-list a").forEach((a) => a.classList.toggle("active", viewName === "disease" && a.dataset.id === id));
    document.querySelectorAll("#yoga-list a").forEach((a) => a.classList.toggle("active", viewName === "yogas" && a.dataset.id === id));
    $("#sidebar").classList.remove("open");
  }

  // ---------------------------------------------------------------- shloka modal
  async function openPassage(id) {
    const modal = $("#modal");
    $("#modal-body").innerHTML = `<div class="loading"><span class="spinner"></span>Loading shloka…</div>`;
    modal.hidden = false;
    try {
      const p = await api(`/api/passages/${encodeURIComponent(id)}`);
      $("#modal-body").innerHTML = passageDetail(p);
    } catch (e) {
      $("#modal-body").innerHTML = `<p class="muted">${esc(e.message)}</p>`;
    }
  }

  function passageDetail(p) {
    const links = [...(p.diseases || []).map((d) => `<a class="chip" href="#/disease/${esc(d.id)}">${esc(d.name)}</a>`),
      ...(p.yogas || []).map((y) => `<a class="chip" href="#/yoga/${esc(y.id)}">${esc(y.name)}</a>`)].join(" ");
    return `
      <div class="head-center">
        <h2 class="kicker" id="modal-title" style="font-size:22px">${esc(p.text_name)}</h2>
        <div class="title" style="font-size:15px">${esc(p.citation.replace(p.text_name + ", ", ""))}</div>
        <div class="muted">${esc(p.adhyaya_title || "")}</div>
        <div class="badge-row" style="margin-top:8px">${badge(p.verification_status)}</div>
      </div>
      <div class="shloka big">${esc(p.sanskrit)}</div>
      <div class="iast">${esc(p.translit || "")}</div>
      ${p.hindi ? `<div class="interp-label">Hindi translation (from the book)</div><div class="interp hindi">${esc(p.hindi)}</div>` : ""}
      ${p.english ? `<div class="interp-label">English translation (from the book)</div><div class="interp">${esc(p.english)}</div>` : ""}
      ${!p.hindi && !p.english ? `<div class="interp-label">Translation</div><div class="interp">${pending("A translation is")}</div>` : ""}
      ${p.interpretation ? `<div class="interp-label">Interpretation</div><div class="interp">${esc(p.interpretation)}</div>` : ""}
      ${links ? `<div class="interp-label">Linked to</div><div class="row">${links}</div>` : ""}
      <div class="interp-label">Source lineage</div>
      <table class="table kv lineage">
        <tr><td>Exact citation</td><td>${esc(p.citation)}</td></tr>
        <tr><td>Edition</td><td>${esc(p.edition || "not recorded")}</td></tr>
        <tr><td>Book page</td><td>${esc(p.book_page ?? "n/a")}${p.page ? ` <span class="dim">(PDF page ${esc(p.page)})</span>` : ""}</td></tr>
        <tr><td>How it was digitised</td><td>${esc(p.extraction_method || "")}${p.ocr_confidence ? ` · OCR confidence ${(p.ocr_confidence * 100).toFixed(0)}%` : ""}</td></tr>
        <tr><td>Review</td><td>${esc(STATUS_TEXT[p.verification_status] || p.verification_status)}${p.reviewer ? ` by ${esc(p.reviewer)} (${esc(p.reviewed_at)})` : ""}</td></tr>
        ${p.notes ? `<tr><td>Notes</td><td>${esc(p.notes)}</td></tr>` : ""}
      </table>
      <div class="row" style="margin-top:16px">
        <button class="btn secondary" data-copy="${esc(p.citation)}">Copy citation</button>
        <a class="btn secondary" href="#/ask?q=${encodeURIComponent("Explain " + p.citation)}">Ask about this verse</a>
      </div>`;
  }

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-passage],[data-close],[data-copy],[data-cite],[data-ask]");
    if (!t) return;
    if (t.dataset.passage) { e.preventDefault(); openPassage(t.dataset.passage); }
    else if ("close" in t.dataset) { $("#modal").hidden = true; }
    else if (t.dataset.copy) { navigator.clipboard?.writeText(t.dataset.copy).then(() => toast("Citation copied")); }
    else if (t.dataset.cite) {
      const card = document.getElementById("src-" + t.dataset.cite);
      if (card) { card.scrollIntoView({ behavior: "smooth", block: "center" }); card.classList.add("flash"); setTimeout(() => card.classList.remove("flash"), 1400); }
    } else if (t.dataset.ask) { location.hash = `#/ask?q=${encodeURIComponent(t.dataset.ask)}`; }
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#modal").hidden = true; });
  $("#menu-btn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  $("#new-chat").addEventListener("click", (e) => {
    e.preventDefault();
    history.replaceState(null, "", "#/ask");
    $("#modal").hidden = true;
    viewAsk();
    window.scrollTo(0, 0);
  });

  // ---------------------------------------------------------------- reference cards
  function refCard(p) {
    const t = trOf(p);
    return `
      <article class="card round">
        <h3>${esc(p.text_name)}</h3>
        <div class="ref">${esc(p.citation.replace(p.text_name + ", ", ""))}</div>
        <div class="shloka">${esc(p.sanskrit)}</div>
        <div class="interp-label">${t ? t.label : "Translation"}</div>
        <div class="interp ${t ? t.cls : ""}">${t ? esc(clip(t.text)) : pending("A translation is")}</div>
        <div class="row" style="justify-content:space-between;margin-top:14px">
          ${badge(p.verification_status)}
          <button class="link-btn" data-passage="${esc(p.id)}">View full record →</button>
        </div>
      </article>`;
  }

  function yogaMini(y) {
    const p = y.primary_passage;
    return `
      <article class="card">
        <h3 style="text-align:left">${esc(y.name)}</h3>
        <div class="muted" style="font-weight:700">${p ? esc(p.short_citation) : "No source linked"}</div>
        <div class="row" style="justify-content:space-between;margin-top:10px">
          ${p ? `<button class="link-btn" data-passage="${esc(p.id)}">View original shloka →</button>` : ""}
          <a class="link-btn" href="#/yoga/${esc(y.id)}">Formulation details</a>
        </div>
      </article>`;
  }

  // ---------------------------------------------------------------- formulations, Acharya-wise
  const shortAcharya = (g) => g.acharya.replace(/\s*\(.*\)$/, "");
  let fbaSeq = 0;

  function refChips(refs, max = 4) {
    return refs.slice(0, max).map((r) => `<button class="chip ref-chip" data-passage="${esc(r.passage_id)}" title="${esc((r.chapter || "") + " · " + r.role)}">${esc(r.citation)}</button>`).join("") +
      (refs.length > max ? `<span class="dim" style="font-size:12px">+${refs.length - max} more</span>` : "");
  }

  function formulationRow(f) {
    return `<tr>
      <td><a href="#/yoga/${esc(f.id)}" class="f-name">${esc(f.name_sa || f.name)}</a>
        ${f.name_sa && f.name_sa !== f.name ? `<div class="dim" style="font-size:12.5px">${esc(f.name)}</div>` : ""}</td>
      <td class="muted" style="font-size:13px">${esc((f.kalpana || "").replace(/\s*\(.*\)$/, ""))}</td>
      <td><span class="tag ${f.labelled ? "tag-l" : "tag-n"}">${f.labelled ? "labelled section" : "named in text"}</span></td>
      <td><div class="row" style="gap:6px">${refChips(f.refs)}</div></td></tr>`;
  }

  // groups = [{acharya, text_name, count, formulations:[…]}]; tabs, one per Acharya, plus "All"
  function formulationsPanel(groups, title) {
    if (!groups || !groups.length) return "";
    const id = `fba${fbaSeq++}`;
    const total = groups.reduce((n, g) => n + g.count, 0);
    const table = (list) => `<table class="table ftable"><thead><tr><th>Formulation (as in the book)</th><th>Form</th><th>How the book gives it</th><th>References</th></tr></thead>
      <tbody>${list.map(formulationRow).join("")}</tbody></table>`;
    return `<section class="panel fba" id="${id}">
      <h4>${esc(title)} <span class="dim" style="font-weight:600;text-transform:none">· ${total} across ${groups.length} Acharya${groups.length === 1 ? "" : "s"}</span></h4>
      <div class="tabs" role="tablist">
        <button class="tab active" data-fba="${id}" data-k="all" role="tab">All</button>
        ${groups.map((g, i) => `<button class="tab" data-fba="${id}" data-k="${i}" role="tab">${esc(shortAcharya(g))} <span class="count">${g.count}</span></button>`).join("")}
      </div>
      <div class="fba-body" data-k="all">${groups.map((g) => `<div class="fba-book">${esc(g.text_name)} <span class="dim">· ${esc(g.acharya)}</span></div>${table(g.formulations)}`).join("")}</div>
      ${groups.map((g, i) => `<div class="fba-body" data-k="${i}" hidden><div class="fba-book">${esc(g.text_name)} <span class="dim">· ${esc(g.acharya)}</span></div>${table(g.formulations)}</div>`).join("")}
    </section>`;
  }

  // one formulation: per Acharya, the diseases it is given for and the verses
  function formulationWhere(m) {
    return `<article class="card fwhere">
      <div class="row" style="justify-content:space-between;align-items:baseline">
        <div><a href="#/yoga/${esc(m.id)}" class="f-name" style="font-size:20px">${esc(m.name_sa || m.name)}</a>
          <span class="dim" style="margin-left:8px">${esc(m.name)}${m.kalpana ? " · " + esc(m.kalpana) : ""}</span></div>
        <span class="tag ${m.labelled ? "tag-l" : "tag-n"}">${m.labelled ? "labelled section" : "named in text"}</span>
      </div>
      <table class="table ftable" style="margin-top:10px"><thead><tr><th>Acharya / book</th><th>Given for (disease of the chapter)</th><th>References</th></tr></thead><tbody>
      ${m.by_acharya.map((g) => `<tr><td><b>${esc(shortAcharya(g))}</b><div class="dim" style="font-size:12.5px">${esc(g.text_name)}</div></td>
        <td>${g.diseases.length ? g.diseases.map((d) => `<a class="chip" href="#/disease/${esc(d.id)}">${esc(d.name)}</a>`).join(" ") : `<span class="dim">chapter not on a single disease</span>`}</td>
        <td><div class="row" style="gap:6px">${refChips(g.refs)}</div></td></tr>`).join("")}
      </tbody></table></article>`;
  }

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-fba]");
    if (!t) return;
    const box = document.getElementById(t.dataset.fba);
    box.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === t));
    box.querySelectorAll(".fba-body").forEach((b) => { b.hidden = b.dataset.k !== t.dataset.k; });
  });

  // ---------------------------------------------------------------- Chikitsa report, Acharya-wise
  let ckSeq = 0;
  function chapterLabel(c) {
    return `${c.sthana === c.title ? "" : esc(c.sthana) + " "}${c.adhyaya}${c.pada ? "." + c.pada : ""}${c.title ? " · " + esc(c.title) : ""}`;
  }

  function chikitsaAcharya(g) {
    const chapters = g.chapters.slice(0, 4).map((c) => `<button class="chip" data-passage="${esc(c.first_passage)}"
        title="${esc(c.section)} · ${c.verses} verses">${chapterLabel(c)} <span class="dim">· ${c.verses}</span></button>`).join("") +
      (g.chapters.length > 4 ? `<span class="dim" style="font-size:12.5px">+${g.chapters.length - 4} more sections</span>` : "");
    const parts = g.parts.map((pt) => `
      <div class="ck-part">
        <div class="ck-part-title">${esc(pt.title)} ${pt.total > pt.items.length ? `<span class="dim">· ${pt.items.length} of ${pt.total} verses shown</span>` : ""}</div>
        ${pt.items.map((it) => `
          <div class="ck-item">
            <div class="ck-meta"><button class="chip ref-chip" data-passage="${esc(it.passage_id)}">${esc(it.citation)}</button>
              ${it.heading ? `<span class="ck-head">${esc(it.heading)}</span>` : ""}</div>
            <div class="ck-text ${it.translation_lang === "Hindi" ? "hindi" : ""}">${esc(it.translation)}</div>
          </div>`).join("")}
      </div>`).join("");
    const fl = g.formulations.length ? `
      <div class="ck-part">
        <div class="ck-part-title">Formulations (Yoga) given by ${esc(g.acharya.replace(/\s*\(.*\)$/, ""))} <span class="dim">· ${g.formulations.length}</span></div>
        <table class="table ftable"><thead><tr><th>Formulation (as in the book)</th><th>Form</th><th>How the book gives it</th><th>References</th></tr></thead>
        <tbody>${g.formulations.map(formulationRow).join("")}</tbody></table>
      </div>` : "";
    return `
      <div class="ck-book">
        <div class="ck-acharya">Acharya ${esc(g.acharya.replace(/\s*\(.*\)$/, ""))} <span class="dim">· ${esc(g.text_name)}</span></div>
        ${g.has_own_chapter ? `<div class="row" style="gap:6px;margin:6px 0 4px">${chapters}</div>` :
          `<div class="dim" style="margin:6px 0">No chapter of its own on this disease; verses headed with its treatment in other chapters are shown.</div>`}
        ${parts || `<div class="dim" style="margin:10px 0">No verse in these chapters is headed or worded as one of the parts of Chikitsa; see the formulations and the full chapter.</div>`}
        ${fl}
      </div>`;
  }

  function chikitsaReport(r, opts = {}) {
    if (!r || !r.by_acharya.length) return "";
    const id = `ck${ckSeq++}`;
    return `<section class="panel ck" id="${id}">
      <h4>Chikitsa of ${esc(r.name)} ${r.name_sa ? `<span style="font-family:var(--deva);text-transform:none">(${esc(r.name_sa)})</span>` : ""}, Acharya-wise
        <span class="dim" style="font-weight:600;text-transform:none">· ${r.by_acharya.length} Acharya${r.by_acharya.length === 1 ? "" : "s"}</span></h4>
      <div class="tabs" role="tablist">
        ${r.by_acharya.map((g, i) => `<button class="tab ${i === 0 ? "active" : ""}" data-fba="${id}" data-k="${i}" role="tab">${esc(g.acharya.replace(/\s*\(.*\)$/, ""))}
          <span class="count">${g.parts.reduce((n, p) => n + p.total, 0)} · ${g.formulations.length} yoga</span></button>`).join("")}
        <button class="tab" data-fba="${id}" data-k="all" role="tab">All Acharyas</button>
      </div>
      ${r.by_acharya.map((g, i) => `<div class="fba-body" data-k="${i}" ${i === 0 ? "" : "hidden"}>${chikitsaAcharya(g)}</div>`).join("")}
      <div class="fba-body" data-k="all" hidden>${r.by_acharya.map(chikitsaAcharya).join("")}</div>
      <p class="dim" style="font-size:12.5px;margin:14px 0 0">${esc(r.note)}</p>
      ${opts.link ? `<div class="row" style="justify-content:center;margin-top:12px"><a class="btn secondary" href="#/chikitsa/${esc(r.id)}">Open the full Chikitsa page →</a></div>` : ""}
    </section>`;
  }

  async function viewChikitsa(id, q) {
    markActive("chikitsa");
    view.innerHTML = `
      <div class="head-center">
        <h1 class="kicker">Chikitsa by Acharya</h1>
        <p class="subtitle">Type a disease in any spelling. For each Acharya you get the chapter, the treatment quoted from the book and the formulations.</p>
      </div>
      <form class="ask-box" id="ck-form"><input id="ck-input" list="ck-diseases" placeholder="Disease, e.g. Pandu, Kushtha, Aamvata" aria-label="Disease" />
        <datalist id="ck-diseases">${state.diseases.map((d) => `<option value="${esc(d.name)}">${esc(d.name_sa || "")}</option>`).join("")}</datalist>
        <button class="btn" type="submit">Show Chikitsa</button></form>
      <div id="ck-area" style="margin-top:22px"></div>`;
    const show = async (url) => {
      $("#ck-area").innerHTML = `<div class="loading"><span class="spinner"></span>Collecting the Chikitsa from the books…</div>`;
      try {
        const r = await api(url);
        $("#ck-input").value = r.name;
        $("#ck-area").innerHTML = chikitsaReport(r) || `<div class="empty">The books have no treatment chapter or formulation for ${esc(r.name)}.</div>`;
      } catch (e) {
        $("#ck-area").innerHTML = `<div class="empty">${esc(e.message)}. Pick a disease from the list.</div>`;
      }
    };
    $("#ck-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const q = $("#ck-input").value.trim();
      if (!q) return;
      const exact = state.diseases.find((d) => d.name.toLowerCase() === q.toLowerCase() || d.name_sa === q);
      if (exact) location.hash = `#/chikitsa/${exact.id}`;
      else show(`/api/chikitsa?q=${encodeURIComponent(q)}`);
    });
    if (id) await show(`/api/diseases/${encodeURIComponent(id)}/chikitsa`);
    else if (q) { $("#ck-input").value = q; await show(`/api/chikitsa?q=${encodeURIComponent(q)}`); }
  }

  // ---------------------------------------------------------------- views
  async function viewDisease(id) {
    if (!id) id = state.diseases.find((d) => d.id === "pandu")?.id || state.diseases[0]?.id;
    markActive("disease", id);
    if (!id) { view.innerHTML = `<div class="empty">No diseases in the database yet.</div>`; return; }
    view.innerHTML = `<div class="loading"><span class="spinner"></span>Loading…</div>`;
    const d = await api(`/api/diseases/${encodeURIComponent(id)}`);
    const everything = Object.entries(d.sections).flatMap(([sec, list]) => list.map((p) => ({ ...p, section: sec })));
    const all = everything.filter((p) => p.section !== "other");
    const mentions = everything.filter((p) => p.section === "other");
    // group: book → chapter
    const books = {};
    for (const p of all) {
      const chap = `${p.sthana} ${p.adhyaya}${p.pada ? "." + p.pada : ""} · ${p.adhyaya_title || ""}`;
      ((books[p.text_name] ||= {})[chap] ||= []).push(p);
    }
    const order = (a, b) => (a.adhyaya - b.adhyaya) || ((a.pada || 0) - (b.pada || 0)) || (a.shloka_start - b.shloka_start);
    let gid = 0;
    const groups = Object.entries(books).map(([book, chapters]) => `
      <div class="section-label" id="book-${esc(book.replace(/\W+/g, "-"))}">${esc(book)}</div>
      ${Object.entries(chapters).map(([chap, list]) => {
        list.sort(order);
        const g = `g${gid++}`;
        return `<div class="panel" style="margin-bottom:16px">
          <h4>${esc(chap)} <span class="dim" style="font-weight:600;text-transform:none">· ${list.length} passage${list.length === 1 ? "" : "s"} · ${esc(list[0].section.replace("_", " "))}</span></h4>
          <div class="grid grid-3" id="${g}">${list.slice(0, 6).map(refCard).join("")}</div>
          ${list.length > 6 ? `<div class="row" style="justify-content:center;margin-top:14px"><button class="btn secondary" data-more="${g}">Show all ${list.length}</button></div>` : ""}
        </div>`;
      }).join("")}`).join("");
    state.moreGroups = {};
    gid = 0;
    for (const chapters of Object.values(books)) for (const list of Object.values(chapters)) state.moreGroups[`g${gid++}`] = list;
    // passages elsewhere in the books that mention this disease, grouped by book
    const mBooks = {};
    for (const p of mentions) (mBooks[p.text_name] ||= []).push(p);
    const mentionHtml = Object.entries(mBooks).map(([book, list]) => {
      list.sort(order);
      const g = `m${gid}`; state.moreGroups[g] = list; gid++;
      return `<div class="panel" style="margin-bottom:16px">
        <h4>${esc(book)} <span class="dim" style="font-weight:600;text-transform:none">· ${list.length} passage${list.length === 1 ? "" : "s"} that mention ${esc(d.name)}</span></h4>
        <div class="grid grid-3" id="${g}">${list.slice(0, 6).map(refCard).join("")}</div>
        ${list.length > 6 ? `<div class="row" style="justify-content:center;margin-top:14px"><button class="btn secondary" data-more="${g}">Show all ${list.length}</button></div>` : ""}
      </div>`;
    }).join("");
    view.innerHTML = `
      <div class="head-center">
        <h1 class="kicker">${esc(d.name)}</h1>
        <div class="title">${esc(d.name_sa || "")}</div>
        <p class="subtitle">Every passage on ${esc(d.name)} in the books, with the books' own translations.</p>
      </div>
      <div class="band">
        <div class="band-books">
          <span class="band-title">In the books</span>
          ${Object.entries(books).sort((x, y) => bookRank(x[0]) - bookRank(y[0])).map(([b, ch]) => `<a class="chip" href="#/disease/${esc(d.id)}" data-jump="book-${esc(b.replace(/\W+/g, "-"))}">${esc(b)} <span class="dim">· ${Object.values(ch).flat().length}</span></a>`).join("")}
          ${mentions.length ? `<a class="chip ghost" href="#/disease/${esc(d.id)}" data-jump="mentions">Also mentioned <span class="dim">· ${mentions.length}</span></a>` : ""}
        </div>
        <div class="band-actions">
          <a class="btn" href="#/chikitsa/${esc(d.id)}">Chikitsa by Acharya →</a>
          <a class="btn secondary" href="#/compare/${esc(d.id)}">Compare Acharyas →</a>
        </div>
      </div>
      ${formulationsPanel(d.formulations_by_acharya, `Formulations for ${d.name}, Acharya-wise`)}
      ${all.length ? groups : `<div class="empty">The books have no chapter or section on ${esc(d.name)}; the passages below mention it.</div>`}
      ${mentions.length ? `<div class="section-label" id="mentions">Also mentioned in other chapters (${mentions.length})</div>${mentionHtml}` : ""}
      <div class="row" style="margin-top:22px;justify-content:center">
        <button class="btn" data-ask="What is the treatment of ${esc(d.name)}?">Ask the assistant about ${esc(d.name)}</button>
      </div>`;
    view.querySelectorAll("[data-more]").forEach((b) => b.addEventListener("click", () => {
      document.getElementById(b.dataset.more).innerHTML = state.moreGroups[b.dataset.more].map(refCard).join("");
      b.remove();
    }));
    view.querySelectorAll("[data-jump]").forEach((a) => a.addEventListener("click", (e) => {
      e.preventDefault(); document.getElementById(a.dataset.jump)?.scrollIntoView({ behavior: "smooth" });
    }));
  }

  async function viewYogas(id, params) {
    markActive("yogas", id);
    if (!id) {
      const dfilter = params?.get("d") || "";
      view.innerHTML = `
        <div class="head-center">
          <h1 class="kicker">Formulations</h1>
          <div class="title">${state.yogas.length} formulations, labelled or named in the books</div>
          <p class="subtitle">Filter by name, dosage form, disease or Acharya. Each one opens its source verses by Acharya.</p>
        </div>
        <div class="ask-box"><input id="yoga-filter" placeholder="${window.innerWidth < 560 ? "Filter formulations…" : "Filter by name (Devanagari or roman), form, disease or Acharya…"}" value="${esc(dfilter)}" aria-label="Filter formulations" /></div>
        <div id="yoga-grid" class="grid grid-3" style="margin-top:18px"></div>`;
      const render = () => {
        const q = $("#yoga-filter").value.trim().toLowerCase();
        const list = state.yogas.filter((y) => !q || [y.name, y.name_sa, ...(y.aliases || []), y.kalpana, ...(y.diseases || []).map((d) => d.name + " " + d.id),
          ...(y.texts || [])].join(" ").toLowerCase().includes(q));
        $("#yoga-grid").innerHTML = list.slice(0, 150).map(yogaTile).join("") +
          (list.length > 150 ? `<div class="empty">${list.length - 150} more; refine the filter.</div>` : "") +
          (!list.length ? `<div class="empty">No formulation matches.</div>` : "");
      };
      $("#yoga-filter").addEventListener("input", render);
      render();
      return;
    }
    view.innerHTML = `<div class="loading"><span class="spinner"></span>Loading…</div>`;
    const y = await api(`/api/yogas/${encodeURIComponent(id)}`);
    view.innerHTML = `
      <div class="head-center">
        <h1 class="kicker">${esc(y.name)}</h1>
        <div class="title" style="font-family:var(--deva);text-transform:none;font-size:26px">${esc(y.name_sa || "")}</div>
        <p class="subtitle">${esc(y.kalpana || "")}${y.diseases.length ? " · " + y.diseases.map((d) => esc(d.name)).join(", ") : ""}</p>
      </div>
      ${formulationWhere(y)}
      <div class="section-label">Source verses</div>
      ${y.passages.map((p) => { const t = trOf(p); return `
        <article class="card round" style="margin-bottom:18px">
          <h3>${esc(p.text_name)}</h3>
          <div class="ref">${esc(p.citation.replace(p.text_name + ", ", ""))}</div>
          <div class="shloka">${esc(p.sanskrit)}</div>
          <div class="interp-label">${t ? t.label : "Translation"}</div>
          <div class="interp ${t ? t.cls : ""}">${t ? esc(t.text) : pending("A translation is")}</div>
          <div class="row" style="justify-content:space-between;margin-top:14px">${badge(p.verification_status)}
            <button class="link-btn" data-passage="${esc(p.id)}">Full record and lineage →</button></div>
        </article>`; }).join("")}
      ${y.ingredients.length ? `<article class="card"><h3 style="text-align:left">Ingredients (Dravya) as stated</h3>
          <table class="table" style="margin-top:10px"><thead><tr><th>#</th><th>Dravya</th><th>In the shloka</th><th>Quantity as stated</th></tr></thead>
          <tbody>${y.ingredients.map((i) => `<tr><td class="dim">${i.seq}</td><td>${esc(i.dravya)}</td><td style="font-family:var(--deva)">${esc(i.dravya_sa || "")}</td><td>${esc(i.quantity_as_stated || "")}</td></tr>`).join("")}</tbody></table></article>` : ""}
      ${y.notes ? `<p class="muted" style="font-size:13px;text-align:center">${esc(y.notes)}</p>` : ""}
      <div class="row" style="margin-top:22px;justify-content:center">
        <button class="btn" data-ask="${esc(y.name_sa || y.name)}">Ask the assistant about ${esc(y.name)}</button>
        ${y.diseases.map((d) => `<a class="btn secondary" href="#/disease/${esc(d.id)}">${esc(d.name)} references</a>`).join("")}
      </div>`;
  }

  function yogaTile(y) {
    const p = y.primary_passage;
    const same = !y.name_sa || y.name_sa === y.name;
    const dis = (y.diseases || []);
    return `<a class="card y-tile" href="#/yoga/${esc(y.id)}">
      <div class="y-name">${esc(y.name_sa || y.name)}</div>
      ${same ? "" : `<div class="y-roman">${esc(y.name)}</div>`}
      <div class="y-meta">${y.kalpana ? `<span class="y-form">${esc(y.kalpana.replace(/\s*\(.*\)$/, ""))}</span>` : ""}
        ${(y.texts || []).map((t) => `<span class="y-book">${esc(t.replace(" Samhita", ""))}</span>`).join("")}</div>
      ${dis.length ? `<div class="y-dis">For ${dis.slice(0, 4).map((d) => esc(d.name)).join(", ")}${dis.length > 4 ? ` +${dis.length - 4}` : ""}</div>` : ""}
      <div class="y-cit">${p ? esc(p.citation) : ""}</div></a>`;
  }

  function yogaCard(y) {
    const p = y.primary_passage;
    return `
      <article class="card round">
        <h3>${esc(y.name)}</h3>
        <div class="ref">${p ? `${esc(p.text_name)} | ${esc(p.sthana)} ${esc(p.adhyaya)}/${esc(p.shloka_start === p.shloka_end ? p.shloka_start : p.shloka_start + "–" + p.shloka_end)}` : "No source linked"}</div>
        ${p ? `<div class="shloka">${esc(p.sanskrit)}</div>` : ""}
        <div class="panel">
          <h4>App display</h4>
          <table class="table kv">
            <tr><td>Yoga name</td><td>${esc(y.name)}</td></tr>
            <tr><td>Classical reference</td><td>${p ? esc(p.short_citation) : "n/a"}</td></tr>
            <tr><td>Content</td><td>${p ? `<button class="link-btn" data-passage="${esc(p.id)}">Original shloka →</button>` : "n/a"}</td></tr>
            <tr><td>Kalpana (form)</td><td>${esc(y.kalpana || "")}</td></tr>
            <tr><td>Language support</td><td>${p && (p.hindi || p.english) ? [p.hindi && "Hindi", p.english && "English"].filter(Boolean).join(" and ") : pending("Hindi and English translation")}</td></tr>
            <tr><td>Ingredients</td><td>${y.ingredients.length} dravya ${y.ingredients.length ? `<a class="link-btn" href="#/yoga/${esc(y.id)}">see table</a>` : ""}</td></tr>
            <tr><td>Preparation</td><td>${y.preparation ? esc(y.preparation) : notDoc}</td></tr>
            <tr><td>Matra</td><td>${y.matra ? esc(y.matra) : notDoc}</td></tr>
            <tr><td>Anupana</td><td>${y.anupana ? esc(y.anupana) : notDoc}</td></tr>
          </table>
        </div>
        <div class="badge-row" style="margin-top:14px">${badge(y.verification_status)}</div>
      </article>`;
  }

  const ORDER = ["Charaka", "Sushruta", "Ashtanga", "Bhela", "Yogaratnakar"];
  const bookRank = (name) => { const i = ORDER.findIndex((o) => name.startsWith(o)); return i < 0 ? 9 : i; };

  async function viewCompare(id) {
    markActive("compare");
    if (!id) id = state.diseases.find((d) => d.id === "jvara")?.id || state.diseases.find((d) => d.n_refs > 0)?.id;
    const [d, texts] = await Promise.all([api(`/api/diseases/${encodeURIComponent(id)}`), api("/api/texts")]);
    const SHOW = 6;
    const card = (p) => `
      <div class="source-card">
        <div class="source-head"><span class="cit">${esc(p.sthana)} ${esc(p.adhyaya)}/${esc(p.shloka_start === p.shloka_end ? p.shloka_start : p.shloka_start + "–" + p.shloka_end)}</span>
          <span class="sec-tag">${esc(p.section.replace("_", " "))}</span></div>
        <div class="shloka">${esc(p.sanskrit)}</div>
        <div class="interp ${trOf(p)?.cls || ""}">${trOf(p) ? esc(clip(trOf(p).text, 240)) : pending("A translation is")}</div>
        <div class="row" style="justify-content:space-between;margin-top:10px">${badge(p.verification_status)}
          <button class="link-btn" data-passage="${esc(p.id)}">Full record →</button></div>
      </div>`;
    const books = texts.map((t) => ({ t, list: d.by_text[t.name] || [] }))
      .sort((x, y) => (y.list.length > 0) - (x.list.length > 0) || bookRank(x.t.name) - bookRank(y.t.name));
    const cols = books.filter((b) => b.list.length).map(({ t, list }, i) => `
        <section class="cmp-col">
          <div class="col-head"><h3>${esc(t.name)}</h3><div class="muted">${esc(t.acharya.replace(/\s*\(.*\)$/, ""))} · ${list.length} reference${list.length === 1 ? "" : "s"}</div></div>
          ${list.slice(0, SHOW).map(card).join("")}
          ${list.length > SHOW ? `<div class="more" data-more="${i}" hidden>${list.slice(SHOW).map(card).join("")}</div>
            <button class="btn secondary more-btn" data-more-btn="${i}">Show all ${list.length} references</button>` : ""}
        </section>`).join("");
    const missing = books.filter((b) => !b.list.length).map((b) => esc(b.t.name));
    view.innerHTML = `
      <div class="head-center">
        <h1 class="kicker">Acharya comparison</h1>
        <p class="subtitle">How each Acharya addresses the same disease, side by side with the original shlokas.</p>
      </div>
      <div class="picker">
        <label for="cmp-select">Disease</label>
        <select id="cmp-select">${state.diseases.map((x) => `<option value="${esc(x.id)}" ${x.id === d.id ? "selected" : ""}>${esc(x.name)}${x.name_sa ? " · " + esc(x.name_sa) : ""}</option>`).join("")}</select>
        <a class="chip" href="#/chikitsa/${esc(d.id)}">Chikitsa by Acharya →</a>
      </div>
      ${missing.length ? `<p class="dim" style="text-align:center;font-size:13px;margin:-6px 0 18px">No chapter or passage on ${esc(d.name)} in: ${missing.join(", ")}</p>` : ""}
      <div class="compare-grid">${cols || `<div class="empty">No passages on ${esc(d.name)} in the books.</div>`}</div>`;
    $("#cmp-select").addEventListener("change", (e) => { location.hash = `#/compare/${e.target.value}`; });
    view.querySelectorAll("[data-more-btn]").forEach((b) => b.addEventListener("click", () => {
      const box = view.querySelector(`[data-more="${b.dataset.moreBtn}"]`);
      box.hidden = !box.hidden;
      b.textContent = box.hidden ? `Show all ${box.children.length + SHOW} references` : "Show fewer";
    }));
  }


  // ---------------------------------------------------------------- ask
  // ---------------------------------------------------------------- home: a clean start every time (no past answers)
  const SUGGESTIONS = [
    { icon: "chikitsa", title: "Pandu Roga chikitsa", sub: "Charaka, Sushruta, Vagbhata, Yogaratnakara", q: "Pandu roga ki chikitsa", mode: "ask" },
    { icon: "yogas", title: "Who gives Pippalyadi Ghrita?", sub: "Acharya and disease for one formulation", q: "Pippalyadi ghrita", mode: "ask" },
    { icon: "leaf", title: "Aamvata: chikitsa and pathya", sub: "Treatment by part, quoted from the book", q: "Aamvata", mode: "chikitsa" },
    { icon: "compare", title: "Jvara across Acharyas", sub: "Shodhana, pathya and yogas side by side", q: "Jwar", mode: "chikitsa" },
    { icon: "book", title: "कुष्ठ रोग में लेप", sub: "Ask in Hindi or Sanskrit too", q: "कुष्ठ रोग में लेप", mode: "ask" },
    { icon: "mortar", title: "Punarnava Mandura", sub: "Original shloka and the book's translation", q: "Punarnava Mandura", mode: "ask" },
  ];
  const ICONS = {
    chikitsa: '<path d="M12 21s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.5-7 10-7 10z"/><path d="M12 10v5M9.5 12.5h5"/>',
    yogas: '<path d="M6 10h12l-1.5 9h-9z"/><path d="M9 10V6a3 3 0 0 1 6 0v4"/>',
    leaf: '<path d="M5 19c0-9 6-14 15-14 0 9-5 15-14 15"/><path d="M5 19 14 10"/>',
    compare: '<path d="M12 4v16M5 8l-3 6h6zM19 8l-3 6h6z"/><path d="M5 8h14"/>',
    book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5"/>',
    mortar: '<path d="M4 11h16a8 8 0 0 1-16 0z"/><path d="m14 11 5-8"/>',
    send: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  };
  const svg = (k) => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${ICONS[k] || ""}</svg>`;
  const MODES = {
    ask: { label: "Ask the Samhitas", icon: "book", ph: window.innerWidth < 560 ? "Ask anything…" : "Ask about a disease or formulation…" },
    chikitsa: { label: "Chikitsa by Acharya", icon: "chikitsa", ph: window.innerWidth < 560 ? "A disease, e.g. Pandu" : "A disease: Pandu, Aamvata, Jwar…" },
    yoga: { label: "Find a formulation", icon: "yogas", ph: window.innerWidth < 560 ? "A formulation" : "A formulation: Pippalyadi ghrita…" },
  };
  let mode = "ask";

  function greeting() {
    const h = new Date().getHours();
    return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  }

  function viewAsk(q) {
    markActive("ask");
    mode = "ask";
    const st = state.health?.stats;
    view.innerHTML = `
      <div class="home ${q ? "chatting" : ""}" id="home">
        <section class="hero" id="hero">
          <div class="hero-mark">आ</div>
          <div class="hello">नमस्ते · ${greeting()}</div>
          <h1 class="hero-title">How can I help you today?</h1>
        </section>
        <section class="thread" id="thread" aria-live="polite"></section>
        <div class="composer-wrap" id="composer-wrap">
          <form class="composer" id="ask-form">
            <span class="composer-mode" id="composer-mode">${svg(MODES.ask.icon)}</span>
            <textarea id="ask-input" rows="1" autocomplete="off" placeholder="${esc(MODES.ask.ph)}" aria-label="Your question"></textarea>
            <button class="send" id="ask-btn" type="submit" aria-label="Send">${svg("send")}</button>
          </form>
          <div class="modes" role="tablist">${Object.entries(MODES).map(([k, m]) =>
            `<button type="button" class="mode ${k === "ask" ? "active" : ""}" data-mode="${k}" role="tab">${svg(m.icon)}${esc(m.label)}</button>`).join("")}</div>
        </div>
        <section class="suggest" id="suggest">${SUGGESTIONS.map((c, i) => `
          <button class="s-card" data-sug="${i}" style="animation-delay:${60 * i}ms">
            <span class="s-ico">${svg(c.icon)}</span>
            <span class="s-title">${esc(c.title)}</span>
            <span class="s-sub">${esc(c.sub)}</span>
          </button>`).join("")}</section>
        <div class="home-stats" id="home-stats">${st ? homeStats(st) : ""}</div>
        <p class="home-note">Educational reference built from the uploaded Samhitas. Not a substitute for a qualified Ayurveda practitioner.</p>
      </div>`;
    const input = $("#ask-input");
    const grow = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 180) + "px"; };
    input.addEventListener("input", grow);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#ask-form").requestSubmit(); } });
    $("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); submitHome(input.value); });
    view.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
    view.querySelectorAll("[data-sug]").forEach((b) => b.addEventListener("click", () => {
      const c = SUGGESTIONS[+b.dataset.sug];
      setMode(c.mode); input.value = c.q; submitHome(c.q);
    }));
    if (!st) api("/api/health").then((h) => { state.health = h; const el = $("#home-stats"); if (el) el.innerHTML = homeStats(h.stats); }).catch(() => {});
    if (q) { input.value = q; runAsk(q); } else input.focus();
  }

  function homeStats(st) {
    const items = [[st.texts, "classical texts"], [st.passages.toLocaleString("en-IN"), "verses indexed"],
      [st.diseases, "diseases"], [st.yogas, "formulations"]];
    return items.map(([n, l]) => `<div class="stat"><b>${esc(n)}</b><span>${esc(l)}</span></div>`).join("");
  }

  function setMode(k) {
    mode = k;
    view.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mode === k));
    $("#ask-input").placeholder = MODES[k].ph;
    $("#composer-mode").innerHTML = svg(MODES[k].icon);
    $("#ask-input").focus();
  }

  function submitHome(q) {
    q = (q || "").trim();
    if (!q) return;
    if (mode === "chikitsa") { location.hash = `#/chikitsa?q=${encodeURIComponent(q)}`; return; }
    if (mode === "yoga") { location.hash = `#/ask?q=${encodeURIComponent(q)}`; }
    runAsk(q);
  }

  async function runAsk(q) {
    q = (q || "").trim();
    if (!q) return;
    history.replaceState(null, "", `#/ask?q=${encodeURIComponent(q)}`);
    $("#home")?.classList.add("chatting");
    const input = $("#ask-input");
    if (input) { input.value = ""; input.style.height = "auto"; }
    $("#thread").innerHTML = `
      <div class="q-row"><div class="q-bubble">${esc(q)}</div></div>
      <div class="a-row"><div class="a-avatar">आ</div><div class="a-body" id="answer-area">
        <div class="typing"><span></span><span></span><span></span><em>Searching the Samhitas and checking every citation…</em></div></div></div>`;
    window.scrollTo({ top: 0 });
    const btn = $("#ask-btn");
    btn.disabled = true;
    try {
      const r = await api("/api/ask", { method: "POST", body: JSON.stringify({ query: q }) });
      renderAnswer(r);
    } catch (e) {
      $("#answer-area").innerHTML = `<div class="answer abstain">Request failed: ${esc(e.message)}</div>`;
    } finally {
      btn.disabled = false;
    }
  }


  function verifyBox(r) {
    const v = r.verification;
    if (!v) return "";
    const n = (v.cited_labels || []).length;
    if (r.answer_mode === "model_verified") {
      const s = v.sentences || [];
      return `<div class="verify"><span class="icon">✓</span><div><b>AyurParam answer verified.</b> ${s.filter((x) => x.supported).length}/${s.length} sentences are supported by the sources they cite; no invented references or quantities.</div></div>`;
    }
    if (r.answer_mode === "extractive_fallback") {
      return `<div class="verify warn"><span class="icon">!</span><div><b>The model's answer failed verification</b> (${esc((v.reasons || []).join("; "))}), so it was discarded. Showing the answer assembled directly from the database instead.</div></div>`;
    }
    return `<div class="verify"><span class="icon">✓</span><div><b>Grounded by construction.</b> Every statement above is taken from the curated database and linked to ${n} cited source${n === 1 ? "" : "s"}.</div></div>`;
  }

  function sourceCard(s) {
    return `
      <div class="source-card" id="src-${esc(s.label)}">
        <div class="source-head"><span><span class="label">${esc(s.label)}</span> · <span class="cit">${esc(s.citation)}</span></span>${badge(s.verification_status)}</div>
        <div class="shloka">${esc(s.sanskrit)}</div>
        <div class="interp ${trOf(s)?.cls || ""}">${trOf(s) ? esc(clip(trOf(s).text, 420)) : pending("A translation is")}</div>
        <div class="row" style="justify-content:space-between;margin-top:10px">
          <span class="dim" style="font-size:12.5px">${s.book_page ? "Book page " + esc(s.book_page) : ""}</span>
          <button class="link-btn" data-passage="${esc(s.id)}">Open exact reference →</button>
        </div>
      </div>`;
  }

  function renderAnswer(r) {
    const area = $("#answer-area");
    if (!area) return;
    const cls = r.answer_mode === "safety" ? "safety" : r.abstained ? "abstain" : "";
    const trace = {
      intents: r.analysis.intents, entities: r.analysis.entities.map((e) => `${e.kind}:${e.name} ("${e.surface}")`),
      evidence: r.evidence, answer_mode: r.answer_mode, backend: r.backend, safety: r.safety.flag,
      retrieval: r.retrieval.map((h) => `${h.citation}  score=${h.score} coverage=${h.coverage}${h.vector_similarity != null ? " sim=" + h.vector_similarity : ""}${h.linked_to.length ? "  linked:" + h.linked_to.join(",") : ""}`),
      latency_ms: r.latency_ms,
    };
    area.innerHTML = `
      <div class="answer-layout">
        <div>
          <div class="answer ${cls}">
            ${md(r.answer)}
            ${r.abstained ? "" : verifyBox(r)}
            <details class="trace"><summary>How this answer was produced</summary><pre>${esc(JSON.stringify(trace, null, 2))}</pre>
              ${r.rejected_model_answer ? `<div class="interp-label">Rejected model output</div><pre>${esc(r.rejected_model_answer)}</pre>` : ""}</details>
          </div>
          <p class="dim" style="font-size:12.5px;margin-top:10px">${esc(r.disclaimer)}</p>
        </div>
        <div>${r.sources.length ? `<div class="section-label" style="margin-top:0">Sources (${r.sources.length})</div>${r.sources.map(sourceCard).join("")}` :
          r.abstained && r.answer_mode !== "safety" ? `<div class="empty">No passage was strong enough to cite. Try naming a disease or formulation that is in the library.</div>` : ""}</div>
      </div>
      ${(r.formulation_matches || []).length ? `<div class="section-label">Where this formulation is given, Acharya-wise</div>${r.formulation_matches.map(formulationWhere).join("")}` : ""}
      ${r.chikitsa_report ? chikitsaReport(r.chikitsa_report, { link: true }) :
        (r.formulations_by_acharya || []).map((x) => formulationsPanel(x.by_acharya, `Formulations for ${x.disease}, Acharya-wise`)).join("")}`;
  }

  // ---------------------------------------------------------------- search
  function viewSearch(q) {
    markActive("search");
    view.innerHTML = `
      <div class="head-center"><h1 class="kicker">Passage search</h1>
        <p class="subtitle">Direct search over the indexed shlokas (Devanagari, IAST or casual spelling). No generation, just ranked passages.</p></div>
      <form class="ask-box" id="search-form"><input id="search-input" value="${esc(q || "")}" placeholder="e.g. haritaki, virechana, पुनर्नवा" aria-label="Search" />
        <button class="btn" type="submit">Search</button></form>
      <div id="search-results" style="margin-top:22px"></div>`;
    const go = async (term) => {
      if (!term.trim()) return;
      history.replaceState(null, "", `#/search?q=${encodeURIComponent(term)}`);
      $("#search-results").innerHTML = `<div class="loading"><span class="spinner"></span>Searching…</div>`;
      const r = await api(`/api/search?q=${encodeURIComponent(term)}&k=20`);
      $("#search-results").innerHTML = `<p class="muted">${esc(r.evidence.detail)}</p>` + (r.results.map((s) => `
        <div class="source-card">
          <div class="source-head"><span class="cit">${esc(s.citation)}</span><span class="dim" style="font-size:12px">score ${s.retrieval.score} · coverage ${Math.round(s.retrieval.coverage * 100)}%</span></div>
          <div class="shloka">${esc(s.sanskrit)}</div>
          <div class="interp ${trOf(s)?.cls || ""}">${trOf(s) ? esc(clip(trOf(s).text, 300)) : pending("A translation is")}</div>
          <div class="row" style="justify-content:space-between;margin-top:10px">${badge(s.verification_status)}<button class="link-btn" data-passage="${esc(s.id)}">Full record →</button></div>
        </div>`).join("") || '<div class="empty">No matching passages.</div>');
    };
    $("#search-form").addEventListener("submit", (e) => { e.preventDefault(); go($("#search-input").value); });
    if (q) go(q);
  }

  // ---------------------------------------------------------------- about
  async function viewAbout() {
    markActive("about");
    const texts = await api("/api/texts");
    const h = state.health || (state.health = await api("/api/health").catch(() => null));
    view.innerHTML = `
      <div class="head-center"><h1 class="kicker">About AyurSetu</h1><div class="title">A learning tool, not a prescriber</div>
        <p class="subtitle">AI assists discovery and explanation; every answer remains traceable to its cited classical source.</p></div>
      <div class="flow">
        ${[["Curate", "Only the uploaded books: OCR'd verse by verse, with Sthana / Adhyaya / Shloka, book page and the book's own translation."],
           ["Retrieve", "Fetch relevant passages (BM25 + optional multilingual vectors) before anything is written."],
           ["Generate", "AyurParam answers only from the numbered sources it is given, with [S#] citations."],
           ["Verify", "Citations, verse numbers, quantities and sentence support are checked; failing answers are discarded."],
           ["Abstain", "If the evidence is insufficient, the assistant says so instead of guessing."]]
          .map(([t, d], i) => `<div class="card"><span class="num">0${i + 1}</span><h3>${t}</h3><p>${d}</p></div>`).join("")}
      </div>
      <div class="section-label">Trust rules</div>
      <div class="panel"><ul class="checklist">
        <li>No invented citations</li><li>No unsupported formulation claims</li><li>Original source text always visible</li>
        <li>Verification status shown on every verse</li><li>Clear "insufficient evidence" response</li><li>No personal diagnosis or dosage</li></ul></div>
      ${h ? `<div class="section-label">The library at a glance</div><div class="home-stats about-stats">${homeStats(h.stats)}</div>` : ""}
      <div class="section-label">Books in the library</div>
      <p class="muted" style="font-size:14px;margin-top:0">All passages were read from the scanned pages by OCR and are shown exactly as read. Each verse keeps its book page and PDF page so it can be checked against the printed text; until then it is marked <em>unverified</em>.</p>
      <div class="table-scroll"><table class="table books-table"><thead><tr><th>Text</th><th>Acharya</th><th>Edition (as stated in the book)</th><th class="num-col">Verses</th></tr></thead>
        <tbody>${[...texts].sort((a, b) => bookRank(a.name) - bookRank(b.name)).map((t) => `<tr>
          <td><b>${esc(t.name)}</b><div class="deva-sub">${esc(t.name_sa || "")}</div></td>
          <td>${esc((t.acharya || "").replace(/\s*\(.*\)$/, ""))}</td>
          <td class="muted">${esc(t.edition || "")}<div class="dim file">${esc(t.source_file || "")}</div></td>
          <td class="num-col">${t.passage_count.toLocaleString("en-IN")}</td></tr>`).join("")}</tbody></table></div>
      <div class="vision"><b>OUR VISION</b><span>To take Ayurveda forward digitally while keeping its knowledge rooted in authentic classical literature.</span></div>`;
  }

  // ---------------------------------------------------------------- router
  async function route() {
    const hash = location.hash || "#/ask";
    const [path, query] = hash.slice(1).split("?");
    const params = new URLSearchParams(query || "");
    const [, name, id] = path.split("/");
    $("#modal").hidden = true;
    try {
      if (name === "disease") await viewDisease(id && decodeURIComponent(id));
      else if (name === "yogas" || name === "yoga") await viewYogas(id && decodeURIComponent(id), params);
      else if (name === "compare") await viewCompare(id && decodeURIComponent(id));
      else if (name === "chikitsa") await viewChikitsa(id && decodeURIComponent(id), params.get("q"));
      else if (name === "search") viewSearch(params.get("q"));
      else if (name === "about") await viewAbout();
      else viewAsk(params.get("q"));
    } catch (e) {
      view.innerHTML = `<div class="empty">Could not load this page: ${esc(e.message)}</div>`;
    }
    window.scrollTo(0, 0);
  }

  window.addEventListener("hashchange", route);
  loadSidebar().then(route);
})();
