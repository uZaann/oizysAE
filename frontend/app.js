/**
 * oizysAE — Frontend v1.0.0
 * AERIS Nexus · Coding Intelligence
 *
 * Features:
 *   - Loading screen with animated hex logo
 *   - 3-theme system: Dark / Light / Coding (VSCode)
 *   - Streaming by default (/chat/stream)
 *   - Syntax highlighting via highlight.js
 *   - Markdown rendering via marked.js
 *   - Retry last prompt (Ctrl+R)
 *   - Keyboard shortcuts (Ctrl+K, Ctrl+/, Ctrl+E, Ctrl+R, Ctrl+T, Alt+1-6)
 *   - Character counter in input
 *   - Per-message copy (response as markdown)
 *   - Code block copy with language label
 *   - Token estimate display
 *   - Streaming cursor + live render
 */

"use strict";

// ── CONFIG ────────────────────────────────────────────────────────
const API = window.location.origin + "/api";

// ── STATE ─────────────────────────────────────────────────────────
const S = {
  sessionId:    null,
  sessionName:  null,
  mode:         "generate",
  language:     "JS/TS",
  model:        "auto",
  isLoading:    false,
  isStreaming:  false,
  lastPrompt:   "",
  adChecks:     0,
  adCaught:     0,
  msgCount:     0,
  chatLog:      [],
};

// ── THEME SYSTEM ──────────────────────────────────────────────────
const THEMES      = ["dark", "light", "coding"];
const THEME_ICONS = { dark: "◑", light: "◐", coding: "</>" };
let   currentThemeIdx = 0;

function initTheme() {
  const saved = localStorage.getItem("oizys-theme") || "dark";
  currentThemeIdx = THEMES.indexOf(saved);
  if (currentThemeIdx < 0) currentThemeIdx = 0;
  applyTheme(THEMES[currentThemeIdx]);
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const iconEl = document.getElementById("themeIcon");
  if (iconEl) iconEl.textContent = THEME_ICONS[theme] || "◑";
  // Sync sidebar chips
  document.querySelectorAll(".theme-chip").forEach(c => {
    c.classList.toggle("active", c.dataset.theme === theme);
  });
  localStorage.setItem("oizys-theme", theme);
  // Redraw grid canvas for theme
  drawGrid();
}

function cycleTheme() {
  currentThemeIdx = (currentThemeIdx + 1) % THEMES.length;
  applyTheme(THEMES[currentThemeIdx]);
}

function setTheme(theme) {
  currentThemeIdx = THEMES.indexOf(theme);
  if (currentThemeIdx < 0) currentThemeIdx = 0;
  applyTheme(theme);
}


// ── MARKED + HLJS SETUP ───────────────────────────────────────────
marked.setOptions({ breaks: true, gfm: true, pedantic: false });

const renderer = new marked.Renderer();

renderer.code = function(code, lang) {
  if (typeof code === "object" && code !== null) {
    lang = code.lang || "";
    code = code.text || "";
  }
  const language = (lang || "").toLowerCase().trim();
  const lines     = code.split("\n");
  const firstLine = lines[0].trim();
  let filePath = "";
  let codeBody = code;

  const pathMatch = firstLine.match(/^(?:\/\/|#|--|\/\*)\s*([\w.\-/\\]+\.\w{1,10})\s*(?:\*\/)?$/);
  if (pathMatch) {
    filePath = pathMatch[1];
    codeBody = lines.slice(1).join("\n");
  }

  let highlighted = "";
  try {
    if (language && hljs.getLanguage(language)) {
      highlighted = hljs.highlight(codeBody, { language, ignoreIllegals: true }).value;
    } else {
      highlighted = hljs.highlightAuto(codeBody).value;
    }
  } catch {
    highlighted = escHtml(codeBody);
  }

  const langDisplay = language || "code";
  const fileHtml    = filePath
    ? `<span class="code-file" title="${escAttr(filePath)}">${escHtml(filePath)}</span>`
    : `<span class="code-file"></span>`;

  return `
<div class="code-block-wrap">
  <div class="code-block-header">
    <span class="code-lang">${escHtml(langDisplay)}</span>
    ${fileHtml}
    <button class="copy-btn" data-code="${escAttr(codeBody)}" onclick="copyCode(this)">
      <svg viewBox="0 0 14 14" width="10" height="10" fill="none">
        <rect x="4" y="4" width="8" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/>
        <path d="M2 10V2h8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" fill="none"/>
      </svg>
      Copy
    </button>
  </div>
  <pre><code class="hljs language-${escAttr(langDisplay)}">${highlighted}</code></pre>
</div>`.trim();
};

renderer.codespan = function(code) {
  if (typeof code === "object") code = code.text || "";
  return `<code class="inline-code">${escHtml(String(code))}</code>`;
};

marked.use({ renderer });


// ── LOADING SCREEN ────────────────────────────────────────────────
const LOADER_STEPS = [
  { pct: 10,  msg: "Initializing AERIS core..." },
  { pct: 28,  msg: "Loading AI providers..."    },
  { pct: 52,  msg: "Connecting to backend..."   },
  { pct: 76,  msg: "Establishing session..."    },
  { pct: 93,  msg: "Almost ready..."            },
];

// Minimum time loader stays visible (ms).
// Last CSS animation finishes at ~1.8s — give 700ms buffer for "Ready." moment.
// This guarantees the full intro plays even on cache-warm refresh.
const LOADER_MIN_MS = 2600;

async function runLoader() {
  initTheme();

  const loaderStart = Date.now(); // ← track wall-clock from the very first line

  const loader = document.getElementById("loader");
  const fill   = document.getElementById("loaderFill");
  const status = document.getElementById("loaderStatus");

  // Set first step immediately so bar starts moving right away
  fill.style.width   = LOADER_STEPS[0].pct + "%";
  status.textContent = LOADER_STEPS[0].msg;

  let stepIdx = 0;
  const stepTimer = setInterval(() => {
    if (stepIdx >= LOADER_STEPS.length - 1) { clearInterval(stepTimer); return; }
    stepIdx++;
    fill.style.width   = LOADER_STEPS[stepIdx].pct + "%";
    status.textContent = LOADER_STEPS[stepIdx].msg;
  }, 480);

  // Run backend check + session creation in PARALLEL (not sequential)
  const safeCheck   = checkBackend().catch(e => console.warn("[oizys] backend:", e));
  const safeSession = newSession().catch(e   => console.warn("[oizys] session:", e));

  // Hard 3.2s cap — loader ALWAYS dismisses regardless of backend
  await Promise.race([
    Promise.all([safeCheck, safeSession]),
    sleep(3200),
  ]);

  clearInterval(stepTimer);
  fill.style.width   = "100%";
  status.textContent = "Ready.";

  // ── Fallback: guarantee welcome screen even if backend is offline ──
  if (!S.sessionId) {
    const localId = "local-" + Date.now().toString(36).slice(-8);
    S.sessionId = localId;
    const shortId = localId.slice(0, 8) + "…";
    const elId    = document.getElementById("sessionId");
    const elLabel = document.getElementById("sessionLabel");
    if (elId)    elId.textContent    = shortId;
    if (elLabel) elLabel.textContent = shortId;
    updateSessionMeta();

    const msgs = document.getElementById("messages");
    if (msgs && !document.getElementById("welcome")) {
      msgs.innerHTML = "";
      msgs.appendChild(buildWelcomeScreen());
    }
    showError("Backend offline — run <code>.\\run.bat</code> (Windows) or <code>./run.sh</code> then refresh.");
  }

  // ── Enforce minimum display time ──────────────────────────────────
  // Backend was fast (cache/local)? Pad the remaining time so every
  // CSS animation (last one ends at ~1.8s) has fully played before fade.
  const elapsed = Date.now() - loaderStart;
  if (elapsed < LOADER_MIN_MS) {
    await sleep(LOADER_MIN_MS - elapsed);
  }
  // ─────────────────────────────────────────────────────────────────

  await sleep(300);
  loader.classList.add("done");
  await sleep(680);
  loader.remove();

  document.getElementById("input")?.focus();
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }


// ── INIT ──────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  initGridCanvas();
  initKeyboardShortcuts();
  runLoader();
});


// ── GRID CANVAS ───────────────────────────────────────────────────
let gridCtx = null;
let gridW = 0, gridH = 0;

function initGridCanvas() {
  const canvas = document.getElementById("gridCanvas");
  if (!canvas) return;
  gridCtx = canvas.getContext("2d");

  function resize() {
    gridW = canvas.width  = window.innerWidth;
    gridH = canvas.height = window.innerHeight;
    drawGrid();
  }

  resize();
  window.addEventListener("resize", resize);
}

function drawGrid() {
  if (!gridCtx) return;
  const theme = document.documentElement.getAttribute("data-theme") || "dark";

  gridCtx.clearRect(0, 0, gridW, gridH);
  const size = 48;

  // Grid line color per theme
  const gridColor = theme === "light"
    ? "rgba(0,0,0,0.06)"
    : theme === "coding"
      ? "rgba(203,166,247,0.04)"
      : "rgba(255,255,255,0.025)";

  gridCtx.strokeStyle = gridColor;
  gridCtx.lineWidth   = 0.5;

  for (let x = 0; x <= gridW; x += size) {
    gridCtx.beginPath(); gridCtx.moveTo(x, 0); gridCtx.lineTo(x, gridH); gridCtx.stroke();
  }
  for (let y = 0; y <= gridH; y += size) {
    gridCtx.beginPath(); gridCtx.moveTo(0, y); gridCtx.lineTo(gridW, y); gridCtx.stroke();
  }

  // Vignette
  const fadeColor = theme === "light" ? "rgba(244,244,244," : theme === "coding" ? "rgba(30,30,46," : "rgba(5,5,5,";
  const grad = gridCtx.createRadialGradient(gridW/2, gridH/2, 0, gridW/2, gridH/2, Math.max(gridW,gridH)/1.6);
  grad.addColorStop(0, fadeColor + "0)");
  grad.addColorStop(1, fadeColor + "0.85)");
  gridCtx.fillStyle = grad;
  gridCtx.fillRect(0, 0, gridW, gridH);
}


// ── KEYBOARD SHORTCUTS ────────────────────────────────────────────
function initKeyboardShortcuts() {
  document.addEventListener("keydown", (e) => {
    const ctrl = e.ctrlKey || e.metaKey;

    if (ctrl && e.key === "k") { e.preventDefault(); newSession();        return; }
    if (ctrl && e.key === "/") { e.preventDefault(); document.getElementById("input").focus(); return; }
    if (ctrl && e.key === "e") { e.preventDefault(); exportChat();        return; }
    if (ctrl && e.key === "r") { e.preventDefault(); retryLast();         return; }
    if (ctrl && e.key === "t") { e.preventDefault(); cycleTheme();        return; }
    if (ctrl && e.key === "?") { e.preventDefault(); toggleShortcuts();   return; }

    if (e.key === "Escape") {
      const panel = document.getElementById("shortcutsOverlay");
      if (panel.classList.contains("open")) { toggleShortcuts(); return; }
      closeSidebar();
      return;
    }

    if (e.altKey && e.key >= "1" && e.key <= "6") {
      e.preventDefault();
      const btn = document.querySelector(`.mode-btn[data-key="${e.key}"]`);
      if (btn) setMode(btn);
      return;
    }
  });
}

function toggleShortcuts() {
  document.getElementById("shortcutsOverlay").classList.toggle("open");
}


// ── BACKEND CHECK ─────────────────────────────────────────────────
async function checkBackend() {
  const dot   = document.getElementById("statusDot");
  const label = document.getElementById("statusLabel");
  try {
    const res  = await fetch(`${API}/health`, { signal: AbortSignal.timeout(2000) });
    const data = await res.json();

    if (data.status === "ok") {
      dot.classList.add("online");
      label.textContent = "ONLINE";

      const missing = Object.entries(data.providers || {})
        .filter(([, ok]) => !ok).map(([k]) => k);

      if (missing.length === 3) {
        dot.classList.replace("online", "error");
        label.textContent = "NO KEYS";
        showError("No API keys configured. Set keys in <code>backend/.env</code> and restart.");
      } else if (missing.length > 0) {
        label.textContent = "PARTIAL";
      }
    }
  } catch {
    dot.classList.add("error");
    label.textContent = "OFFLINE";
    showError("Backend offline. Run: <code>.\\run.bat</code>");
  }
}


// ── SESSION ───────────────────────────────────────────────────────
async function newSession() {
  try {
    const res  = await fetch(`${API}/sessions`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ model: S.model === "auto" ? "gemini-2.5-pro" : S.model }),
      signal:  AbortSignal.timeout(2500),
    });
    const data = await res.json();
    S.sessionId  = data.session.id;
    S.chatLog    = [];
    S.msgCount   = 0;
    S.lastPrompt = "";
    S.sessionName = null;

    const shortId = S.sessionId.slice(0, 8) + "…";
    document.getElementById("sessionId").textContent    = shortId;
    document.getElementById("sessionLabel").textContent = shortId;
    updateSessionMeta();

    const msgs = document.getElementById("messages");
    msgs.innerHTML = "";
    msgs.appendChild(buildWelcomeScreen());

    setRetryEnabled(false);
    closeSidebar();
  } catch (e) {
    console.error("Session creation failed:", e);
  }
}

function updateSessionMeta() {
  const el = document.getElementById("sessionMeta");
  if (el) el.textContent = `${S.msgCount} msg${S.msgCount !== 1 ? "s" : ""}`;
}


// ── MODE ──────────────────────────────────────────────────────────
const MODE_ICONS = { generate:"⌥", debug:"⚠", review:"◎", refactor:"↺", explain:"◈", architect:"⬡" };

function setMode(btn) {
  document.querySelectorAll(".mode-btn").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  S.mode = btn.dataset.mode;
  document.getElementById("modeLabel").textContent = S.mode;
  document.getElementById("modeTag").textContent   = `${MODE_ICONS[S.mode] || ""} ${S.mode}`;
}


// ── LANGUAGE ──────────────────────────────────────────────────────
function toggleLang(chip) {
  document.querySelectorAll(".lang-chip").forEach(c => c.classList.remove("active"));
  chip.classList.add("active");
  S.language = chip.textContent.trim();
  document.getElementById("langTag").textContent = S.language;
}


// ── MODEL ─────────────────────────────────────────────────────────
const MODEL_LABELS = {
  "auto":              "Auto Route",
  "gemini-2.5-pro":    "Gemini 2.5 Pro",
  "qwen-coder-32b":    "Qwen 2.5 Coder",
  "groq-deepseek-r1":  "DeepSeek R1",
  "gemini-2.5-flash":  "Gemini 2.5 Flash",
  "groq-llama-3.3":    "Llama 3.3 70B",
};

function selectModel(item) {
  document.querySelectorAll(".model-item").forEach(i => i.classList.remove("active"));
  item.classList.add("active");
  S.model = item.dataset.model;
  document.getElementById("modelPill").textContent = MODEL_LABELS[S.model] || S.model;
}


// ── SEND (STREAMING) ──────────────────────────────────────────────
async function send() {
  const input  = document.getElementById("input");
  const prompt = input.value.trim();
  if (!prompt || S.isLoading) return;

  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();

  S.lastPrompt = prompt;
  setRetryEnabled(true);
  input.value = "";
  handleInput(input);
  setLoading(true);

  appendUserMessage(prompt);
  S.chatLog.push({ role: "user", content: prompt });
  S.adChecks++;
  updateAdStats();

  const { group, contentEl, metaEl } = createAIMessageShell();
  document.getElementById("messages").appendChild(group);
  scrollBottom();

  const cursor = document.createElement("span");
  cursor.className = "stream-cursor";

  // Show thinking animation while waiting for first chunk
  const thinkNode = createThinkingNode();
  contentEl.appendChild(thinkNode);
  let firstChunk = true;

  try {
    const res = await fetch(`${API}/chat/stream`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: S.sessionId,
        prompt,
        mode:     S.mode,
        language: S.language,
        model:    S.model,
      }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const reader  = res.body.getReader();
    const decoder = new TextDecoder();
    let   buffer  = "";
    let   rawText = "";
    let   modelLabel = MODEL_LABELS[S.model] || "oizysAE";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.startsWith("data:")) continue;
        const raw = line.slice(5).trim();
        if (!raw) continue;

        let parsed;
        try { parsed = JSON.parse(raw); } catch { continue; }

        // Metadata — update model pill only, not in chat
        if (parsed.meta) {
          modelLabel = parsed.meta.model_label || modelLabel;
          document.getElementById("modelPill").textContent = modelLabel;
          continue;
        }

        // Text chunk
        if (parsed.chunk) {
          rawText += parsed.chunk;
          // On first chunk: swap thinking anim → streaming cursor
          if (firstChunk) {
            firstChunk = false;
            thinkNode.remove();
            contentEl.appendChild(cursor);
          }
          cursor.remove();
          contentEl.innerHTML = marked.parse(rawText);
          contentEl.appendChild(cursor);
          scrollBottom();
          continue;
        }

        // Done
        if (parsed.done) {
          thinkNode.remove(); // safe noop if already removed
          cursor.remove();
          contentEl.innerHTML = marked.parse(rawText);
          addMessageActions(group, rawText);

          if (parsed.anti_dupe) {
            S.adCaught++;
            updateAdStats();
            const dupeTag = document.createElement("span");
            dupeTag.className   = "msg-ai-dupe";
            dupeTag.textContent = "∅ unique";
            metaEl.appendChild(dupeTag);
          }

          S.chatLog.push({ role: "ai", content: rawText });
          S.msgCount++;
          updateSessionMeta();

          // Auto-name the session from the first user prompt
          if (S.msgCount === 1 && !S.sessionName) {
            const name = generateSessionName(S.lastPrompt);
            if (name) applySessionName(name);
          }

          scrollBottom();
        }
      }
    }

  } catch (e) {
    thinkNode.remove();
    cursor.remove();
    contentEl.innerHTML = `<span style="color:var(--danger)">Error: ${escHtml(e.message)}</span>`;
  } finally {
    setLoading(false);
    input.focus();
  }
}


// ── RETRY ─────────────────────────────────────────────────────────
async function retryLast() {
  if (!S.lastPrompt || S.isLoading) return;
  const input = document.getElementById("input");
  input.value = S.lastPrompt;
  handleInput(input);
  await send();
}

function setRetryEnabled(state) {
  const btn = document.getElementById("retryBtn");
  if (btn) btn.disabled = !state;
}


// ── LOADING STATE ─────────────────────────────────────────────────
function setLoading(state) {
  S.isLoading = state;
  const btn = document.getElementById("sendBtn");
  const inp = document.getElementById("input");
  btn.disabled = state;
  inp.disabled = state;

  if (state) {
    btn.innerHTML = `<svg viewBox="0 0 20 20" width="16" height="16" fill="none" class="spin">
      <circle cx="10" cy="10" r="7" stroke="currentColor" stroke-width="2" opacity="0.25"/>
      <path d="M10 3a7 7 0 0 1 7 7" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
    </svg>`;
  } else {
    btn.innerHTML = `<svg viewBox="0 0 20 20" fill="none" width="17" height="17">
      <path d="M4 10h12M11 5l5 5-5 5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`;
  }
}


// ── THINKING ANIMATION ────────────────────────────────────────────
// Hex-ring pulse animation that appears below the AI name
// while waiting for the first streamed chunk to arrive.
function createThinkingNode() {
  const wrap = document.createElement("div");
  wrap.className = "thinking-wrap";
  wrap.innerHTML = `
    <div class="thinking-anim">
      <svg class="th-svg" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path class="th-r1" d="M24 3L42 13.5V34.5L24 45L6 34.5V13.5Z"
          stroke="currentColor" stroke-width="0.8" stroke-linejoin="round"/>
        <path class="th-r2" d="M24 10L36 17V31L24 38L12 31V17Z"
          stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>
        <path class="th-r3" d="M24 17L30 20.5V27.5L24 31L18 27.5V20.5Z"
          stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>
        <path class="th-core" d="M24 17L30 20.5V27.5L24 31L18 27.5V20.5Z"
          fill="currentColor" opacity="0.08"/>
        <circle class="th-dot" cx="24" cy="24" r="2" fill="currentColor"/>
      </svg>
      <div class="thinking-dots">
        <span></span><span></span><span></span>
      </div>
    </div>`;
  return wrap;
}
function appendUserMessage(text) {
  const msgs  = document.getElementById("messages");
  const group = document.createElement("div");
  group.className = "msg-group";
  group.innerHTML = `
    <div class="msg-user">
      <div class="msg-user-bubble">${escHtml(text)}</div>
    </div>`;
  msgs.appendChild(group);
  scrollBottom();
}

function createAIMessageShell() {
  const group = document.createElement("div");
  group.className = "msg-group";

  group.innerHTML = `
    <div class="msg-ai">
      <div class="msg-ai-header">
        <div class="msg-ai-avatar">
          <svg viewBox="0 0 32 32" fill="none" width="13" height="13">
            <path d="M16 2L28 9V23L16 30L4 23V9Z" stroke="currentColor" stroke-width="1.2" opacity="0.4"/>
            <path d="M16 7L24 12V20L16 25L8 20V12Z" stroke="currentColor" stroke-width="1.4" opacity="0.7"/>
            <path d="M16 12L20 14.5V19.5L16 22L12 19.5V14.5Z" fill="currentColor" opacity="0.2"/>
            <path d="M16 12L20 14.5V19.5L16 22L12 19.5V14.5Z" stroke="currentColor" stroke-width="1.5"/>
          </svg>
        </div>
        <div class="msg-ai-meta">
          <span class="msg-ai-name">oizys<span class="msg-ae-badge">AE</span></span>
        </div>
      </div>
      <div class="msg-ai-content"></div>
    </div>`;

  return {
    group,
    contentEl: group.querySelector(".msg-ai-content"),
    metaEl:    group.querySelector(".msg-ai-meta"),
  };
}

function addMessageActions(group, rawText) {
  const actions = document.createElement("div");
  actions.className = "msg-actions";
  actions.innerHTML = `
    <button class="msg-action-btn" title="Copy as markdown" onclick="copyResponse(this)" data-raw="${escAttr(rawText)}">
      <svg viewBox="0 0 14 14" width="10" height="10" fill="none">
        <rect x="4" y="4" width="8" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/>
        <path d="M2 10V2h8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" fill="none"/>
      </svg>
      Copy
    </button>
    <button class="msg-action-btn" title="Copy as plain text" onclick="copyResponseRaw(this)" data-raw="${escAttr(rawText)}">
      <svg viewBox="0 0 14 14" width="10" height="10" fill="none">
        <path d="M2 4h10M2 7h8M2 10h6" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/>
      </svg>
      Raw
    </button>`;

  group.querySelector(".msg-ai").appendChild(actions);
}


// ── COPY HANDLERS ─────────────────────────────────────────────────
function copyCode(btn) {
  const text = btn.dataset.code || "";
  navigator.clipboard.writeText(text).then(() => flashCopied(btn, "Copy"));
}

function copyResponse(btn) {
  const raw = btn.dataset.raw || "";
  navigator.clipboard.writeText(raw).then(() => flashCopied(btn, "Copy"));
}

function copyResponseRaw(btn) {
  const raw = btn.dataset.raw || "";
  const tmp = document.createElement("div");
  tmp.innerHTML = marked.parse(raw);
  navigator.clipboard.writeText(tmp.textContent).then(() => flashCopied(btn, "Raw"));
}

function flashCopied(btn, original) {
  btn.classList.add("copied");
  const prev = btn.innerHTML;
  btn.innerHTML = `✓ Copied`;
  setTimeout(() => {
    btn.classList.remove("copied");
    btn.innerHTML = prev;
  }, 2000);
}


// ── ANTI-DUPE STATS ───────────────────────────────────────────────
function updateAdStats() {
  const el = document.getElementById("adStat");
  if (el) el.textContent = `${S.adChecks} checks · ${S.adCaught} caught`;
}


// ── QUICK START ───────────────────────────────────────────────────
function usePrompt(text) {
  const input = document.getElementById("input");
  input.value = text;
  handleInput(input);
  input.focus();
  input.setSelectionRange(text.length, text.length);
}


// ── INPUT HANDLERS ────────────────────────────────────────────────
function handleKey(e) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
}

function handleInput(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 200) + "px";

  const count   = el.value.length;
  const counter = document.getElementById("charCounter");
  if (counter) {
    counter.textContent = count > 0 ? `~${Math.ceil(count / 4)} tokens` : "0";
    counter.style.color = count > 3000 ? "var(--danger)" : count > 1500 ? "var(--yellow)" : "";
  }
}

function autoResize(el) { handleInput(el); }


// ── SIDEBAR (MOBILE) ──────────────────────────────────────────────
function closeSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("sidebarOverlay").classList.remove("open");
}

document.getElementById("menuToggle").addEventListener("click", () => {
  document.getElementById("sidebar").classList.toggle("open");
  document.getElementById("sidebarOverlay").classList.toggle("open");
});


// ── EXPORT ────────────────────────────────────────────────────────
function exportChat() {
  if (!S.chatLog.length) return;
  const lines = [
    `# oizysAE Chat Export`,
    `**Session:** \`${S.sessionId}\``,
    `**Date:** ${new Date().toLocaleString()}`,
    `**Mode:** ${S.mode} · **Language:** ${S.language}`,
    `\n---\n`,
  ];
  for (const m of S.chatLog) {
    if (m.role === "user") {
      lines.push(`### You\n\`\`\`\n${m.content}\n\`\`\`\n`);
    } else {
      lines.push(`### oizysAE\n${m.content}\n`);
    }
  }
  const blob = new Blob([lines.join("\n")], { type: "text/markdown" });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement("a");
  a.href     = url;
  const slug = (S.sessionName || S.sessionId.slice(0, 8))
    .toLowerCase().replace(/\s+/g, "_").replace(/[^\w_]/g, "");
  a.download = `oizys_${slug}_${Date.now()}.md`;
  a.click();
  URL.revokeObjectURL(url);
}


// ── CLEAR ─────────────────────────────────────────────────────────
async function clearChat() {
  if (S.msgCount > 0 && !confirm("Clear chat and start a new session?")) return;
  await newSession();
}


// ── SCROLL ────────────────────────────────────────────────────────
function scrollBottom() {
  const msgs = document.getElementById("messages");
  msgs.scrollTo({ top: msgs.scrollHeight, behavior: "smooth" });
}


// ── ERROR ─────────────────────────────────────────────────────────
function showError(html) {
  document.querySelector(".error-banner")?.remove();
  const el = document.createElement("div");
  el.className = "error-banner";
  el.innerHTML = html;
  document.getElementById("inputZone").insertAdjacentElement("beforebegin", el);
}


// ── WELCOME SCREEN ────────────────────────────────────────────────
function buildWelcomeScreen() {
  const div = document.createElement("div");
  div.id        = "welcome";
  div.className = "welcome";
  div.innerHTML = `
    <div class="welcome-logo">
      <div class="wl-hex">
        <svg viewBox="0 0 80 80" fill="none">
          <path d="M40 6L70 22V58L40 74L10 58V22Z" stroke="currentColor" stroke-width="1.2" opacity="0.25"/>
          <path d="M40 16L62 28V52L40 64L18 52V28Z" stroke="currentColor" stroke-width="1.4" opacity="0.55"/>
          <path d="M40 26L54 34V46L40 54L26 46V34Z" fill="currentColor" opacity="0.12"/>
          <path d="M40 26L54 34V46L40 54L26 46V34Z" stroke="currentColor" stroke-width="2"/>
          <circle cx="40" cy="40" r="3" fill="currentColor" opacity="0.6"/>
        </svg>
      </div>
      <div class="wl-wordmark">
        <span class="wl-thin-txt">oizys</span><span class="wl-bold-txt">AE</span>
      </div>
      <div class="wl-ecosystem">AERIS NEXUS · CODING INTELLIGENCE</div>
    </div>

    <div class="wl-pillars">
      <div class="wl-pillar"><span class="wl-pillar-icon">◈</span><span>AI Agents</span></div>
      <div class="wl-pillar-sep">·</div>
      <div class="wl-pillar"><span class="wl-pillar-icon">◎</span><span>Smart Assistants</span></div>
      <div class="wl-pillar-sep">·</div>
      <div class="wl-pillar"><span class="wl-pillar-icon">⌖</span><span>OS Control</span></div>
      <div class="wl-pillar-sep">·</div>
      <div class="wl-pillar"><span class="wl-pillar-icon">⬡</span><span>Smart Devices</span></div>
    </div>

    <div class="welcome-tagline">
      Principal-level coding intelligence. Every output exhaustive & unique.<br>
      <span>6 models · 3 providers · Streaming · Anti-duplicate engine · 3 themes</span>
    </div>

    <div class="qs-grid">
      <div class="qs-card" onclick="usePrompt('Build a production-ready async REST API in Node.js/Express with JWT auth, Zod validation, rate limiting, Redis caching, full error handling, and structured logging')">
        <div class="qs-icon">⚡</div>
        <div class="qs-body"><div class="qs-title">REST API</div><div class="qs-desc">Node.js · JWT · Redis</div></div>
        <div class="qs-arrow">→</div>
      </div>
      <div class="qs-card" onclick="usePrompt('Build a hand gesture recognition system using MediaPipe Hands and Python that controls OS-level actions: scroll, click, window switch, volume, with latency under 100ms')">
        <div class="qs-icon">⌖</div>
        <div class="qs-body"><div class="qs-title">Gesture OS Control</div><div class="qs-desc">MediaPipe · Python · HCI</div></div>
        <div class="qs-arrow">→</div>
      </div>
      <div class="qs-card" onclick="usePrompt('Create a React TypeScript dashboard with recharts, virtualized data table with sorting/filtering/pagination, SWR data fetching, and full dark mode support')">
        <div class="qs-icon">⟨/⟩</div>
        <div class="qs-body"><div class="qs-title">React Dashboard</div><div class="qs-desc">TypeScript · recharts · SWR</div></div>
        <div class="qs-arrow">→</div>
      </div>
      <div class="qs-card" onclick="usePrompt('Build a self-healing agentic AI workflow with tool use, episodic memory, retry logic, and streaming output using Python and Gemini API function calling')">
        <div class="qs-icon">◈</div>
        <div class="qs-body"><div class="qs-title">AI Agent</div><div class="qs-desc">Gemini · Tools · Memory</div></div>
        <div class="qs-arrow">→</div>
      </div>
      <div class="qs-card" onclick="usePrompt('Write complete ESP32 firmware for an IoT sensor node: MQTT with TLS, deep sleep power management, OTA updates with rollback, and JSON telemetry to a cloud endpoint')">
        <div class="qs-icon">⬡</div>
        <div class="qs-body"><div class="qs-title">IoT Firmware</div><div class="qs-desc">ESP32 · MQTT · OTA</div></div>
        <div class="qs-arrow">→</div>
      </div>
      <div class="qs-card" onclick="usePrompt('Debug this code — exact file + line, root cause, complete fix, prevention strategy, and regression test:\n\n')">
        <div class="qs-icon">🔬</div>
        <div class="qs-body"><div class="qs-title">Debug Mode</div><div class="qs-desc">Paste code → full diagnosis</div></div>
        <div class="qs-arrow">→</div>
      </div>
    </div>`;
  return div;
}


// ── SESSION NAMING ────────────────────────────────────────────────
// Auto-generates a short topic name from the first user prompt.
// Pure client-side — no extra API call, runs in the done handler.
const SESSION_STOP_WORDS = new Set([
  "a","an","the","is","are","was","were","be","been","being",
  "have","has","had","do","does","did","will","would","could","should",
  "may","might","shall","can","need","ought","used","how","what","why",
  "when","where","which","who","this","that","these","those","i","me","my",
  "we","our","you","your","he","him","his","she","her","it","its","they",
  "them","their","with","for","on","at","to","from","by","about","as",
  "into","through","during","before","after","above","below","between",
  "up","down","in","out","of","off","over","under","again","then","so",
  "but","and","or","not","no","if","while","build","create","make","write",
  "generate","help","please","using","use","want","need","give","show",
  "implement","add","fix","get","put","set","let","new","full","complete",
  "production","ready","all","also","just","only","very","more","some",
  "any","each","few","many","most","other","such","than","too","very",
  "can","its","de","la","el","ke","dan","yang","di","dengan","untuk",
]);

function generateSessionName(prompt) {
  const words = prompt
    .toLowerCase()
    .replace(/```[\s\S]*?```/g, " ")   // strip code blocks
    .replace(/[^\w\s]/g, " ")
    .split(/\s+/)
    .filter(w => w.length > 2 && !SESSION_STOP_WORDS.has(w));

  // Take up to 4 meaningful words, title-case each
  const nameWords = [...new Set(words)]  // deduplicate
    .slice(0, 4)
    .map(w => w.charAt(0).toUpperCase() + w.slice(1));

  return nameWords.length > 0
    ? nameWords.join(" ").slice(0, 36)
    : null;
}

function applySessionName(name) {
  if (!name) return;
  S.sessionName = name;
  const elId    = document.getElementById("sessionId");
  const elLabel = document.getElementById("sessionLabel");
  if (elId)    elId.textContent    = name;
  if (elLabel) elLabel.textContent = name;
}
function escHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escAttr(str) {
  return String(str).replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
