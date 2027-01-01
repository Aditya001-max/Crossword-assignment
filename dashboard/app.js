/* ============================================================
   Crossword AI Studio — Visual Interactive Client
   Same playful editorial UX as Crossword_AI_Studio.html,
   powered 100% by real saved experiments & live backend API.
   ============================================================ */

(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const PERSONAS = [
    { id: "sports_fan", name: "Sports fan", short: "Sports", icon: "◉", limit: 3, access: "Sports articles; other headlines only" },
    { id: "entertainment_fan", name: "Entertainment fan", short: "Entertainment", icon: "♫", limit: 4, access: "Entertainment articles; other headlines only" },
    { id: "current_affairs_fan", name: "Current affairs fan", short: "Current affairs", icon: "▤", limit: 6, access: "Politics, business & tech articles; others headlines" },
  ];

  const CRUMBS = {
    overview: "Discover",
    arena: "Agent Arena",
    creator: "Creator Workshop",
    learning: "Self-Improvement Loop",
    tech: "Tech & Algorithms",
    proof: "Evidence",
    play: "Play Crossword",
    live: "Live Studio",
  };

  let runs = [];
  let cachedDates = [];
  let config = {};
  let runData = null;
  let dailyArchive = [];
  let dailyRecordsByDate = {};
  let todayUtc = null;
  let todayAvailable = false;
  let selectedDate = null;
  let calViewYear = 2027;
  let calViewMonth = 0; // 0-indexed
  let dailyNewsDates = [];
  let dailyGenPoll = null;
  let dailyGenInFlight = false;
  let isVercelRuntime = false;
  let page = "overview";
  let pIndex = 0;
  let personaIndex = 0;
  let step = 0;
  let playing = false;
  let replayTimer = null;
  let creatorWord = 0;
  let roundIndex = 3; // Default Round 4 — downward correction!
  let loopStep = 3; // Highlight active node in the 5-node feedback loop
  let loopPlaying = false;
  let loopTimer = null;
  let toastTimer = null;
  let modalAction = null;
  let game = { letters: {}, word: 0, cell: null, checked: false, start: null, finished: false, reveals: 0, submittedScore: false };
  let livePoll = null;
  let lastLiveStatus = "idle";

  const key = (r, c) => `${r},${c}`;
  const getGridRows = (p) => p?.grid?.rows || p?.grid || [];
  const positions = (w) => Array.from({ length: w.answer.length }, (_, i) => [w.row - 1 + (w.direction === "down" ? i : 0), w.col - 1 + (w.direction === "across" ? i : 0)]);
  const wordMap = (p) => Object.fromEntries(p.words.map((w) => [w.id, w]));

  function notify(msg) {
    $("#toast").textContent = msg;
    $("#toast").classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $("#toast").classList.remove("show"), 2900);
  }

  function confirmModal(title, text, action) {
    $("#modalTitle").textContent = title;
    $("#modalText").textContent = text;
    modalAction = action;
    $("#modal").classList.add("open");
    $("#modalOk").focus();
  }

  async function api(url, opts) {
    const res = await fetch(url, opts);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || data.message || res.statusText);
    return data;
  }

  function puzzlesList() {
    const dailyEntries = Object.values(dailyRecordsByDate)
      .sort((a, b) => b.date.localeCompare(a.date))
      .map((rec) => ({
        label: "daily",
        puzzle_id: rec.submission?.puzzle_id || `daily-${rec.date}`,
        news_date: rec.date,
        grid: getGridRows(rec.submission),
        words: rec.submission?.words || [],
        plays: rec.submission?.plays || [],
        evidences: rec.private?.evidences || [],
        craft_metrics: rec.private?.craft_metrics || null,
        creator_version: rec.creator_version ?? 5,
        hasSubmission: Boolean(rec.submission),
        isDaily: true,
        events: rec.events || [],
        validation: rec.validation || null,
        usage: rec.usage || null,
        news_summary: rec.news_summary || null,
        human_stats: rec.human_stats || null,
      }));
    const runEntries = (runData?.puzzles || []).map((entry) => {
      const base = entry.submission || entry.private;
      return {
        label: entry.label,
        puzzle_id: base.puzzle_id || entry.label,
        news_date: base.news_date,
        grid: getGridRows(base),
        words: base.words || [],
        plays: entry.submission?.plays || [],
        evidences: entry.private?.evidences || [],
        craft_metrics: entry.private?.craft_metrics || null,
        creator_version: entry.private?.creator_version ?? null,
        hasSubmission: Boolean(entry.submission),
        isDaily: false,
        events: [],
        validation: null,
        usage: null,
        news_summary: null,
        human_stats: null,
      };
    });
    return [...dailyEntries, ...runEntries];
  }

  function pz() {
    const list = puzzlesList();
    return list[pIndex] || list[0] || null;
  }

  // ---------- Navigation & Theme ----------
  function choosePage(name) {
    if (!$(`#page-${name}`)) return;
    if (name !== "arena") stopReplay();
    if (name !== "learning") stopLoopAuto();
    page = name;
    $$(".page").forEach((n) => n.classList.toggle("active", n.id === `page-${name}`));
    $$(".nav-button").forEach((n) => n.classList.toggle("active", n.dataset.page === name));
    $("#crumb").textContent = CRUMBS[name] || name;
    if (name === "arena") renderArena();
    if (name === "creator") renderCreator();
    if (name === "learning") renderLearning();
    if (name === "tech") renderTech();
    if (name === "proof") renderProof();
    if (name === "play") renderGame();
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  function initTheme() {
    const saved = localStorage.getItem("crosswordTheme") || "light";
    document.documentElement.dataset.theme = saved;
    $("#themeToggle").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("crosswordTheme", next); } catch { /* ignore */ }
      if (runData) { renderLearning(); renderProof(); }
    };
  }

  // ---------- Shared Grid Renderer ----------
  function renderGrid(target, p, opts = {}) {
    const out = $(target);
    out.replaceChildren();
    if (!p) return;
    const nums = {};
    p.words.forEach((w) => { nums[key(w.row - 1, w.col - 1)] = w.id.replace(/[^0-9]/g, ""); });
    const active = new Set(opts.word ? positions(opts.word).map(([r, c]) => key(r, c)) : []);
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const ch = p.grid[r][c];
        const k = key(r, c);
        const black = ch === "#";
        const cell = el(black ? "div" : (opts.click ? "button" : "div"), "cell" + (black ? " black" : ""));
        if (!black) {
          const val = opts.solution ? ch : (opts.letters?.[k] || "");
          if (val && opts.revealed) cell.classList.add("revealed");
          if (active.has(k)) cell.classList.add("active-word");
          if (opts.selected === k) cell.classList.add("selected");
          if (opts.checked && val) cell.classList.add(val === ch ? "correct" : "wrong");
          if (nums[k]) cell.append(el("span", "num", nums[k]));
          cell.append(el("span", "letter", val));
          if (opts.click) {
            cell.type = "button";
            cell.setAttribute("aria-label", `Row ${r + 1}, column ${c + 1}${val ? `, ${val}` : ""}`);
            cell.onclick = () => opts.click(r, c);
            cell.tabIndex = opts.selected === k ? 0 : -1;
          }
        }
        out.append(cell);
      }
    }
  }

  function setMeter(target, count, max, cls) {
    const out = $(target);
    out.replaceChildren();
    for (let i = 0; i < max; i++) out.append(el("i", i < count ? (cls || "filled") : ""));
  }

  // ---------- Load Run (name preserved for test_dashboard.py) ----------
  async function loadRun(runId) {
    runData = await api(`/api/run/${encodeURIComponent(runId)}`);
    const list = puzzlesList();
    // Default to final-2 (real sports_fan give-up!) or first playable puzzle
    const prefIdx = list.findIndex((p) => p.label === "final-2" && p.hasSubmission);
    pIndex = prefIdx >= 0 ? prefIdx : Math.max(0, list.findIndex((p) => p.hasSubmission));
    const logLen = (runData.improvement_log || []).length;
    roundIndex = logLen >= 4 ? 3 : Math.max(0, logLen - 1);
    creatorWord = 0;
    step = 0;
    stopReplay();

    renderSelects();
    renderHero();
    renderOverviewStats();
    renderArena();
    renderCreator();
    renderLearning();
    renderProof();
    resetGame(false);
    renderGame();
    renderValidatorCards(false);
    $("#dataBadge").innerHTML = `<span class="dot"></span> ${esc(runId)}`;
    $("#learningRunPill").textContent = runId;
  }

  function renderSelects() {
    const list = puzzlesList();
    ["#arenaPuzzleSelect", "#creatorPuzzleSelect", "#gamePuzzleSelect"].forEach((sel) => {
      const node = $(sel);
      node.replaceChildren();
      list.forEach((p, i) => {
        if (sel === "#arenaPuzzleSelect" && !p.hasSubmission) return;
        const o = el("option", "", `${p.label} · ${p.news_date}`);
        o.value = String(i);
        node.append(o);
      });
      node.value = String(pIndex);
      node.onchange = () => {
        pIndex = Number(node.value);
        stopReplay();
        step = 0;
        creatorWord = 0;
        resetGame(false);
        renderSelects();
        renderArena();
        renderCreator();
        renderGame();
      };
    });
  }

  // ---------- 1. DISCOVER (OVERVIEW) ----------
  function renderHero() {
    const out = $("#heroGrid");
    out.replaceChildren();
    const list = puzzlesList();
    const heroP = (selectedDate && list.find((p) => p.isDaily && p.news_date === selectedDate))
      || list.find((p) => p.isDaily)
      || list.find((p) => p.label === "final-1")
      || list[0];
    if (!heroP) return;
    heroP.grid.forEach((row) => [...row].forEach((ch) => out.append(el("span", ch === "#" ? "black" : "", ch === "#" ? "" : ch))));
  }

  function renderOverviewStats() {
    const ab = runData?.ablation;
    const log = runData?.improvement_log || [];
    const target = $("#overviewStats");
    if (ab) {
      const pct = ab.pct_loss_improvement != null ? Math.round(ab.pct_loss_improvement) : 0;
      target.innerHTML = `
        <div class="stat"><div class="label">Target deviation loss</div><div class="val">−<strong>${pct}%</strong></div><div class="foot">${ab.mean_loss_v0.toFixed(2)} → ${ab.mean_loss_v5.toFixed(2)} on unseen dates</div></div>
        <div class="stat"><div class="label">Personas in target [5–6]</div><div class="val"><strong>${ab.in_band_v5}</strong>/${ab.total_persona_slots}</div><div class="foot">Up from ${ab.in_band_v0}/${ab.total_persona_slots} on V0</div></div>
        <div class="stat"><div class="label">Training rounds</div><div class="val"><strong>${log.length}</strong>/5</div><div class="foot">Real Guardian news · ${ab.win_tie_loss_days || "—"}</div></div>`;
    } else {
      target.innerHTML = `
        <div class="stat"><div class="label">Training rounds</div><div class="val"><strong>${log.length}</strong></div><div class="foot">${esc(runData?.run_id || "")}</div></div>
        <div class="stat"><div class="label">Cached puzzles</div><div class="val"><strong>${puzzlesList().length}</strong></div><div class="foot">Click Arena to replay</div></div>
        <div class="stat"><div class="label">Player state</div><div class="val"><strong>Fixed</strong></div><div class="foot">3 isolated personas</div></div>`;
    }
  }

  // ---------- 2. AGENT ARENA ----------
  function getActivePlay(p) {
    return p?.plays?.find((pl) => pl.persona === PERSONAS[personaIndex].id) || { attempts: [], words_solved: 0, gave_up: false };
  }

  function replayEvents(p) {
    const pr = PERSONAS[personaIndex];
    const pl = getActivePlay(p);
    const map = wordMap(p);
    const ns = p.news_summary || (runData?.news_summaries || {})[p.news_date];
    const realCreatorEvents = (p.events || []).filter((ev) => ["news", "candidates", "grid", "clues", "validator"].includes(ev.kind));
    const events = [];
    if (realCreatorEvents.length) {
      realCreatorEvents.forEach((ev) => {
        const stg = ev.kind === "news" || ev.kind === "candidates" ? 0 : 1;
        const det = ev.detail || {};
        let desc = ev.message;
        if (ev.kind === "candidates" && det.drop_reasons && Object.keys(det.drop_reasons).length) {
          desc += ` Dropped: ${Object.entries(det.drop_reasons).map(([k, v]) => `${k}=${v}`).join(", ")}.`;
        }
        events.push({
          tag: `Creator · ${ev.kind} (${ev.ts})`,
          title: ev.kind === "news" ? "Guardian news collected" : ev.kind === "candidates" ? "Candidates verified & scored" : ev.kind === "grid" ? "9×9 grid constructed" : ev.kind === "clues" ? "Grounded clues finalized" : "Official check_puzzle.py",
          desc,
          stage: stg,
        });
      });
    } else {
      events.push(
        { tag: "Creator · news", title: "News becomes a puzzle", desc: ns && ns.available ? `${ns.total_articles} verified Guardian articles from ${p.news_date}.` : `Verified same-day source metadata for ${p.news_date}.`, stage: 0 },
        { tag: "Creator · grid", title: "Eight connected words", desc: `9×9 connected grid${p.craft_metrics ? ` · ${p.craft_metrics.crossings_count} crossings · specificity ${(p.craft_metrics.news_specificity_avg ?? 0).toFixed(2)}` : ""}.`, stage: 1 },
      );
    }
    events.push({ tag: "Player · firewall", title: `${pr.name} gets ready`, desc: `${pr.access}. Stops after ${pr.limit} consecutive misses.`, stage: 2 });
    let streak = 0, success = 0;
    const solvedWordsSoFar = [];
    for (const a of pl.attempts || []) {
      const w = map[a.word];
      if (!w) continue;
      const wCells = new Set(positions(w).map(([r, c]) => key(r, c)));
      let crossingsVisible = 0;
      if (typeof a.revealed_crossings_at_attempt === "number") {
        crossingsVisible = a.revealed_crossings_at_attempt;
      } else {
        const covered = new Set();
        solvedWordsSoFar.forEach((sw) => positions(sw).forEach(([r, c]) => { if (wCells.has(key(r, c))) covered.add(key(r, c)); }));
        crossingsVisible = covered.size;
      }
      const ok = a.guess === w.answer;
      if (ok) { streak = 0; success++; solvedWordsSoFar.push(w); } else streak++;
      events.push({
        tag: `Player · ${w.topic.replace("_", " ")} · ${crossingsVisible} crossing${crossingsVisible === 1 ? "" : "s"}`,
        title: ok ? "Correct answer!" : (a.guess ? "Incorrect guess" : "Passed (blank)"),
        desc: `${w.id} · ${w.clue} (${crossingsVisible} crossing letter${crossingsVisible === 1 ? "" : "s"} revealed before attempt)`,
        word: w, guess: a.guess || "", ok, streak, success, crossingsVisible, stage: 3,
      });
    }
    const band = pl.words_solved < 5 ? "too difficult" : (pl.words_solved > 6 ? "too easy" : "right on target");
    events.push({ tag: "Evaluation", title: pl.gave_up ? "Player gave up" : "Round complete", desc: `Scored ${pl.words_solved}/8 — ${band} (goal: 5–6).`, stage: 4 });
    events.push({ tag: p.isDaily ? "Mode · Frozen V5" : "Learning", title: p.isDaily ? "Daily puzzle stays frozen" : "Feedback loops back", desc: p.isDaily ? "Daily & human gameplay never mutate the controlled training CreatorState." : "Only the Creator updates its strategy file. Jump to Learning Lab to see the shift.", stage: 5 });
    return events;
  }

  function renderArena() {
    const p = pz();
    if (!p || !p.hasSubmission) return;
    const pr = PERSONAS[personaIndex];
    const events = replayEvents(p);
    step = Math.max(0, Math.min(step, events.length - 1));
    const e = events[step];
    const letters = {};
    let score = 0, miss = 0, last = null;
    for (let i = 0; i <= step; i++) {
      const ev = events[i];
      if (ev.stage === 3) {
        last = ev; miss = ev.streak; score = ev.success;
        if (ev.ok) positions(ev.word).forEach(([r, c], idx) => { letters[key(r, c)] = ev.word.answer[idx]; });
      }
    }

    $("#arenaCreatorSub").textContent = p.creator_version != null ? `Creator v${p.creator_version} · adapts` : "Frozen Creator";
    $("#arenaBoardLabel").textContent = `${p.label} · ${p.news_date}`;
    const stageNames = ["Review news", "Build 9×9 grid", "Write clues", "Hand to player", "Score results", "Update strategy"];
    const curIdx = e.stage === 5 ? 5 : e.stage === 4 ? 4 : e.stage >= 2 ? 3 : e.stage === 1 ? 2 : 0;
    const cs = $("#creatorStages");
    cs.replaceChildren();
    stageNames.forEach((s, i) => {
      const row = el("div", `stage-item ${i === curIdx ? "current" : (i < curIdx ? "done" : "")}`);
      row.append(el("span", "point", i < curIdx ? "✓" : String(i + 1)), el("span", "", s));
      cs.append(row);
    });
    $("#creatorActivity").textContent = e.stage < 2 ? "Preparing verified puzzle" : e.stage < 4 ? "Waiting for player guesses" : e.stage === 4 ? "Reading score deviation" : "Ready to adapt strategy";

    const po = $("#personaOptions");
    po.replaceChildren();
    PERSONAS.forEach((item, i) => {
      const b = el("button", `persona-option ${i === personaIndex ? "active" : ""}`);
      b.type = "button";
      b.append(el("span", "picon", item.icon));
      const d = el("span");
      d.append(el("b", "", item.short), el("small", "", `${item.limit} misses max`));
      b.append(d);
      b.onclick = () => { stopReplay(); personaIndex = i; step = 0; renderArena(); };
      po.append(b);
    });

    renderGrid("#arenaBoard", p, { letters, word: e.word, revealed: true });
    $("#arenaClue").textContent = e.word ? `${e.word.id} · ${e.word.clue}` : (e.stage < 3 ? "Solution hidden from the player." : "Solved words stay lit on the grid.");
    $("#arenaScore").textContent = `${score}/8`;
    setMeter("#scoreMeter", score, 8);
    $("#streakLabel").textContent = `Miss streak: ${miss} / ${pr.limit}`;
    setMeter("#streakMeter", miss, pr.limit, "miss");

    const box = $("#attemptBox");
    box.replaceChildren(el("div", "small muted", last ? "Latest guess" : "Authorized access"));
    if (last) {
      box.append(
        el("div", `guess ${last.ok ? "success" : "failure"}`, last.guess || "—"),
        el("div", `small ${last.ok ? "success" : "failure"}`, last.ok ? "✓ Match · streak reset" : (miss >= pr.limit ? "✕ Limit hit · gave up" : "✕ Miss"))
      );
    } else {
      box.append(el("div", "", pr.access));
    }

    $("#eventTag").textContent = e.tag;
    $("#eventTitle").textContent = e.title;
    $("#eventDesc").textContent = e.desc;
    $("#replayCount").textContent = `${step + 1} / ${events.length}`;
    $("#replayScrub").max = String(events.length - 1);
    $("#replayScrub").value = String(step);
    $("#replayProgress").style.width = `${(100 * step) / Math.max(1, events.length - 1)}%`;
    $("#replayPrev").disabled = step === 0;
    $("#replayNext").disabled = step === events.length - 1;
    $("#replayPlay").textContent = playing ? "Ⅱ Pause" : "▶ Play";

    const logEl = $("#eventLog");
    logEl.replaceChildren();
    events.slice(0, step + 1).forEach((ev, i) => {
      const row = el("button", `event-row ${i === step ? "current" : ""}`);
      row.type = "button";
      row.append(el("time", "", String(i + 1).padStart(2, "0")), el("span", "", ev.title));
      row.onclick = () => { stopReplay(); step = i; renderArena(); };
      logEl.append(row);
    });
    logEl.scrollTop = logEl.scrollHeight;
  }

  function stopReplay() {
    playing = false;
    clearInterval(replayTimer);
    replayTimer = null;
    if ($("#replayPlay")) $("#replayPlay").textContent = "▶ Play";
  }

  function toggleReplay() {
    if (playing) { stopReplay(); renderArena(); return; }
    const p = pz();
    if (!p) return;
    if (step >= replayEvents(p).length - 1) step = 0;
    playing = true;
    renderArena();
    replayTimer = setInterval(() => {
      if (step >= replayEvents(p).length - 1) { stopReplay(); renderArena(); return; }
      step++;
      renderArena();
    }, Number($("#replaySpeed").value));
  }

  // ---------- 3. CREATOR WORKSHOP ----------
  function validateLocal(p) {
    const okGrid = p.grid.length === 9 && p.grid.every((r) => /^[A-Z#]{9}$/.test(r));
    const ws = p.words || [];
    const okWords = ws.length === 8 && new Set(ws.map((w) => w.answer)).size === 8;
    const occ = {};
    let match = okGrid;
    for (const w of ws) {
      positions(w).forEach(([r, c], i) => {
        if (r < 0 || r >= 9 || c < 0 || c >= 9 || p.grid[r][c] !== w.answer[i]) match = false;
        (occ[key(r, c)] ??= []).push(w.id);
      });
    }
    const seen = new Set(ws.length ? [ws[0].id] : []);
    let changed = true;
    while (changed) {
      changed = false;
      Object.values(occ).forEach((ids) => {
        if (ids.some((id) => seen.has(id))) ids.forEach((id) => { if (!seen.has(id)) { seen.add(id); changed = true; } });
      });
    }
    const sourcesOk = ws.every((w) => w.source?.published_date === p.news_date && /^https?:\/\//i.test(w.source?.url || ""));
    const actual = [];
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        if (p.grid[r][c] === "#") continue;
        if (c === 0 || p.grid[r][c - 1] === "#") {
          let t = ""; for (let j = c; j < 9 && p.grid[r][j] !== "#"; j++) t += p.grid[r][j];
          if (t.length >= 2) actual.push(`across:${r},${c}:${t}`);
        }
        if (r === 0 || p.grid[r - 1][c] === "#") {
          let t = ""; for (let j = r; j < 9 && p.grid[j][c] !== "#"; j++) t += p.grid[j][c];
          if (t.length >= 2) actual.push(`down:${r},${c}:${t}`);
        }
      }
    }
    const wanted = ws.map((w) => `${w.direction}:${w.row - 1},${w.col - 1}:${w.answer}`);
    const noExtra = actual.length === wanted.length && actual.every((a) => wanted.includes(a));
    return [["9 × 9 grid", okGrid], ["8 unique answers", okWords], ["Entries match grid", match], ["Connected entries", seen.size === 8], ["Same-date sources", sourcesOk], ["No unintended runs", noExtra]];
  }

  function renderCreator() {
    const p = pz();
    if (!p) return;
    const w = p.words[creatorWord] || p.words[0];
    $("#creatorDate").textContent = p.news_date;
    const cm = p.craft_metrics;
    const strip = $("#creatorCraftStrip");
    if (strip) {
      const pills = [
        ["Creator", p.creator_version != null ? `v${p.creator_version}` : "Frozen V5"],
        ["Grid", cm ? `9×9 · ${cm.crossings_count} crossings` : "9×9 connected"],
        ["Headline-visible", cm ? `${cm.headline_visible_count}/8` : "Verified"],
        ["Specificity", cm ? (cm.news_specificity_avg ?? 0).toFixed(2) : "—"],
        ["Generic warnings", cm ? String((cm.generic_answer_warnings || []).length) : "0"],
        ["Sources", cm ? `${cm.unique_sources} unique` : "8 verified"],
        ["Avg clue len", cm ? `${cm.avg_clue_words} words` : "—"],
      ];
      strip.innerHTML = pills.map(([k, v]) => `<span class="craft-pill">${esc(k)}: <strong>${esc(v)}</strong></span>`).join("");
    }
    renderGrid("#creatorBoard", p, {
      solution: true, word: w,
      click: (r, c) => {
        const idx = p.words.findIndex((x) => positions(x).some(([a, b]) => a === r && b === c));
        if (idx >= 0) { creatorWord = idx; renderCreator(); }
      },
    });
    const ev = p.evidences.find((x) => x.url === w.source?.url);
    const info = $("#wordInfo");
    info.replaceChildren(el("strong", "", `${w.id} · ${w.answer} (${w.answer.length})`), el("div", "", w.clue));
    if (ev?.evidence_quote) info.append(el("div", "small muted", `“${ev.evidence_quote.slice(0, 140)}”`));
    if (/^https?:\/\//i.test(w.source?.url || "")) {
      const a = el("a", "small", "Read Guardian source ↗");
      a.href = w.source.url; a.target = "_blank"; a.rel = "noopener";
      info.append(a);
    }

    const list = $("#wordList");
    list.replaceChildren();
    p.words.forEach((x, i) => {
      const b = el("button", `word-card ${i === creatorWord ? "active" : ""}`);
      b.type = "button";
      const top = el("div", "word-title");
      top.append(el("strong", "", `${x.id} · ${x.answer}`), el("span", `topic ${x.topic}`, x.topic.replaceAll("_", " ")));
      b.append(top, el("p", "", x.clue));
      b.onclick = () => { creatorWord = i; renderCreator(); };
      list.append(b);
    });

    const v = $("#validationList");
    v.replaceChildren();
    validateLocal(p).forEach(([label, ok]) => {
      const row = el("div", "panel pad");
      row.style.cssText = "display:flex;justify-content:space-between;align-items:center";
      row.append(el("strong", "", label), el("span", `pill ${ok ? "good" : "warn"}`, ok ? "✓ Pass" : "Check"));
      v.append(row);
    });
  }

  // ---------- 4. SELF-IMPROVEMENT LOOP (V0 -> V5) ----------
  function stopLoopAuto() {
    loopPlaying = false;
    clearInterval(loopTimer);
    loopTimer = null;
    if ($("#loopPlayBtn")) $("#loopPlayBtn").textContent = "▶ Animate V0 → V5";
  }

  function toggleLoopAuto() {
    const log = runData?.improvement_log || [];
    if (!log.length) return;
    if (loopPlaying) {
      stopLoopAuto();
      $("#loopStatusText").textContent = `Paused at Round ${log[roundIndex].round_num} · Stage ${loopStep + 1}/5`;
      return;
    }
    if (roundIndex >= log.length - 1 && loopStep >= 4) { roundIndex = 0; loopStep = 0; }
    loopPlaying = true;
    $("#loopPlayBtn").textContent = "Ⅱ Pause loop";
    renderLearning();
    const tick = () => {
      loopStep++;
      if (loopStep > 4) {
        loopStep = 0;
        if (roundIndex < log.length - 1) {
          roundIndex++;
        } else {
          stopLoopAuto();
          loopStep = 4;
          $("#loopStatusText").textContent = "Finished full V0 → V5 autonomous evolution!";
          renderLearning();
          return;
        }
      }
      renderLearning();
    };
    loopTimer = setInterval(tick, Number($("#loopSpeed")?.value || 1400));
  }

  function _verdictForRound(r) {
    const scores = r.plays.map((p) => p.words_solved);
    const low = scores.some((s) => s < 5);
    const high = scores.some((s) => s > 6);
    if (!low && !high) return ["On target (all 5–6)", "good"];
    if (low && high) return ["Mixed (some hard, some easy)", "warn"];
    if (low) return ["Too difficult", "bad"];
    return ["Too easy", "warn"];
  }

  function _fmtVal(v) {
    if (v && typeof v === "object" && !Array.isArray(v)) {
      return Object.entries(v).map(([k, val]) => `${k.replace("_fan", "").replace("_", " ")}:${typeof val === "number" ? (Number.isInteger(val) ? val : val.toFixed(2)) : val}`).join(" · ");
    }
    if (typeof v === "number") return Number.isInteger(v) ? String(v) : v.toFixed(3);
    if (Array.isArray(v)) return `${v.length} items`;
    return String(v ?? "—");
  }

  function renderLearning() {
    const log = runData?.improvement_log || [];
    if (!log.length) {
      $("#roundsRow").innerHTML = '<div class="panel pad muted">No training rounds logged in this run.</div>';
      return;
    }
    roundIndex = Math.min(roundIndex, log.length - 1);
    const r = log[roundIndex];
    const nextR = log[roundIndex + 1] || null;
    const sb = r.creator_state_before;
    const sa = r.creator_state_after;
    const isDown = sa.clue_difficulty_target < sb.clue_difficulty_target;

    // Header proof badges
    const hash = r.player_prompt_sha256 || "";
    if ($("#learningHashPill")) $("#learningHashPill").textContent = hash ? `Player locked · ${hash.slice(0, 10)}…` : "Player locked";
    if ($("#loopStatusText") && !loopPlaying) {
      $("#loopStatusText").textContent = `Viewing Round ${r.round_num}/5 (${r.news_date}) · V${r.creator_version_before} → V${r.creator_version_after} · ${r.duration_s ? `${r.duration_s.toFixed(0)}s` : "auto"}`;
    }

    // Animated 5-node feedback loop highlight
    $$("#loopNodes .lnode").forEach((node, i) => {
      node.classList.toggle("active", i === loopStep);
      node.classList.toggle("done", i < loopStep);
      node.onclick = () => { stopLoopAuto(); loopStep = i; renderLearning(); };
    });

    // R1-R5 selector tiles
    const rr = $("#roundsRow");
    rr.replaceChildren();
    log.forEach((item, i) => {
      const down = item.creator_state_after.clue_difficulty_target < item.creator_state_before.clue_difficulty_target;
      const b = el("button", `round-button ${i === roundIndex ? "active" : ""}`);
      b.type = "button";
      b.append(
        el("span", "", `R${item.round_num} · ${item.news_date.slice(5)}`),
        el("strong", "", `V${item.creator_version_before} → V${item.creator_version_after}`),
        el("span", "", `Loss ${item.total_loss} · ${item.personas_in_band}/3 in band`)
      );
      if (down) b.append(el("span", "rev-tag", "↓ Reversal"));
      b.onclick = () => { stopLoopAuto(); roundIndex = i; loopStep = 3; renderLearning(); };
      rr.append(b);
    });

    // Column 1: Real round crossword mini grid!
    const roundLabel = `round_${r.round_num}`;
    const roundEntry = (runData?.puzzles || []).find((x) => x.label === roundLabel && x.submission);
    $("#loopPuzzleLabel").textContent = `Round ${r.round_num} · ${r.news_date}`;
    $("#loopPuzzleMeta").textContent = `${r.craft_metrics?.crossings_count ?? 7} crossings`;
    if (roundEntry) {
      const pObj = { grid: getGridRows(roundEntry.submission), words: roundEntry.submission.words || [] };
      renderGrid("#loopMiniBoard", pObj, { solution: true });
      $("#loopOpenArena").disabled = false;
      $("#loopOpenCreator").disabled = false;
      const jumpToRound = (dest) => {
        const idx = puzzlesList().findIndex((p) => !p.isDaily && p.label === roundLabel);
        if (idx >= 0) { pIndex = idx; stopLoopAuto(); stopReplay(); step = 0; creatorWord = 0; renderSelects(); choosePage(dest); }
      };
      $("#loopOpenArena").onclick = () => jumpToRound("arena");
      $("#loopOpenCreator").onclick = () => jumpToRound("creator");
    } else {
      $("#loopMiniBoard").innerHTML = '<div class="empty" style="grid-column:1/-1;color:#fff">Grid unavailable</div>';
      $("#loopOpenArena").disabled = true;
      $("#loopOpenCreator").disabled = true;
    }
    const cm = r.craft_metrics || {};
    $("#loopCraftStats").innerHTML = [
      `Headline-vis: ${cm.headline_visible_count ?? "—"}/8`,
      `Specificity: ${(cm.news_specificity_avg ?? 0).toFixed(2)}`,
      `Generic: ${(cm.generic_answer_warnings || []).length}`,
    ].map((txt) => `<span class="pill">${esc(txt)}</span>`).join("");

    // Column 2: Persona scores + verdict + feedback received by Creator
    $("#roundLabel").textContent = `Round ${r.round_num} · ${r.news_date}`;
    const [verdictText, verdictCls] = _verdictForRound(r);
    $("#roundVerdictPill").textContent = verdictText;
    $("#roundVerdictPill").className = `pill ${verdictCls}`;
    const sc = $("#roundScores");
    sc.replaceChildren();
    PERSONAS.forEach((pr) => {
      const play = r.plays.find((x) => x.persona === pr.id);
      const val = play ? play.words_solved : 0;
      const row = el("div", "score-row");
      const bar = el("div", "score-bar");
      const fill = el("i", val >= 5 && val <= 6 ? "good" : "");
      fill.style.width = `${(val / 8) * 100}%`;
      bar.append(fill);
      row.append(el("span", "", pr.short), bar, el("strong", "", `${val}/8${play?.gave_up ? "*" : ""}`));
      sc.append(row);
    });
    const upd = r.strategy_update || {};
    $("#roundReason").textContent = upd.evidence_summary || "No evidence summary recorded.";
    $("#roundFailureChips").innerHTML = (upd.failure_patterns || []).map((fp) => `<span class="fail-chip">${esc(fp)}</span>`).join("");
    $("#roundUncertainty").textContent = [
      upd.uncertainty_note ? `Uncertainty: ${upd.uncertainty_note}` : "",
      upd.rejection_reason ? `Guardrail rejected: ${upd.rejection_reason}` : "",
    ].filter(Boolean).join(" · ");

    // Column 3: Before -> After parameters
    $("#difficultyDelta").innerHTML = `
      <div class="value"><small>Difficulty before (V${r.creator_version_before})</small><strong>${sb.clue_difficulty_target.toFixed(3)}</strong></div>
      <span style="font-size:22px;color:${isDown ? "var(--ochre)" : "var(--green)"}">→</span>
      <div class="value"><small>After (V${r.creator_version_after})</small><strong>${sa.clue_difficulty_target.toFixed(3)}</strong></div>`;
    const fill = $("#difficultyFill");
    fill.className = isDown ? "down" : "good";
    fill.style.width = `${sa.clue_difficulty_target * 100}%`;
    const delta = sa.clue_difficulty_target - sb.clue_difficulty_target;
    $("#learningNote").textContent = `${isDown ? "↓ Easier" : "↑ Harder"} (${delta >= 0 ? "+" : ""}${delta.toFixed(3)}) · Expected effect: ${upd.expected_effect || "—"}`;

    $("#paramCompareList").innerHTML = [
      ["Headline visibility", `${sb.headline_solvable_ratio.toFixed(3)} → ${sa.headline_solvable_ratio.toFixed(3)}`],
      ["Familiarity bias", `${sb.familiarity_bias.toFixed(3)} → ${sa.familiarity_bias.toFixed(3)}`],
      ["Topic quotas", ["sports", "entertainment", "current_affairs", "other"].map((t) => `${t[0].toUpperCase()}:${sb.topic_quotas[t]}→${sa.topic_quotas[t]}`).join(" · ")],
      ["Persona bias", Object.entries(sa.persona_difficulty_bias || {}).map(([k, v]) => `${k.replace("_fan", "")}: ${v >= 0 ? "+" : ""}${Number(v).toFixed(2)}`).join(" · ")],
    ].map(([k, v]) => `<div class="diff-row"><strong>${esc(k)}</strong><code>${esc(v)}</code></div>`).join("");

    // Exact applied changes audit list
    const changes = upd.applied_changes || [];
    $("#appliedChangesList").innerHTML = changes.length
      ? changes.map((c) => {
          const downC = typeof c.before === "number" && typeof c.after === "number" && c.after < c.before;
          return `<div class="change-card ${downC ? "down" : ""}">
            <div class="chg-head"><span><code>${esc(c.field)}</code></span><span>${esc(_fmtVal(c.before))} → <strong>${esc(_fmtVal(c.after))}</strong></span></div>
            <div class="small muted">${esc(c.rationale || "")}</div>
          </div>`;
        }).join("")
      : '<div class="muted small">No numeric changes applied in this round.</div>';

    // Causal Effect on Next Puzzle!
    if (nextR) {
      const hvB = r.craft_metrics?.headline_visible_count ?? 0;
      const hvA = nextR.craft_metrics?.headline_visible_count ?? 0;
      const spB = r.craft_metrics?.news_specificity_avg ?? 0;
      const spA = nextR.craft_metrics?.news_specificity_avg ?? 0;
      const scoresA = nextR.plays.map((p) => `${p.words_solved}/8`).join(" · ");
      $("#nextRoundImpact").innerHTML = `
        <div class="impact-grid">
          <div class="impact-box"><small>Next puzzle date</small><strong>R${nextR.round_num} (${esc(nextR.news_date.slice(5))})</strong></div>
          <div class="impact-box"><small>Strategy used</small><strong>V${nextR.creator_version_before} (diff ${nextR.creator_state_before.clue_difficulty_target.toFixed(3)})</strong></div>
          <div class="impact-box"><small>Headline-visible words</small><strong>${hvB}/8 → ${hvA}/8</strong></div>
          <div class="impact-box"><small>News specificity</small><strong>${spB.toFixed(2)} → ${spA.toFixed(2)}</strong></div>
          <div class="impact-box"><small>Next round scores</small><strong>${scoresA}</strong></div>
          <div class="impact-box"><small>Loss change</small><strong>${r.total_loss} → ${nextR.total_loss}</strong></div>
        </div>
        <div class="note">V${r.creator_version_after} was loaded automatically to build Round ${nextR.round_num} (${esc(nextR.news_date)}) with zero manual edits. Remember: daily news topics vary, so held-out V0 vs V5 on identical unseen dates (Evidence tab) is the unbiased test.</div>`;
    } else if (runData?.ablation) {
      const ab = runData.ablation;
      $("#nextRoundImpact").innerHTML = `
        <div class="impact-grid">
          <div class="impact-box"><small>Final frozen state</small><strong>V${r.creator_version_after} (${sa.clue_difficulty_target.toFixed(3)})</strong></div>
          <div class="impact-box"><small>Unseen V0 → V5 loss</small><strong>${ab.mean_loss_v0.toFixed(2)} → ${ab.mean_loss_v5.toFixed(2)}</strong></div>
          <div class="impact-box"><small>Target band [5–6]</small><strong>${ab.in_band_v0} → ${ab.in_band_v5}/${ab.total_persona_slots}</strong></div>
          <div class="impact-box"><small>Day record</small><strong>${esc(ab.win_tie_loss_days || "—")}</strong></div>
        </div>
        <div class="note">Training finished at V${r.creator_version_after}. Creator was then <strong>frozen</strong> (zero learning) and tested head-to-head against V0 on ${ab.paired.length} unseen dates. <button class="btn primary" style="margin-left:6px;padding:4px 9px;font-size:11px" type="button" onclick="document.querySelector('[data-page=proof]').click()">Open Evidence →</button></div>`;
    } else {
      $("#nextRoundImpact").innerHTML = '<div class="muted small">Final training round reached.</div>';
    }

    // Active clue rules & avoided patterns directly visible
    $("#activeRulesVer").textContent = `Creator V${sa.version} (after Round ${r.round_num})`;
    $("#learningRulesGrid").innerHTML = `
      <div>
        <div class="field-label">Active clue style rules (${(sa.clue_style_rules || []).length})</div>
        ${(sa.clue_style_rules || []).map((x) => `<div class="mini-rule">${esc(x)}</div>`).join("") || '<div class="small muted">None yet</div>'}
      </div>
      <div>
        <div class="field-label">Avoided failure patterns (${(sa.avoid_patterns || []).length})</div>
        ${(sa.avoid_patterns || []).map((x) => `<div class="mini-rule avoid">${esc(x)}</div>`).join("") || '<div class="small muted">None yet</div>'}
      </div>`;

    // Interactive Clickable Difficulty SVG
    const vals = [log[0].creator_state_before.clue_difficulty_target, ...log.map((x) => x.creator_state_after.clue_difficulty_target)];
    const minV = Math.min(0.45, ...vals) - 0.03;
    const maxV = Math.max(0.75, ...vals) + 0.03;
    const span = maxV - minV;
    const xs = vals.map((_, i) => 88 + (i * 482) / Math.max(1, vals.length - 1));
    const ys = vals.map((v) => 190 - ((v - minV) / span) * 145);
    const ticks = [0, 0.33, 0.66, 1].map((t) => minV + t * span);
    let svg = `<svg viewBox="0 0 620 225" class="chart" role="img" aria-label="Creator difficulty trajectory">`;
    ticks.forEach((v) => {
      const y = 190 - ((v - minV) / span) * 145;
      svg += `<line x1="62" y1="${y}" x2="588" y2="${y}" stroke="var(--line)" stroke-dasharray="4 3"/><text x="52" y="${y + 4}" font-size="10.5" fill="var(--muted)" text-anchor="end">${v.toFixed(2)}</text>`;
    });
    svg += `<path d="M ${xs.map((x, i) => `${x} ${ys[i]}`).join(" L ")}" fill="none" stroke="#79a360" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;
    vals.forEach((v, i) => {
      const active = i === roundIndex + 1;
      const downDot = i > 0 && v < vals[i - 1];
      svg += `<circle data-dot="${i}" cx="${xs[i]}" cy="${ys[i]}" r="${active ? 8 : 5.5}" fill="${active ? "#225840" : (downDot ? "#aa7932" : "#9fc27c")}" stroke="var(--surface)" stroke-width="2"><title>V${i}: ${v.toFixed(3)}</title></circle>
              <text x="${xs[i]}" y="${ys[i] - 13}" text-anchor="middle" fill="var(--ink)" font-size="11" font-weight="${active ? "700" : "500"}">${v.toFixed(3)}</text>
              <text x="${xs[i]}" y="213" text-anchor="middle" fill="var(--muted)" font-size="11">V${i}</text>`;
    });
    svg += `</svg>`;
    $("#learningChart").innerHTML = svg;
    $$("#learningChart [data-dot]").forEach((dot) => {
      dot.onclick = () => { stopLoopAuto(); roundIndex = Math.max(0, Number(dot.getAttribute("data-dot")) - 1); loopStep = 3; renderLearning(); };
    });

    // Interactive Clickable Total Loss SVG
    const maxL = Math.max(6, ...log.map((x) => x.total_loss));
    const lxs = log.map((_, i) => 88 + (i * 482) / Math.max(1, log.length - 1));
    const lys = log.map((x) => 190 - (x.total_loss / maxL) * 145);
    let lsvg = `<svg viewBox="0 0 620 225" class="chart" role="img" aria-label="Total loss per training round">`;
    [0, 2, 4, maxL].forEach((v) => {
      const y = 190 - (v / maxL) * 145;
      lsvg += `<line x1="62" y1="${y}" x2="588" y2="${y}" stroke="var(--line)" stroke-dasharray="4 3"/><text x="52" y="${y + 4}" font-size="10.5" fill="var(--muted)" text-anchor="end">${v}</text>`;
    });
    lsvg += `<path d="M ${lxs.map((x, i) => `${x} ${lys[i]}`).join(" L ")}" fill="none" stroke="#486b8a" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;
    log.forEach((item, i) => {
      const active = i === roundIndex;
      lsvg += `<circle data-ldot="${i}" cx="${lxs[i]}" cy="${lys[i]}" r="${active ? 8 : 5.5}" fill="${active ? "#225840" : "#486b8a"}" stroke="var(--surface)" stroke-width="2"><title>Round ${item.round_num}: loss ${item.total_loss}</title></circle>
               <text x="${lxs[i]}" y="${lys[i] - 13}" text-anchor="middle" fill="var(--ink)" font-size="11" font-weight="${active ? "700" : "500"}">${item.total_loss}</text>
               <text x="${lxs[i]}" y="213" text-anchor="middle" fill="var(--muted)" font-size="11">R${item.round_num}</text>`;
    });
    lsvg += `</svg>`;
    $("#learningLossChart").innerHTML = lsvg;
    $$("#learningLossChart [data-ldot]").forEach((dot) => {
      dot.onclick = () => { stopLoopAuto(); roundIndex = Number(dot.getAttribute("data-ldot")); loopStep = 2; renderLearning(); };
    });
  }

  // ---------- 4B. TECHNOLOGY & ALGORITHM EXPLORER ----------
  function renderTech() {
    // Real empirical Phase 1 benchmark from docs/FEASIBILITY_REPORT.md (30 random trials each)
    const benches = [
      { label: "Fixed-8 subset", pct: 0.0, ok: "0/30", ms: "33ms", chosen: false },
      { label: "Center-row DFS", pct: 10.0, ok: "3/30", ms: "502ms", chosen: false },
      { label: "Beam search (w=12)", pct: 13.3, ok: "4/30", ms: "253ms", chosen: false },
      { label: "Random greedy", pct: 86.7, ok: "26/30", ms: "241ms", chosen: false },
      { label: "Joint DFS (free/edge)", pct: 96.7, ok: "29/30", ms: "158ms", chosen: true },
    ];
    let svg = `<svg viewBox="0 0 740 230" class="chart" role="img" aria-label="Crossword solver feasibility benchmark">`;
    benches.forEach((b, i) => {
      const y = 20 + i * 40;
      const w = Math.max(4, (b.pct / 100) * 320);
      svg += `<text x="165" y="${y + 18}" text-anchor="end" font-size="12.5" font-weight="${b.chosen ? "700" : "500"}" fill="var(--ink)">${b.label}</text>
              <rect x="180" y="${y + 4}" width="320" height="22" rx="6" fill="var(--surface2)"/>
              <rect x="180" y="${y + 4}" width="${w}" height="22" rx="6" fill="${b.chosen ? "#225840" : "#9bb0a2"}"/>
              <text x="512" y="${y + 19}" font-size="12" font-weight="${b.chosen ? "700" : "500"}" fill="${b.chosen ? "var(--green)" : "var(--muted)"}">${b.ok} (${b.pct.toFixed(1)}%) · p50 ${b.ms}</text>`;
    });
    svg += `</svg>`;
    $("#gridBenchChart").innerHTML = svg;

    const cards = [
      {
        tag: "LLM Model",
        title: "gemini-3.5-flash",
        summary: "Fast structured JSON via header auth + thinkingBudget: 0.",
        why: "Reliable schema adherence, low latency, free-tier accessibility, and direct httpx REST adapter with Retry-After + empty-candidate recovery.",
        rejected: "gemini-2.5-flash (404 deprecated on new keys), fine-tuning (impossible with only 5 training rounds), heavy SDK wrappers.",
        evidence: "Verified live across official-v2 training (6m33s), held-out repeated eval (11m43s), and live daily generation (66.9s, 0 retries).",
      },
      {
        tag: "News Grounding",
        title: "Guardian Open Platform",
        summary: "Strict UTC publication dates + verbatim quote verification.",
        why: "Original use-date=published prevents stale/updated articles; full bodies allow persona-gated access and deterministic anti-hallucination quote matching.",
        rejected: "Scraping paywalled sites, RSS feeds (no historical date archive), unverified search snippets.",
        evidence: "18 real UTC dates fetched (576 verified articles); honest insufficient_news gate caught early-UTC 2027-01-01 (only 5 articles).",
      },
      {
        tag: "Crossword Engine",
        title: "Joint Selection + DFS",
        summary: "Free/edge-biased multi-restart search with letter indexing.",
        why: "Selecting 8 words first fails 100% of the time on tight 9×9 grids. Joint DFS with edge anchors solves 29/30 (96.7%) in 158ms median — zero stray 2+ letter runs.",
        rejected: "LLM letter placement (hallucinates coordinates), fixed-8 backtrack (0/30), OR-Tools CP-SAT (unnecessary heavy dependency).",
        evidence: "100% pass rate on unmodified official check_puzzle.py across official-v2, supplementary, and daily puzzles.",
      },
      {
        tag: "Learning Algorithm",
        title: "Feedback-Driven Calibration",
        summary: "Damped bidirectional online control + bounded LLM reflection.",
        why: "With only 5 rounds, RL/fine-tuning overfits or diverges. Damped updates move parameters smoothly up AND down (Round 4 reversal 0.648 → 0.608) with zero saturation wall.",
        rejected: "RL / policy gradient (sample-inefficient for n=5), uncontrolled prompt rewriting (loses auditability), unidirectional rules (hits ceiling).",
        evidence: "Mean unseen loss dropped 3.33 → 1.83 (−45.0%); target-band hits doubled 4/18 → 9/18.",
      },
      {
        tag: "Player Isolation",
        title: "DTO Firewall + SHA-256 Lock",
        summary: "PublicPuzzle hides answers; PersonaNewsView strips off-topic bodies.",
        why: "Prompt rules alone cannot guarantee zero leakage. Separate Pydantic schemas enforce strict information isolation structurally, and SHA-256 hashing proves Player never changed.",
        rejected: "Sharing full puzzle JSON with prompt instruction 'don't peek', letting Player access Creator memory or past rounds.",
        evidence: "5 isolation tests in tests/test_player_isolation.py + constant hash 661c4e0ebbf5… across every training & eval round.",
      },
      {
        tag: "Validation & Runtime",
        title: "Plain Python + Pydantic v2",
        summary: "Unmodified official check_puzzle.py + zero-framework runtime.",
        why: "Exactly 2 runtime agents (Creator + fixed Player). Deterministic modules handle news, grids, scoring, and updates cleanly with zero LangGraph overhead.",
        rejected: "Multi-agent frameworks for deterministic tasks, custom relaxed validators.",
        evidence: "36/36 pytest passing, ruff clean, live Verify All 4 Puzzles running unmodified check_puzzle.py on Vercel.",
      },
    ];
    $("#techGrid").innerHTML = cards.map((c, idx) => `
      <details class="tech-card" ${idx < 2 ? "open" : ""}>
        <summary>
          <div class="tech-card-head"><h3>${esc(c.title)}</h3><span class="pill good">${esc(c.tag)}</span></div>
          <p class="small muted" style="margin:0">${esc(c.summary)}</p>
        </summary>
        <div class="tech-body">
          <div><strong>Why chosen:</strong> ${esc(c.why)}</div>
          <div><strong>Alternatives rejected:</strong> ${esc(c.rejected)}</div>
          <div><strong>Evidence:</strong> ${esc(c.evidence)}</div>
        </div>
      </details>`).join("");
  }

  // ---------- 5. EVIDENCE (ANALYTICS) ----------
  function renderProof() {
    const ab = runData?.ablation;
    if (!ab) {
      $("#proofStats").innerHTML = '<div class="stat"><div class="label">No ablation</div><div class="val">—</div><div class="foot">Select official-v2</div></div>';
      $("#proofChart").innerHTML = '<div class="empty">No held-out evaluation stored.</div>';
      $("#personaBandChart").innerHTML = "";
      $("#proofTableWrap").innerHTML = "";
      return;
    }
    const pct = ab.pct_loss_improvement != null ? Math.round(ab.pct_loss_improvement) : 0;
    $("#proofCaveat").textContent = `n=${ab.paired.length} unseen dates · ${ab.repeats || 1}× passes`;
    $("#proofStats").innerHTML = `
      <div class="stat"><div class="label">Mean loss</div><div class="val">${ab.mean_loss_v0.toFixed(2)} → <strong>${ab.mean_loss_v5.toFixed(2)}</strong></div><div class="foot">${pct}% reduction, lower is better</div></div>
      <div class="stat"><div class="label">Within target [5–6]</div><div class="val">${ab.in_band_v0} → <strong>${ab.in_band_v5}</strong></div><div class="foot">Out of ${ab.total_persona_slots} persona-pass results</div></div>
      <div class="stat"><div class="label">Paired date record</div><div class="val"><strong>${esc(ab.win_tie_loss_days || "—")}</strong></div><div class="foot">Specificity ${(ab.v0_specificity_avg ?? 0).toFixed(2)} → ${(ab.v5_specificity_avg ?? 0).toFixed(2)}</div></div>`;

    // V0 vs V5 Bar Chart
    const maxL = Math.max(6, ...ab.paired.map((p) => Math.max(p.v0_mean_loss ?? p.v0_total_loss, p.v5_mean_loss ?? p.v5_total_loss)));
    let s = `<svg viewBox="0 0 500 255" class="chart" role="img" aria-label="Baseline versus learned mean loss">
      <rect x="52" y="10" width="12" height="12" rx="2" fill="#afbbb7"/><text x="70" y="20" font-size="11" fill="var(--muted)">Baseline V0</text>
      <rect x="160" y="10" width="12" height="12" rx="2" fill="#79a360"/><text x="178" y="20" font-size="11" fill="var(--muted)">Learned V5 (lower = better)</text>`;
    [0, 2, 4, maxL].forEach((n) => {
      const y = 218 - (n / maxL) * 165;
      s += `<line x1="44" y1="${y}" x2="480" y2="${y}" stroke="var(--line)" stroke-dasharray="3 3"/><text x="34" y="${y + 4}" text-anchor="end" fill="var(--muted)" font-size="10.5">${n}</text>`;
    });
    const stepX = 410 / ab.paired.length;
    ab.paired.forEach((p, i) => {
      const cx = 60 + stepX * i + stepX / 2;
      const v0 = p.v0_mean_loss ?? p.v0_total_loss;
      const v5 = p.v5_mean_loss ?? p.v5_total_loss;
      [[v0, "#afbbb7", -36], [v5, "#79a360", 4]].forEach(([val, col, dx]) => {
        const h = (val / maxL) * 165;
        s += `<rect x="${cx + dx}" y="${218 - h}" width="32" height="${h}" fill="${col}" rx="4"><title>${p.puzzle_id}: ${val.toFixed(2)}</title></rect>
              <text x="${cx + dx + 16}" y="${211 - h}" text-anchor="middle" font-size="11.5" fill="var(--ink)">${val.toFixed(1)}</text>`;
      });
      s += `<text x="${cx}" y="240" text-anchor="middle" font-size="11.5" fill="var(--muted)">${esc(p.news_date.slice(5))}</text>`;
    });
    s += `</svg>`;
    $("#proofChart").innerHTML = s;

    // Persona Scores vs [5, 6] Target Band Chart (label safely in right margin!)
    const yS = (v) => 218 - (v / 8) * 165;
    const pers = [
      { id: "sports_fan", name: "Sports", color: "#4e8a5e" },
      { id: "entertainment_fan", name: "Ent.", color: "#c99646" },
      { id: "current_affairs_fan", name: "Curr. Aff.", color: "#4f7fa3" },
    ];
    const stepP = 370 / ab.paired.length;
    let ps = `<svg viewBox="0 0 510 255" class="chart" role="img" aria-label="Persona scores versus target band">
      <rect x="44" y="${yS(6)}" width="376" height="${yS(5) - yS(6)}" fill="var(--accent2)" opacity=".92"/>
      <line x1="44" y1="${yS(6)}" x2="420" y2="${yS(6)}" stroke="#79a360" stroke-dasharray="3 3"/>
      <line x1="44" y1="${yS(5)}" x2="420" y2="${yS(5)}" stroke="#79a360" stroke-dasharray="3 3"/>
      <text x="427" y="${yS(5.5) + 4}" font-size="10.5" font-weight="650" fill="var(--green)">Target [5–6]</text>`;
    [0, 2, 4, 5, 6, 8].forEach((n) => { ps += `<text x="34" y="${yS(n) + 4}" text-anchor="end" fill="var(--muted)" font-size="10.5">${n}</text>`; });
    pers.forEach((pr, idx) => { ps += `<rect x="${44 + idx * 82}" y="10" width="11" height="11" rx="2" fill="${pr.color}"/><text x="${59 + idx * 82}" y="20" font-size="11" fill="var(--muted)">${pr.name}</text>`; });
    ab.paired.forEach((p, i) => {
      const cx = 50 + stepP * i + stepP / 2;
      pers.forEach((pr, j) => {
        const val = p.v5_scores[pr.id];
        const h = (val / 8) * 165;
        ps += `<rect x="${cx - 32 + j * 22}" y="${yS(val)}" width="18" height="${h}" fill="${pr.color}" rx="3"><title>${p.puzzle_id} · ${pr.name}: ${val}/8</title></rect>`;
      });
      ps += `<text x="${cx}" y="240" text-anchor="middle" font-size="11.5" fill="var(--muted)">${esc(p.puzzle_id)}</text>`;
    });
    ps += `</svg>`;
    $("#personaBandChart").innerHTML = ps;

    $("#proofTableWrap").innerHTML = `<table><thead><tr>
      <th>Date</th><th>Puzzle</th><th>V0 (<span class="no-upper">μ±σ</span>)</th><th>V5 (<span class="no-upper">μ±σ</span>)</th><th>Generic</th><th>Outcome</th>
    </tr></thead><tbody>` + ab.paired.map((p) => {
      const l0 = p.v0_mean_loss ?? p.v0_total_loss;
      const l5 = p.v5_mean_loss ?? p.v5_total_loss;
      const pill = l5 < l0 ? '<span class="pill good">Improved</span>' : (l5 === l0 ? '<span class="pill">Tie</span>' : '<span class="pill warn">Regressed</span>');
      return `<tr><td>${esc(p.news_date)}</td><td><code>${esc(p.puzzle_id)}</code></td><td>${l0.toFixed(2)} ± ${(p.v0_std_loss ?? 0).toFixed(2)}</td><td><strong>${l5.toFixed(2)} ± ${(p.v5_std_loss ?? 0).toFixed(2)}</strong></td><td>${p.v0_generic_warnings ?? 0} → ${p.v5_generic_warnings ?? 0}</td><td>${pill}</td></tr>`;
    }).join("") + `</tbody></table>`;

    // Persona-by-persona breakdown (V0 -> V5 across held-out dates)
    const pGrid = $("#personaBreakdownGrid");
    if (pGrid) {
      pGrid.innerHTML = PERSONAS.map((pr) => {
        const v0s = ab.paired.map((p) => p.v0_scores[pr.id]);
        const v5s = ab.paired.map((p) => p.v5_scores[pr.id]);
        const avg = (arr) => (arr.reduce((a, b) => a + b, 0) / Math.max(1, arr.length)).toFixed(2);
        const inB = (arr) => arr.filter((x) => x >= 5 && x <= 6).length;
        return `<div class="pbreak-card">
          <h3>${esc(pr.name)}</h3>
          <div class="small muted">Miss limit: ${pr.limit}</div>
          <div class="diff-row" style="margin-top:8px"><span>Avg solved</span><strong>${avg(v0s)} → ${avg(v5s)} / 8</strong></div>
          <div class="diff-row"><span>Pass-1 in [5–6]</span><strong>${inB(v0s)}/3 → ${inB(v5s)}/3</strong></div>
          <div class="small muted">V5 scores: ${v5s.join(" · ")}</div>
        </div>`;
      }).join("");
    }
    renderDownloadCards();
  }

  function renderDownloadCards() {
    const grid = $("#downloadGrid");
    if (!grid) return;
    const files = [
      ["final-1.json", "Official final 1 (2026-12-14)", "json"],
      ["final-2.json", "Official final 2 (2026-12-15)", "json"],
      ["final-3.json", "Official final 3 — day before (2026-12-31)", "json"],
      ["final-3_unseen_2026-12-16.json", "Archived ablation F3 (2026-12-16)", "json"],
      ["improvement_log.json", "Full 5-round machine log", "json"],
      ["improvement_log.md", "Readable 5-round summary", "text"],
      ["ablation_v0_vs_v5.json", "Repeated V0 vs V5 stats", "json"],
      ["validation_report.md", "Official checker output", "text"],
      ["technical_report.pdf", "1-page technical report", "pdf"],
    ];
    grid.innerHTML = files.map(([name, desc, kind]) => `
      <div class="dl-card">
        <strong>${esc(name)}</strong>
        <span class="small muted">${esc(desc)}</span>
        <div class="actions" style="margin-top:auto">
          ${kind === "pdf"
            ? `<a class="btn" href="/api/download/${encodeURIComponent(name)}?inline=1" target="_blank" rel="noopener">Open PDF</a>`
            : `<button class="btn" type="button" data-preview-file="${esc(name)}">Inspect</button>`}
          <a class="btn primary" href="/api/download/${encodeURIComponent(name)}" download>↓ Download</a>
        </div>
      </div>`).join("");
    $$("[data-preview-file]").forEach((btn) => {
      btn.onclick = async () => {
        const name = btn.dataset.previewFile;
        $("#previewTitle").textContent = name;
        $("#previewDownloadLink").href = `/api/download/${encodeURIComponent(name)}`;
        $("#previewBody").textContent = "Loading…";
        $("#previewModal").classList.add("open");
        try {
          const res = await fetch(`/api/download/${encodeURIComponent(name)}?inline=1`);
          const txt = await res.text();
          $("#previewBody").textContent = txt.length > 22000 ? `${txt.slice(0, 22000)}\n\n… (truncated preview — click Download for full file)` : txt;
        } catch (e) {
          $("#previewBody").textContent = `Error: ${e.message}`;
        }
      };
    });
  }

  function renderValidatorCards(checking) {
    const names = [
      ["final-1", "2026-12-14 · Official F1"],
      ["final-2", "2026-12-15 · Official F2"],
      ["final-3", "2026-12-31 · Official F3 (day before)"],
      ["final-3_unseen_2026-12-16", "2026-12-16 · Archived ablation F3"],
    ];
    $("#validatorGrid").innerHTML = names.map(([id, desc]) => `
      <div class="val-card">
        <div class="val-head"><code>${esc(id)}.json</code><span class="pill ${checking ? "" : "good"}" id="valbadge-${id}">${checking ? "Checking…" : "Saved PASS"}</span></div>
        <div class="small muted">${esc(desc)}</div>
      </div>`).join("");
  }

  async function verifyAllSubmissions() {
    renderValidatorCards(true);
    let ok = 0;
    for (const id of ["final-1", "final-2", "final-3", "final-3_unseen_2026-12-16"]) {
      try {
        const res = await api("/api/validate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ submission_name: id }) });
        const b = $(`#valbadge-${id}`);
        b.textContent = res.ok ? "✓ PASS" : "✕ FAIL";
        b.className = `pill ${res.ok ? "good" : "bad"}`;
        if (res.ok) ok++;
      } catch {
        const b = $(`#valbadge-${id}`);
        b.textContent = "ERROR"; b.className = "pill bad";
      }
    }
    notify(`Official check_puzzle.py: ${ok}/4 passed`);
  }

  // ---------- 6. PLAY CROSSWORD ----------
  function gameWord() {
    const p = pz();
    return p?.words[game.word] || p?.words[0];
  }

  function gameSolvedCount() {
    const p = pz();
    if (!p) return 0;
    return p.words.filter((w) => positions(w).every(([r, c], i) => game.letters[key(r, c)] === w.answer[i])).length;
  }

  function _gameStorageKey(p) {
    return `cw_game_v1_${p?.puzzle_id || "none"}`;
  }

  function _saveGameLetters() {
    const p = pz();
    if (!p) return;
    try { localStorage.setItem(_gameStorageKey(p), JSON.stringify(game.letters)); } catch { /* ignore */ }
  }

  function resetGame(doRender = true) {
    const p = pz();
    let saved = {};
    if (!doRender && p) {
      try { saved = JSON.parse(localStorage.getItem(_gameStorageKey(p)) || "{}"); } catch { saved = {}; }
    } else if (doRender && p) {
      try { localStorage.removeItem(_gameStorageKey(p)); } catch { /* ignore */ }
    }
    game = { letters: saved || {}, word: 0, cell: p ? key(p.words[0].row - 1, p.words[0].col - 1) : null, checked: false, start: null, finished: false, reveals: 0, submittedScore: false };
    if (doRender) renderGame();
  }

  function selectCell(r, c) {
    const p = pz();
    const k = key(r, c);
    const choices = p.words.map((w, i) => ({ w, i })).filter((x) => positions(x.w).some(([a, b]) => a === r && b === c));
    if (!choices.length) return;
    if (game.cell === k && choices.length > 1) game.word = choices.find((x) => x.i !== game.word)?.i ?? choices[0].i;
    else if (!choices.some((x) => x.i === game.word)) game.word = choices[0].i;
    game.cell = k;
    renderGame();
    if (window.matchMedia("(pointer:coarse)").matches) $("#mobileInput").focus();
    else $("#gameBoard .selected")?.focus({ preventScroll: true });
  }

  function moveCell(dr, dc) {
    const p = pz();
    const [r, c] = game.cell.split(",").map(Number);
    let nr = r + dr, nc = c + dc;
    while (nr >= 0 && nr < 9 && nc >= 0 && nc < 9) {
      if (p.grid[nr][nc] !== "#") { selectCell(nr, nc); return; }
      nr += dr; nc += dc;
    }
  }

  function advance(dir) {
    const cells = positions(gameWord()).map(([r, c]) => key(r, c));
    const idx = cells.indexOf(game.cell);
    if (idx + dir >= 0 && idx + dir < cells.length) game.cell = cells[idx + dir];
  }

  function enterLetter(ch) {
    if (page !== "play" || !game.cell || game.finished) return;
    game.start ??= Date.now();
    game.letters[game.cell] = ch.toUpperCase();
    game.checked = false;
    _saveGameLetters();
    advance(1);
    renderGame();
    if (gameSolvedCount() === 8) {
      game.finished = true;
      notify("Crossword complete — 8/8!");
      submitDailyHumanScore(8);
      renderGame();
    }
  }

  async function submitDailyHumanScore(solved) {
    const p = pz();
    if (!p || !p.isDaily || game.submittedScore) return;
    game.submittedScore = true;
    const elapsed_s = game.start ? Math.floor((Date.now() - game.start) / 1000) : 0;
    try {
      const res = await api(`/api/daily/${encodeURIComponent(p.news_date)}/human-score`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ solved, elapsed_s, reveals: game.reveals || 0 }),
      });
      if (res.human_stats && dailyRecordsByDate[p.news_date]) {
        dailyRecordsByDate[p.news_date].human_stats = res.human_stats;
      }
    } catch { /* non-fatal */ }
  }

  function renderGame() {
    const p = pz();
    if (!p) return;
    if (!game.cell) resetGame(false);
    const w = gameWord();
    $("#gameTitle").textContent = `${p.label} · ${p.news_date}`;
    $("#gameActiveClue").innerHTML = `<b>${esc(w.id)}</b> ${esc(w.clue)} <span class="muted">(${w.answer.length} letters)</span>`;
    $("#gameProgress").textContent = `${gameSolvedCount()} / 8 solved`;
    renderGrid("#gameBoard", p, { letters: game.letters, word: w, selected: game.cell, checked: game.checked, click: selectCell });

    ["across", "down"].forEach((dir) => {
      const out = $(`#${dir}Clues`);
      out.replaceChildren();
      p.words.forEach((word, i) => {
        if (word.direction !== dir) return;
        const b = el("button", `clue-btn ${i === game.word ? "active" : ""}`);
        b.type = "button";
        b.append(el("b", "", word.id), el("span", "", word.clue), el("span", "len", `${word.answer.length}L`));
        b.onclick = () => { game.word = i; game.cell = key(word.row - 1, word.col - 1); renderGame(); };
        out.append(b);
      });
    });

    $("#gameFeedback").textContent = game.finished ? "✓ Completed — every answer is correct!" : (game.checked ? `${gameSolvedCount()} of 8 words correct.` : "");
    const cmp = $("#humanComparison");
    cmp.replaceChildren();
    const rows = [{ name: "You", score: gameSolvedCount() }, ...PERSONAS.map((pr) => ({ name: pr.name, score: p.plays?.find((x) => x.persona === pr.id)?.words_solved ?? null }))];
    if (p.human_stats && p.human_stats.plays > 0) {
      rows.push({ name: `Avg visitor (n=${p.human_stats.plays})`, score: p.human_stats.avg_solved });
    }
    rows.forEach((item) => {
      const r = el("div", "score-row");
      const bar = el("div", "score-bar no-band");
      const fill = el("i", "good");
      fill.style.width = `${((item.score ?? 0) / 8) * 100}%`;
      bar.append(fill);
      r.append(el("span", "", item.name), bar, el("strong", "", item.score == null ? "—" : `${Number(item.score) % 1 ? Number(item.score).toFixed(1) : item.score}/8`));
      cmp.append(r);
    });
  }

  // ---------- 7. LIVE STUDIO ----------
  function renderLiveDateChips() {
    $("#liveDateChips").innerHTML = cachedDates.map((d) => `<label class="date-chip"><input type="checkbox" value="${esc(d)}" />${esc(d)}</label>`).join("");
    $$("#liveDateChips input").forEach((inp) => { inp.onchange = () => { $("#liveSelectedCount").textContent = String($$("#liveDateChips input:checked").length); }; });
    autoSelectDates();
  }

  function autoSelectDates() {
    const want = Number($("#liveRoundsCount").value || 2);
    const inputs = $$("#liveDateChips input");
    inputs.forEach((inp, i) => { inp.checked = i >= inputs.length - want; });
    $("#liveSelectedCount").textContent = String($$("#liveDateChips input:checked").length);
  }

  async function livePost(endpoint, body, msg) {
    try {
      await api(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
      if (msg) notify(msg);
      pollLive();
    } catch (e) { notify(e.message); }
  }

  function stageIdx(st) {
    if (!st) return -1;
    if (st.includes("creator_building")) return 1;
    if (st.startsWith("player:")) return 2;
    if (st.includes("learning")) return 4;
    if (st === "completed") return 5;
    return 0;
  }

  async function pollLive() {
    try {
      const st = await api("/api/live/status");
      const active = ["running", "paused", "stopping"].includes(st.status);
      $("#liveNavDot").classList.toggle("on", active);
      $("#liveStatusPill").textContent = st.status.toUpperCase();
      $("#liveStatusPill").className = `pill ${st.status === "completed" ? "good" : (st.status === "error" ? "bad" : (st.status === "paused" ? "warn" : ""))}`;
      $("#sideMode").textContent = active ? "Live running…" : "Real Guardian data";
      $("#liveStartBtn").disabled = active || isVercelRuntime;
      $("#livePreset5Btn").disabled = active || isVercelRuntime;
      $("#livePauseBtn").disabled = st.status !== "running";
      $("#liveResumeBtn").disabled = st.status !== "paused";
      $("#liveStopBtn").disabled = !["running", "paused"].includes(st.status);

      const elapsed = st.started_at ? Math.max(0, Math.floor(((st.finished_at ? Date.parse(st.finished_at) : Date.now()) - Date.parse(st.started_at)) / 1000)) : 0;
      $("#liveElapsed").textContent = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;

      const si = stageIdx(st.current_stage);
      $("#liveStageTrack").innerHTML = ["News", "Create", "Play", "Score", "Learn"].map((nm, i) => `<div class="lstage ${i < si ? "done" : (i === si && active ? "active" : "")}">${nm}</div>`).join("");
      $("#liveTelemetry").innerHTML = [
        ["Round", `${st.current_round}/${st.total_rounds}`],
        ["Date", st.current_date || "—"],
        ["Calls", String(st.usage?.calls ?? 0)],
        ["Tokens in", Number(st.usage?.input_tokens ?? 0).toLocaleString()],
        ["Tokens out", Number(st.usage?.output_tokens ?? 0).toLocaleString()],
        ["Est. cost", `$${Number(st.usage?.est_cost_usd ?? 0).toFixed(4)}`],
      ].map(([l, v]) => `<div class="tel-box"><small>${l}</small><strong>${v}</strong></div>`).join("");

      const err = $("#liveErrorBox");
      if (st.error) { err.style.display = "block"; err.textContent = st.error; } else err.style.display = "none";

      if ((st.events || []).length) {
        const feed = $("#liveEventFeed");
        feed.replaceChildren();
        st.events.forEach((ev) => {
          const r = el("div", "event-row");
          r.append(el("time", "", ev.ts), el("span", "", `[${ev.kind}] ${ev.message}`));
          feed.append(r);
        });
        feed.scrollTop = feed.scrollHeight;
      }

      if ((st.rounds_completed || []).length) {
        $("#liveCompletedCards").innerHTML = st.rounds_completed.map((rn) => `
          <div class="panel pad" style="display:flex;justify-content:space-between;align-items:center">
            <strong>Round ${rn} saved</strong>
            <button class="btn primary" type="button" data-open-live="${esc(st.run_id)}">Replay in Arena →</button>
          </div>`).join("");
        $$("[data-open-live]").forEach((btn) => {
          btn.onclick = async () => {
            await refreshRuns();
            $("#globalRunSelect").value = btn.dataset.openLive;
            await loadRun(btn.dataset.openLive);
            choosePage("arena");
          };
        });
      }

      if (lastLiveStatus !== "completed" && st.status === "completed") {
        notify(`Live run ${st.run_id} finished!`);
        await refreshRuns();
      }
      lastLiveStatus = st.status;
      clearTimeout(livePoll);
      if (active) livePoll = setTimeout(pollLive, 1500);
    } catch { /* ignore */ }
  }

  async function refreshRuns() {
    const meta = await api("/api/runs");
    runs = meta.runs || [];
    cachedDates = meta.cached_dates || [];
    config = meta.config || {};
    const sel = $("#globalRunSelect");
    sel.innerHTML = runs.map((r) => `<option value="${esc(r.run_id)}">${esc(r.run_id)} (${r.kind})</option>`).join("");
  }

  // ---------- Daily Puzzle, Interactive Calendar & Archive ----------
  function saveSelectedDate(d) {
    selectedDate = d;
    try { localStorage.setItem("cw_selected_date", d); } catch { /* ignore */ }
    if ($("#globalDateLabel")) $("#globalDateLabel").textContent = d;
    if ($("#customDailyDate")) $("#customDailyDate").value = d;
  }

  function openCalendar() {
    const base = selectedDate || todayUtc || "2027-01-01";
    const [y, m] = base.split("-").map(Number);
    calViewYear = y;
    calViewMonth = m - 1;
    renderCalendar();
    $("#calModal").classList.add("open");
  }

  function renderCalendar() {
    const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    $("#calMonthLabel").textContent = `${months[calViewMonth]} ${calViewYear}`;
    const [ty, tm] = (todayUtc || "2027-01-01").split("-").map(Number);
    $("#calNextMonth").disabled = calViewYear > ty || (calViewYear === ty && calViewMonth >= tm - 1);

    const readySet = new Set(dailyArchive.map((a) => a.date));
    const newsSet = new Set([...cachedDates, ...dailyNewsDates]);
    const firstDow = new Date(Date.UTC(calViewYear, calViewMonth, 1)).getUTCDay();
    const daysInMonth = new Date(Date.UTC(calViewYear, calViewMonth + 1, 0)).getUTCDate();
    const gridEl = $("#calGrid");
    gridEl.replaceChildren();
    for (let i = 0; i < firstDow; i++) gridEl.append(el("span", "cal-day empty"));
    for (let day = 1; day <= daysInMonth; day++) {
      const ds = `${calViewYear}-${String(calViewMonth + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
      const isFuture = Boolean(todayUtc && ds > todayUtc);
      const isReady = readySet.has(ds);
      const hasNews = newsSet.has(ds);
      const btn = el("button", `cal-day${ds === selectedDate ? " selected" : ""}${ds === todayUtc ? " today" : ""}`, String(day));
      btn.type = "button";
      btn.disabled = isFuture;
      btn.setAttribute("aria-label", `${ds}${isFuture ? " (future date disabled)" : isReady ? " (puzzle ready)" : hasNews ? " (news cached)" : ""}`);
      if (isReady || hasNews) btn.append(el("i", `cd-dot ${isReady ? "ready" : "news"}`));
      if (!isFuture) {
        btn.onclick = () => {
          $("#calModal").classList.remove("open");
          selectCalendarDate(ds);
        };
      }
      gridEl.append(btn);
    }
    $("#calLatestBtn").disabled = !dailyArchive.length;
  }

  async function selectCalendarDate(dateStr) {
    if (!dateStr || (todayUtc && dateStr > todayUtc)) {
      notify("Future dates are disabled.");
      return;
    }
    saveSelectedDate(dateStr);
    // 1. Already in memory
    if (dailyRecordsByDate[dateStr]) {
      renderDailyBanner({ utc_date: todayUtc, available: dateStr === todayUtc, daily: dailyRecordsByDate[dateStr], has_keys: true });
      await openDailyPuzzle(dateStr, page === "overview" ? "overview" : page);
      return;
    }
    // 2. Try backend cache first ($0)
    try {
      const rec = await api(`/api/daily/${encodeURIComponent(dateStr)}`);
      dailyRecordsByDate[dateStr] = rec;
      renderDailyBanner({ utc_date: todayUtc, available: dateStr === todayUtc, daily: rec, has_keys: true });
      await openDailyPuzzle(dateStr, page === "overview" ? "overview" : page);
      notify(`Loaded cached puzzle for ${dateStr}`);
      return;
    } catch { /* not cached yet — auto-generate real puzzle below! */ }
    // 3. Auto-fetch real Guardian news -> generate crossword -> run 3 AI personas -> validate -> cache!
    await triggerDailyGenerate(dateStr);
  }

  function renderDailyBanner(todayInfo, statusOverride) {
    const utc = todayInfo?.utc_date || todayUtc || "UTC";
    const activeD = selectedDate || todayInfo?.daily?.date || todayInfo?.latest_daily_date || utc;
    $("#dailyUtcLabel").textContent = `Selected: ${activeD} · Today UTC: ${utc} · Frozen V5`;
    if ($("#globalDateLabel")) $("#globalDateLabel").textContent = activeD;
    const feed = $("#dailyGenFeed");
    const archRow = $("#dailyArchiveRow");

    if (dailyArchive.length) {
      archRow.style.display = "flex";
      archRow.innerHTML = `<span class="small muted">Saved daily archive:</span>` + dailyArchive.map((item) => {
        const sc = `${item.scores?.sports_fan ?? "-"}/${item.scores?.entertainment_fan ?? "-"}/${item.scores?.current_affairs_fan ?? "-"}`;
        return `<button class="archive-chip ${item.date === activeD ? "active" : ""}" type="button" data-open-daily="${esc(item.date)}">${esc(item.date)} · ${sc}</button>`;
      }).join("");
      $$("[data-open-daily]").forEach((btn) => {
        btn.onclick = () => selectCalendarDate(btn.dataset.openDaily);
      });
    } else {
      archRow.style.display = "none";
    }

    if (statusOverride?.generating) {
      const genDate = statusOverride.date || activeD;
      $("#dailyKicker").innerHTML = `<span class="daily-gen-spinner"></span>Generating live puzzle for ${esc(genDate)}`;
      $("#dailyHeadline").textContent = "Guardian + Gemini agents running…";
      $("#dailySub").textContent = "Single-flight cache locked — concurrent visitors share this exact run.";
      $("#dailyPlayBtn").disabled = true;
      $("#dailyWatchBtn").disabled = true;
      $("#dailyGenBtn").style.display = "none";
      feed.style.display = "grid";
      feed.innerHTML = (statusOverride.events || []).map((ev) => `<div class="event-row"><time>${esc(ev.ts)}</time><span>[${esc(ev.kind)}] ${esc(ev.message)}</span></div>`).join("") || `<div class="small muted">Starting…</div>`;
      return;
    }

    feed.style.display = "none";
    const selRec = dailyRecordsByDate[activeD];
    const rec = selRec || todayInfo?.daily || (todayInfo?.latest_daily_date ? dailyRecordsByDate[todayInfo.latest_daily_date] : null);
    if (selRec) {
      const d = selRec;
      const sc = d.submission.plays.map((p) => `${p.words_solved}/8`).join(" · ");
      $("#dailyKicker").textContent = `${d.date === utc ? "Today ready" : "Selected date ready"} · ${d.date} · check_puzzle.py ${d.validation?.ok ? "PASS" : "FAIL"}`;
      $("#dailyHeadline").textContent = `8 grounded news clues · AI scores: ${sc}`;
      $("#dailySub").textContent = `Loss ${d.total_loss} (${d.in_band}/3 in target 5–6) · Cached once for all visitors.`;
      $("#modeBadge").textContent = `Daily · ${d.date}`;
      $("#dailyPlayBtn").textContent = `Play ${d.date} →`;
      $("#dailyPlayBtn").disabled = false;
      $("#dailyWatchBtn").disabled = false;
      $("#dailyGenBtn").style.display = "none";
      $("#dailyPlayBtn").onclick = () => openDailyPuzzle(d.date, "play");
      $("#dailyWatchBtn").onclick = () => openDailyPuzzle(d.date, "arena");
    } else if (rec && statusOverride?.error) {
      const sc = rec.submission.plays.map((p) => `${p.words_solved}/8`).join(" · ");
      $("#dailyKicker").textContent = `Could not generate ${statusOverride.date || activeD} — latest ready is ${rec.date}`;
      $("#dailyHeadline").textContent = statusOverride.error.includes("missing required persona topics")
        ? `Not enough news published yet for ${statusOverride.date || activeD}`
        : `Real news/API check failed (no fake puzzle used)`;
      $("#dailySub").textContent = statusOverride.error;
      $("#modeBadge").textContent = `Daily · ${rec.date}`;
      $("#dailyPlayBtn").textContent = `Play ${rec.date} →`;
      $("#dailyPlayBtn").disabled = false;
      $("#dailyWatchBtn").disabled = false;
      $("#dailyPlayBtn").onclick = () => openDailyPuzzle(rec.date, "play");
      $("#dailyWatchBtn").onclick = () => openDailyPuzzle(rec.date, "arena");
      $("#dailyGenBtn").style.display = "inline-flex";
      $("#dailyGenBtn").textContent = `Retry ${statusOverride.date || activeD}`;
      $("#dailyGenBtn").onclick = () => triggerDailyGenerate(statusOverride.date || activeD);
    } else if (rec) {
      const sc = rec.submission.plays.map((p) => `${p.words_solved}/8`).join(" · ");
      $("#dailyKicker").textContent = `Latest daily puzzle · ${rec.date}`;
      $("#dailyHeadline").textContent = `8 verified news clues · AI scores: ${sc}`;
      $("#dailySub").textContent = `Click "Retry ${utc}" to check Guardian for today’s UTC news, or open the Calendar.`;
      $("#modeBadge").textContent = `Daily · ${rec.date}`;
      $("#dailyPlayBtn").textContent = `Play ${rec.date} →`;
      $("#dailyPlayBtn").disabled = false;
      $("#dailyWatchBtn").disabled = false;
      $("#dailyPlayBtn").onclick = () => openDailyPuzzle(rec.date, "play");
      $("#dailyWatchBtn").onclick = () => openDailyPuzzle(rec.date, "arena");
      $("#dailyGenBtn").style.display = todayInfo?.has_keys ? "inline-flex" : "none";
      $("#dailyGenBtn").textContent = `Retry ${utc}`;
      $("#dailyGenBtn").onclick = () => triggerDailyGenerate(utc);
    } else {
      $("#dailyKicker").textContent = statusOverride?.error ? `Could not build ${statusOverride.date || activeD}` : `Not generated yet · ${activeD}`;
      $("#dailyHeadline").textContent = statusOverride?.error
        ? (statusOverride.error.includes("missing required persona topics")
          ? `Not enough news published yet for ${statusOverride.date || activeD}`
          : `Could not generate ${statusOverride.date || activeD}`)
        : "Generate a live Guardian crossword";
      $("#dailySub").textContent = statusOverride?.error
        ? statusOverride.error
        : (todayInfo?.has_keys ? "Uses frozen Creator V5 — cached so future visitors pay $0." : "Add GUARDIAN_API_KEY and GEMINI_API_KEY in .env to enable live generation.");
      $("#dailyPlayBtn").disabled = true;
      $("#dailyWatchBtn").disabled = true;
      $("#dailyGenBtn").style.display = todayInfo?.has_keys ? "inline-flex" : "none";
      $("#dailyGenBtn").textContent = statusOverride?.error ? `Retry ${statusOverride.date || activeD}` : "Generate now";
      $("#dailyGenBtn").onclick = () => triggerDailyGenerate(statusOverride?.date || activeD);
    }
  }

  async function openDailyPuzzle(dateStr, targetPage) {
    if (!dailyRecordsByDate[dateStr]) {
      try {
        dailyRecordsByDate[dateStr] = await api(`/api/daily/${encodeURIComponent(dateStr)}`);
      } catch (e) { notify(e.message); return; }
    }
    saveSelectedDate(dateStr);
    renderSelects();
    const idx = puzzlesList().findIndex((p) => p.isDaily && p.news_date === dateStr);
    if (idx >= 0) {
      pIndex = idx;
      stopReplay(); step = 0; creatorWord = 0;
      resetGame(false);
      renderSelects();
      renderHero();
      if (targetPage && targetPage !== page) choosePage(targetPage);
      else {
        renderArena();
        renderCreator();
        renderGame();
      }
    }
  }

  async function refreshDailyArchive() {
    try {
      const arch = await api("/api/daily/archive");
      dailyArchive = arch.daily || [];
      dailyNewsDates = arch.cached_news_dates || [];
      todayUtc = arch.utc_date || todayUtc;
      for (const item of dailyArchive.slice(0, 8)) {
        if (!dailyRecordsByDate[item.date]) {
          try { dailyRecordsByDate[item.date] = await api(`/api/daily/${encodeURIComponent(item.date)}`); } catch { /* ignore */ }
        }
      }
      renderSelects();
      renderHero();
    } catch { /* ignore */ }
  }

  async function triggerDailyGenerate(dateStr) {
    const target = dateStr || todayUtc;
    if (!target) return;
    if (todayUtc && target > todayUtc) { notify("Future dates are disabled."); return; }
    if (dailyGenInFlight) return;
    dailyGenInFlight = true;
    clearInterval(dailyGenPoll);
    renderDailyBanner({ utc_date: todayUtc, has_keys: true }, { generating: true, date: target, events: [] });
    dailyGenPoll = setInterval(async () => {
      try {
        const gs = await api(`/api/daily/generation-status/${encodeURIComponent(target)}`);
        renderDailyBanner({ utc_date: todayUtc, has_keys: true }, { generating: true, date: target, events: gs.events || [] });
      } catch { /* ignore */ }
    }, 1300);

    try {
      const res = await api("/api/daily/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ date: target }) });
      clearInterval(dailyGenPoll);
      if (res.record) {
        dailyRecordsByDate[target] = res.record;
        saveSelectedDate(target);
        await refreshDailyArchive();
        await openDailyPuzzle(target, page);
        renderDailyBanner({ utc_date: todayUtc, available: target === todayUtc, daily: res.record, has_keys: true });
        notify(`Daily puzzle ready for ${target} (${res.status})!`);
      }
    } catch (e) {
      clearInterval(dailyGenPoll);
      await refreshDailyArchive();
      const latest = dailyArchive[0]?.date || null;
      renderDailyBanner({ utc_date: todayUtc, available: false, latest_daily_date: latest, has_keys: true }, { error: e.message, date: target });
      notify(e.message);
    } finally {
      dailyGenInFlight = false;
    }
  }

  async function checkTodayDailyOnBoot() {
    try {
      const info = await api("/api/daily/today");
      todayUtc = info.utc_date;
      todayAvailable = info.available;
      if ($("#customDailyDate")) $("#customDailyDate").max = todayUtc;
      if (info.daily) dailyRecordsByDate[info.daily.date] = info.daily;
      await refreshDailyArchive();

      // Restore persisted calendar date across reloads/pages (never allow future dates!)
      let savedDate = null;
      try { savedDate = localStorage.getItem("cw_selected_date"); } catch { savedDate = null; }
      const initialDate = (savedDate && savedDate <= todayUtc && dailyRecordsByDate[savedDate])
        ? savedDate
        : (info.daily?.date || info.latest_daily_date || info.utc_date);
      saveSelectedDate(initialDate);

      if (dailyRecordsByDate[initialDate]) {
        const idx = puzzlesList().findIndex((p) => p.isDaily && p.news_date === initialDate);
        if (idx >= 0) {
          pIndex = idx;
          resetGame(false);
          renderSelects();
          renderHero();
          renderArena();
          renderCreator();
          renderGame();
        }
      }
      renderDailyBanner({ ...info, daily: dailyRecordsByDate[initialDate] || info.daily, available: Boolean(dailyRecordsByDate[info.utc_date]) });

      // Automatically check once per browser session when no daily cache exists yet (prevents duplicate 422 spam on reload!)
      const autoKey = `cw_auto_tried_${info.utc_date}`;
      let alreadyTried = false;
      try { alreadyTried = sessionStorage.getItem(autoKey) === "1"; } catch { alreadyTried = false; }
      if (!info.available && info.has_keys && !dailyArchive.length && info.generation?.status === "idle" && !alreadyTried && !dailyGenInFlight) {
        try { sessionStorage.setItem(autoKey, "1"); } catch { /* ignore */ }
        triggerDailyGenerate(info.utc_date);
      }
    } catch { /* ignore */ }
  }

  // ---------- Wire Everything ----------
  async function init() {
    initTheme();
    $$("[data-page]").forEach((b) => { b.onclick = () => choosePage(b.dataset.page); });
    $$("[data-go]").forEach((b) => { b.onclick = () => choosePage(b.dataset.go); });
    $("#watchDemo").onclick = () => { choosePage("arena"); step = 0; renderArena(); toggleReplay(); };
    $("#modalClose").onclick = () => $("#modal").classList.remove("open");
    $("#modalOk").onclick = () => { $("#modal").classList.remove("open"); if (modalAction) modalAction(); };
    $("#globalCalBtn").onclick = openCalendar;
    $("#dailyCalBtn").onclick = openCalendar;
    $("#calCloseBtn").onclick = () => $("#calModal").classList.remove("open");
    $("#calModal").onclick = (e) => { if (e.target === $("#calModal")) $("#calModal").classList.remove("open"); };
    $("#calPrevMonth").onclick = () => { calViewMonth--; if (calViewMonth < 0) { calViewMonth = 11; calViewYear--; } renderCalendar(); };
    $("#calNextMonth").onclick = () => { calViewMonth++; if (calViewMonth > 11) { calViewMonth = 0; calViewYear++; } renderCalendar(); };
    $("#calTodayBtn").onclick = () => { $("#calModal").classList.remove("open"); if (todayUtc) selectCalendarDate(todayUtc); };
    $("#calLatestBtn").onclick = () => { $("#calModal").classList.remove("open"); if (dailyArchive[0]?.date) selectCalendarDate(dailyArchive[0].date); };

    $("#replayPlay").onclick = toggleReplay;
    $("#replayPrev").onclick = () => { stopReplay(); step--; renderArena(); };
    $("#replayNext").onclick = () => { stopReplay(); step++; renderArena(); };
    $("#replayReset").onclick = () => { stopReplay(); step = 0; renderArena(); };
    $("#replayScrub").oninput = (e) => { stopReplay(); step = Number(e.target.value); renderArena(); };
    $("#replaySpeed").onchange = () => { if (playing) { stopReplay(); toggleReplay(); } };
    $("#loopPlayBtn").onclick = toggleLoopAuto;
    $("#loopPrevBtn").onclick = () => { stopLoopAuto(); roundIndex = Math.max(0, roundIndex - 1); loopStep = 3; renderLearning(); };
    $("#loopNextBtn").onclick = () => { stopLoopAuto(); roundIndex = Math.min(Math.max(0, (runData?.improvement_log || []).length - 1), roundIndex + 1); loopStep = 3; renderLearning(); };
    $("#loopSpeed").onchange = () => { if (loopPlaying) { stopLoopAuto(); toggleLoopAuto(); } };
    $("#previewCloseBtn").onclick = () => $("#previewModal").classList.remove("open");
    $("#previewModal").onclick = (e) => { if (e.target === $("#previewModal")) $("#previewModal").classList.remove("open"); };

    $("#validateAllBtn").onclick = verifyAllSubmissions;
    $("#checkGame").onclick = () => {
      const solved = gameSolvedCount();
      game.checked = true;
      game.finished = solved === 8;
      renderGame();
      notify(`${solved} of 8 words correct`);
      if (solved > 0) submitDailyHumanScore(solved);
    };
    $("#revealLetter").onclick = () => {
      if (game.finished || !game.cell) return;
      const [r, c] = game.cell.split(",").map(Number);
      game.start ??= Date.now();
      game.letters[game.cell] = pz().grid[r][c];
      renderGame();
      notify("One letter revealed");
    };
    $("#revealWord").onclick = () => confirmModal("Reveal this word?", "This fills the active answer so you can keep solving.", () => {
      game.start ??= Date.now();
      const w = gameWord();
      positions(w).forEach(([r, c], i) => { game.letters[key(r, c)] = w.answer[i]; });
      renderGame();
      notify("Word revealed");
    });
    $("#resetGame").onclick = () => confirmModal("Start over?", "Your current crossword progress will be cleared.", () => resetGame());

    $("#mobileInput").oninput = (e) => {
      const val = e.target.value.replace(/[^A-Za-z]/g, "");
      e.target.value = "";
      if (val) enterLetter(val[0]);
    };

    document.addEventListener("keydown", (e) => {
      if (page !== "play" || !game.cell || $("#modal").classList.contains("open")) return;
      if (e.target.matches("select,textarea") || (e.target.matches("input") && e.target.id !== "mobileInput")) return;
      if (/^[a-z]$/i.test(e.key)) { e.preventDefault(); enterLetter(e.key); }
      else if (e.key === "Backspace") {
        e.preventDefault();
        if (game.letters[game.cell]) delete game.letters[game.cell];
        else { advance(-1); delete game.letters[game.cell]; }
        game.checked = false; game.finished = false; renderGame();
      } else if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key)) {
        e.preventDefault();
        moveCell(...({ ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] })[e.key]);
      } else if (e.key === " " && e.target.closest("#gameBoard")) {
        e.preventDefault();
        selectCell(...game.cell.split(",").map(Number));
      }
    });

    setInterval(() => {
      const elapsed = game.start ? Math.floor((Date.now() - game.start) / 1000) : 0;
      if (!game.finished || $("#gameClock").textContent === "00:00") {
        $("#gameClock").textContent = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;
      }
    }, 1000);

    $("#liveRoundsCount").onchange = autoSelectDates;
    $("#livePreset5Btn").onclick = () => { $("#liveRoundsCount").value = "5"; autoSelectDates(); notify("Selected 5 distinct cached dates for autonomous training."); };
    $("#customDailyGenBtn").onclick = async () => {
      const d = $("#customDailyDate").value;
      if (!d) { notify("Choose a date first."); return; }
      $("#customDailyMsg").textContent = `Loading/generating ${d}…`;
      await triggerDailyGenerate(d);
      $("#customDailyMsg").textContent = dailyRecordsByDate[d] ? `Ready! Cached for ${d}.` : `Unavailable for ${d} (see Discover banner).`;
    };
    $("#liveStartBtn").onclick = () => livePost("/api/live/start", {
      run_id: $("#liveExpName").value.trim(),
      dates: $$("#liveDateChips input:checked").map((c) => c.value),
    }, "Starting isolated live run…");
    $("#livePauseBtn").onclick = () => livePost("/api/live/pause", {}, "Pause requested.");
    $("#liveResumeBtn").onclick = () => livePost("/api/live/resume", {}, "Resumed.");
    $("#liveStopBtn").onclick = () => livePost("/api/live/stop", {}, "Stopping cleanly…");

    await refreshRuns();
    try {
      const h = await api("/api/health");
      isVercelRuntime = h.runtime === "vercel_serverless";
      if (isVercelRuntime) {
        if ($("#liveServerlessNotice")) $("#liveServerlessNotice").style.display = "block";
        $("#liveStartBtn").disabled = true;
        $("#livePreset5Btn").disabled = true;
      }
    } catch { /* non-fatal */ }
    renderLiveDateChips();
    const pref = runs.find((r) => r.run_id === "official-v2") || runs[0];
    if (pref) {
      $("#globalRunSelect").value = pref.run_id;
      await loadRun(pref.run_id);
    }
    $("#globalRunSelect").onchange = () => loadRun($("#globalRunSelect").value);
    checkTodayDailyOnBoot();
    pollLive();
  }

  init().catch((e) => notify(`Failed to load: ${e.message}`));
})();