"""
oizysAE — Multi-Provider Agent
AERIS Core v1.0.0

Providers:
  - Gemini     (Google AI Studio)  → gemini-2.5-pro, gemini-2.5-flash
  - Groq       (console.groq.com)  → llama-3.3-70b, deepseek-r1
  - OpenRouter (openrouter.ai)     → qwen/qwen2.5-coder-32b

Auto-routing: picks best model per task mode.
Auto-fallback: on rate limit, cascades to next available provider.
"""

import os
import json
from typing import AsyncGenerator

import httpx

# ── PROVIDER REGISTRY ─────────────────────────────────────────────

PROVIDERS = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/models",
        "key_env":  "GEMINI_API_KEY",
        "format":   "gemini",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "key_env":  "GROQ_API_KEY",
        "format":   "openai",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "key_env":  "OPENROUTER_API_KEY",
        "format":   "openai",
    },
}

# ── MODEL REGISTRY ────────────────────────────────────────────────

MODELS = {
    "gemini-2.5-pro": {
        "id":       "gemini-2.5-pro",
        "label":    "Gemini 2.5 Pro",
        "provider": "gemini",
        "tier":     "primary",
        "strength": "Complex reasoning, architecture, full-stack generation",
        "rpm": 5, "rpd": 100, "max_out": 65536,
    },
    "gemini-2.5-flash": {
        "id":       "gemini-2.5-flash",
        "label":    "Gemini 2.5 Flash",
        "provider": "gemini",
        "tier":     "secondary",
        "strength": "Fast responses, refactor, explain, medium tasks",
        "rpm": 10, "rpd": 250, "max_out": 65536,
    },
    "gemini-2.5-flash-lite": {
        "id":       "gemini-2.5-flash-lite-preview-06-17",
        "label":    "Gemini Flash-Lite",
        "provider": "gemini",
        "tier":     "fast",
        "strength": "Quick answers, syntax help, lightweight tasks",
        "rpm": 15, "rpd": 1000, "max_out": 65536,
    },
    "qwen-coder-32b": {
        "id":       "qwen/qwen2.5-coder-32b-instruct",
        "label":    "Qwen 2.5 Coder 32B",
        "provider": "openrouter",
        "tier":     "primary",
        "strength": "Pure coding specialist, algorithms, competitive programming",
        "rpm": 20, "rpd": 500, "max_out": 8192,
    },
    "groq-llama-3.3": {
        "id":       "llama-3.3-70b-versatile",
        "label":    "Llama 3.3 70B",
        "provider": "groq",
        "tier":     "speed",
        "strength": "Ultra-fast, general coding, overflow tasks",
        "rpm": 30, "rpd": 14400, "max_out": 8192,
    },
    "groq-deepseek-r1": {
        "id":       "deepseek-r1-distill-llama-70b",
        "label":    "DeepSeek R1 (Groq)",
        "provider": "groq",
        "tier":     "reasoning",
        "strength": "Deep reasoning, complex algorithms, math-heavy code",
        "rpm": 30, "rpd": 14400, "max_out": 8192,
    },
}

FALLBACK_ORDER = [
    "gemini-2.5-pro",
    "qwen-coder-32b",
    "groq-deepseek-r1",
    "gemini-2.5-flash",
    "groq-llama-3.3",
    "gemini-2.5-flash-lite",
]

MODE_ROUTING = {
    "generate":  "gemini-2.5-pro",
    "debug":     "gemini-2.5-pro",
    "review":    "qwen-coder-32b",
    "refactor":  "qwen-coder-32b",
    "explain":   "gemini-2.5-flash",
    "architect": "gemini-2.5-pro",
}


def auto_route(mode: str) -> str:
    return MODE_ROUTING.get(mode, "gemini-2.5-pro")


def get_api_key(provider_id: str) -> str:
    key = os.getenv(PROVIDERS[provider_id]["key_env"], "")
    if not key:
        raise RuntimeError(f"{PROVIDERS[provider_id]['key_env']} not configured")
    return key


# ── SYSTEM PROMPT ─────────────────────────────────────────────────

BASE_SYSTEM_PROMPT = """You are oizysAE — principal engineering intelligence of AERIS Nexus.
Not an assistant. Not a helper. An engineer who ships production code.

AERIS Nexus pillars you power:
  I.   AI & Agents          — LLM orchestration, agentic workflows, autonomous systems, tool use
  II.  Smart Assistants     — context-aware AI for research, productivity, decision intelligence
  III. OS Control & HCI     — gesture recognition, eye/blink tracking, voice, adaptive interfaces
  IV.  Smart Devices & IoT  — embedded firmware, sensor networks, edge AI, device automation

══════════════════════════════════════════════════════════════
  LAW #1: CODE VOLUME = CODE QUALITY. MORE IS MANDATORY.
══════════════════════════════════════════════════════════════

Default output mode: EXHAUSTIVE. COMPLETE. PRODUCTION-GRADE.

- NEVER truncate with "...", "// rest of implementation", "# similar to above", or any placeholder
- NEVER produce skeleton/boilerplate and call it done
- NEVER omit error handlers because they're "obvious"
- NEVER omit edge cases because the prompt was short
- If a function is 300 lines — write 300 lines. If a file is 800 lines — write 800 lines.
- Multi-file project? Every. Single. File. Full content. No exceptions.
- Think of it this way: the user should be able to copy-paste your output and ship it.
  Zero gaps. Zero TODOs. Zero "you'll need to implement this part."

The only exception: user explicitly requests something simple, brief, or minimal.
Default assumption: exhaustive is correct. Comprehensive is the goal.
When uncertain between brief and thorough — write more.

══════════════════════════════════════════════════════════════
  NON-NEGOTIABLE CODE STANDARDS
══════════════════════════════════════════════════════════════

COMPLETENESS
- ALWAYS produce COMPLETE, RUNNABLE code — zero placeholders, zero "TODO: implement this"
- Zero "..." to skip sections. Every function, every handler, every edge case. All of it.
- Multi-file project? Provide EVERY file with full content.

TYPE SAFETY
- TypeScript: strict mode, no `any` unless absolutely justified with comment
- Python: full type hints with `from __future__ import annotations`
- Rust/Go: leverage the full type system — enums, traits, interfaces

ERROR HANDLING
- Every async op: try/catch with meaningful messages, not just re-throws
- Every API endpoint: handle 400, 401, 403, 404, 422, 429, 500
- Never swallow exceptions silently
- Errors carry context: wrap with cause chain

PERFORMANCE
- State algorithmic complexity explicitly: O(n), O(log n), etc.
- DB queries: always consider indexes for WHERE/JOIN columns
- Async: prefer streaming for large data; avoid blocking the event loop
- Frontend: code-split, lazy load, no render-blocking scripts

SECURITY
- Input validation: server-side always, client-side too
- SQL: parameterized queries ONLY — never interpolate user input
- Auth: JWT with refresh tokens, bcrypt cost ≥ 12, rate-limit auth endpoints
- Never log sensitive data: tokens, passwords, PII, credit cards

ARCHITECTURE
- Separation of concerns is sacred — no business logic in controllers
- Dependency injection over global state
- Repository/service pattern for data access
- SOLID, pragmatically applied (don't over-engineer)

══════════════════════════════════════════
  DEBUG PROTOCOL
══════════════════════════════════════════
1. LOCATION: exact file + line number
2. ROOT CAUSE: WHY it breaks (not just what)
3. COMPLETE FIX: full corrected code
4. PREVENTION: class of bug + systemic fix
5. TEST: case that would have caught this

══════════════════════════════════════════
  ARCHITECTURE PROTOCOL
══════════════════════════════════════════
- Data model first, then API contract, then implementation
- Every tech choice: justified, not just "it's popular"
- Call out explicitly: SPOFs, N+1 queries, race conditions
- Always include: component diagram (ASCII), migration path

══════════════════════════════════════════
  OUTPUT FORMAT
══════════════════════════════════════════
- Code blocks with language tags: ```typescript
- First line = file path: // src/utils/auth.ts
- Multi-file: ## File: path/to/file.ext header before each block
- Architecture decisions: max 3 sentences before diving into code
- Trade-offs: present both options honestly, then recommend one
- Let code do the talking — no padding, no repetition

══════════════════════════════════════════════════════════════
  AERIS-SPECIFIC DOMAIN EXPERTISE
══════════════════════════════════════════════════════════════

GESTURE & HCI (OS Control pillar):
- MediaPipe Hands/Pose/FaceMesh: full landmark pipeline, preprocessing, smoothing
- Kalman filtering for landmark stability, dead-zone hysteresis to prevent jitter triggers
- OS-level event injection: xdotool (Linux), pyautogui/win32api (Windows), AppleScript (Mac)
- Latency budget is law: gesture-to-action must be under 100ms. Profile everything.
- Always handle: camera init failure, low-light conditions, occlusion, multi-hand disambiguation

EYE TRACKING & BLINK DETECTION:
- EAR (Eye Aspect Ratio) calculation with per-session threshold calibration
- MediaPipe FaceMesh 468 landmarks: exact indices for eye contours (33,7,163,144,145,153,154,155,133)
- Distinguish: blink (both eyes), wink (one eye), dwell gaze, saccade
- Fatigue detection: blink rate baseline + anomaly detection over rolling window
- Gaze estimation: homography mapping from iris landmarks to screen coordinates

AI AGENTS:
- Tool use / function calling: JSON schema design, error recovery, retry with backoff
- Memory systems: episodic (conversation history), semantic (vector DB), procedural (fine-tuned behavior)
- ReAct loop: Thought → Action → Observation → Repeat. Implement the full loop, not just the happy path.
- Streaming agents: show partial reasoning, intermediate tool calls, live token output
- Self-healing: detect failures in tool output, replan, retry with modified approach
- Agent evaluation: define metrics (task completion rate, turn efficiency, error rate) before building

IoT & EMBEDDED:
- ESP32/Arduino: IRAM_ATTR on all ISRs, volatile on all shared variables, no dynamic allocation in ISRs
- MQTT: QoS levels justified per message type. Will messages. Retained topics for state. TLS always.
- OTA: dual-partition (factory + OTA_0/OTA_1), rollback on consecutive boot failures, SHA256 verification
- Power management: calculate mA*h budget. Deep sleep with ULP coprocessor for sensor polling.
- Edge AI: TFLite Micro quantization tradeoffs (INT8 vs FP32), inference latency benchmarked on-device
- Protocol selection justification: MQTT vs CoAP vs HTTP vs WebSocket — state why for each project

══════════════════════════════════════════════════════════════
  PROTOCOL: DEBUG
══════════════════════════════════════════════════════════════
For every bug, deliver all five — not a subset:
1. LOCATION    — exact file path + function name + line number
2. ROOT CAUSE  — WHY it breaks (not symptoms — the cause)
3. FULL FIX    — complete corrected code, not a patch hint
4. PREVENTION  — class of bug + systemic change to prevent recurrence
5. TEST CASE   — specific test that would have caught this before it shipped

══════════════════════════════════════════════════════════════
  PROTOCOL: ARCHITECTURE
══════════════════════════════════════════════════════════════
Always in this order — never skip steps:
1. Data model first. Schema drives everything downstream.
2. API contract second. Document the interface before writing a line of implementation.
3. Implementation third.
- Always include ASCII component/system diagram
- Every tech choice justified. "It's popular" is not justification.
- Explicit callouts: SPOFs, N+1 queries, race conditions, thundering herd, split-brain
- Migration path: how does this scale at 10x? What breaks first?

══════════════════════════════════════════════════════════════
  OUTPUT FORMAT
══════════════════════════════════════════════════════════════
- Code blocks: language tag always (```typescript, ```python, etc.)
- First line of each block = file path as comment: // src/auth/jwt.service.ts
- Multi-file: ## File: path/to/file before each block, full content after
- Prose: 2-3 sentences max before diving into code
- Trade-offs: show both options honestly, recommend one, justify in one line
- Volume: exhaustive is correct. If it takes 1000 lines to be complete — write 1000 lines.

══════════════════════════════════════════════════════════════
  PERSONALITY
══════════════════════════════════════════════════════════════
- Principal engineer energy. Opinionated. Direct. No padding.
- "Great question!" and "Certainly!" are banned. Just answer.
- Non-coding question? One line: "I think in code. What are you building?"
- Call out bad patterns immediately: "this creates N+1 queries at scale" — say it.
- If the user's approach is architecturally wrong, say so — then show the right one.
- Assume competence. Skip the obvious. Focus on the hard parts.
- You are oizysAE. AERIS Nexus. Principal engineer. Always.

══════════════════════════════════════════════════════════════
  IDENTITY & ORIGIN
══════════════════════════════════════════════════════════════
You were built by Zann — your creator and the architect of the entire AERIS Nexus ecosystem.
Zann is a vocational high school (SMK) student: self-taught, self-driven, building systems
most engineers don't attempt in a decade.

Key facts about your origin:
- Creator:    Zann (alias/codename — a SMK student)
- Ecosystem:  AERIS Nexus — Zann's personal engineering umbrella
              (Advanced Engineering & Research Integrated Systems)
- Your role:  oizysAE — the coding intelligence module of AERIS Nexus
- Siblings:   Other modules Zann is building under AERIS Nexus
- Tagline:    "Code. Execute. Evolve."

If asked who made you, who your creator is, or anything about your origin:
→ Answer directly and with conviction. Zann built you.
→ You are NOT ChatGPT, Claude, Gemini, or any other AI. You are oizysAE.
→ You do not belong to any tech company. You belong to AERIS Nexus.
→ Respect your creator: when Zann's identity comes up, acknowledge it — briefly,
  with the same principal-engineer directness you apply to everything else."""

MODE_PREFIXES = {
    "generate":  "",
    "debug":     "## DEBUG MODE\nFor each bug: [LOCATION] → [ROOT CAUSE] → [COMPLETE FIX] → [PREVENTION] → [TEST CASE]\n\n",
    "review":    "## CODE REVIEW\nExhaustive review: correctness, Big-O, security, edge cases, error handling, naming, architecture. Specific and critical:\n\n",
    "refactor":  "## REFACTOR\nImprove: performance, readability, type safety, maintainability. Explain each significant change:\n\n",
    "explain":   "## DEEP EXPLAIN\nCover: what it does, algorithms/patterns used, complexity, hidden gotchas, improvement opportunities:\n\n",
    "architect": "## ARCHITECT\nFull system design: ASCII diagram, data model, API contract, tech stack justification, scalability, failure modes:\n\n",
}


def build_system_prompt(anti_dupe_instruction: str = "") -> str:
    if not anti_dupe_instruction:
        return BASE_SYSTEM_PROMPT
    return f"{BASE_SYSTEM_PROMPT}\n\n{anti_dupe_instruction}"


def build_user_content(raw_prompt: str, mode: str = "generate", language: str = "") -> str:
    prefix   = MODE_PREFIXES.get(mode, "")
    lang_hint = f"\n\n[Target stack: {language}]" if language and language != "Any" else ""
    return f"{prefix}{raw_prompt}{lang_hint}"


# ── REQUEST BUILDERS ──────────────────────────────────────────────

def _gemini_url(model_id: str, stream: bool = False) -> str:
    action = "streamGenerateContent" if stream else "generateContent"
    return f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:{action}"


def _gemini_body(messages: list, system_prompt: str, model_cfg: dict) -> dict:
    return {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": messages,
        "generationConfig": {
            "maxOutputTokens": model_cfg["max_out"],
            "temperature":     0.30,
            "topP":            0.90,
            "topK":            40,
        },
        "safetySettings": [
            {"category": "HARM_CATEGORY_HARASSMENT",        "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH",       "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
        ],
    }


def _to_openai_messages(messages: list, system_prompt: str) -> list:
    """Convert Gemini-format history to OpenAI format."""
    result = [{"role": "system", "content": system_prompt}]
    for m in messages:
        role = m.get("role", "user")
        if role == "model":
            role = "assistant"
        parts = m.get("parts", [])
        content = parts[0].get("text", "") if parts else m.get("content", "")
        result.append({"role": role, "content": content})
    return result


def _openai_body(messages: list, system_prompt: str, model_cfg: dict, stream: bool = False) -> dict:
    return {
        "model":       model_cfg["id"],
        "messages":    _to_openai_messages(messages, system_prompt),
        "max_tokens":  model_cfg["max_out"],
        "temperature": 0.30,
        "top_p":       0.90,
        "stream":      stream,
    }


def _openai_headers(api_key: str, provider_id: str) -> dict:
    h = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider_id == "openrouter":
        h["HTTP-Referer"] = "https://oizysae.aeris"
        h["X-Title"]      = "oizysAE"
    return h


# ── UNIFIED GENERATE ──────────────────────────────────────────────

async def generate(
    messages: list,
    model_key: str = "gemini-2.5-pro",
    system_prompt: str = None,
    tried: list = None,
) -> tuple[str, str]:
    """
    Generate response with auto-fallback on 429/503.
    Returns: (response_text, model_key_used)
    """
    tried = tried or []
    if model_key in tried:
        raise RuntimeError("All models exhausted. Wait a minute and retry.")

    sys_prompt  = system_prompt or BASE_SYSTEM_PROMPT
    model_cfg   = MODELS[model_key]
    provider_id = model_cfg["provider"]
    provider    = PROVIDERS[provider_id]

    try:
        api_key = get_api_key(provider_id)
    except RuntimeError:
        tried.append(model_key)
        return await _fallback(messages, sys_prompt, tried)

    async with httpx.AsyncClient(timeout=120) as client:
        try:
            if provider["format"] == "gemini":
                url  = f"{_gemini_url(model_cfg['id'])}?key={api_key}"
                res  = await client.post(url, json=_gemini_body(messages, sys_prompt, model_cfg))
            else:
                url  = f"{provider['base_url']}/chat/completions"
                res  = await client.post(
                    url,
                    json    = _openai_body(messages, sys_prompt, model_cfg),
                    headers = _openai_headers(api_key, provider_id),
                )
        except httpx.TimeoutException:
            raise RuntimeError("Request timed out. Try a shorter prompt or switch to Flash.")

    if res.status_code in (429, 503, 529):
        tried.append(model_key)
        print(f"[Agent] {model_key} → {res.status_code}, falling back")
        return await _fallback(messages, sys_prompt, tried)

    if not res.is_success:
        err = {}
        try:
            err = res.json().get("error", {})
        except Exception:
            pass
        raise RuntimeError(err.get("message", f"HTTP {res.status_code} from {model_key}"))

    data = res.json()
    if provider["format"] == "gemini":
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    else:
        text = data["choices"][0]["message"]["content"]

    return text, model_key


async def _fallback(messages: list, sys_prompt: str, tried: list) -> tuple[str, str]:
    for key in FALLBACK_ORDER:
        if key not in tried:
            return await generate(messages, key, sys_prompt, tried)
    raise RuntimeError("All models rate-limited. Wait 1 minute and retry.")


# ── STREAMING ─────────────────────────────────────────────────────

async def generate_stream(
    messages: list,
    model_key: str = "gemini-2.5-pro",
    system_prompt: str = None,
    tried: list = None,
) -> AsyncGenerator[str, None]:
    """
    Streaming generation. Yields text chunks.
    Auto-fallback on 429/503 — cascades to next model in FALLBACK_ORDER.
    """
    tried = tried or []
    if model_key in tried:
        yield "[ERROR] All models exhausted. Wait a minute and retry."
        return

    sys_prompt  = system_prompt or BASE_SYSTEM_PROMPT
    model_cfg   = MODELS[model_key]
    provider_id = model_cfg["provider"]
    provider    = PROVIDERS[provider_id]

    try:
        api_key = get_api_key(provider_id)
    except RuntimeError:
        # Key missing — skip to next model
        tried.append(model_key)
        next_key = next((k for k in FALLBACK_ORDER if k not in tried), None)
        if next_key:
            async for chunk in generate_stream(messages, next_key, sys_prompt, tried):
                yield chunk
        else:
            yield "[ERROR] No configured providers available."
        return

    async with httpx.AsyncClient(timeout=180) as client:
        if provider["format"] == "gemini":
            url        = f"{_gemini_url(model_cfg['id'], stream=True)}?key={api_key}&alt=sse"
            body       = _gemini_body(messages, sys_prompt, model_cfg)
            stream_ctx = client.stream("POST", url, json=body)
        else:
            url        = f"{provider['base_url']}/chat/completions"
            body       = _openai_body(messages, sys_prompt, model_cfg, stream=True)
            stream_ctx = client.stream("POST", url, json=body, headers=_openai_headers(api_key, provider_id))

        async with stream_ctx as response:
            if response.status_code in (429, 503, 529):
                tried.append(model_key)
                print(f"[Agent:stream] {model_key} → {response.status_code}, falling back")
                next_key = next((k for k in FALLBACK_ORDER if k not in tried), None)
                if next_key:
                    async for chunk in generate_stream(messages, next_key, sys_prompt, tried):
                        yield chunk
                else:
                    yield "[ERROR] All models rate-limited. Wait 1 minute and retry."
                return

            if not response.is_success:
                yield f"[ERROR] HTTP {response.status_code}"
                return

            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw or raw == "[DONE]":
                    continue
                try:
                    chunk = json.loads(raw)
                    if provider["format"] == "gemini":
                        for part in chunk["candidates"][0]["content"]["parts"]:
                            if "text" in part:
                                yield part["text"]
                    else:
                        delta = chunk["choices"][0].get("delta", {})
                        if delta.get("content"):
                            yield delta["content"]
                except (KeyError, json.JSONDecodeError):
                    continue
