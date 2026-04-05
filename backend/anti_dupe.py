"""
oizysAE — Anti-Duplicate Semantic Engine v2.1
AERIS Core Module

v2.1 FIXES:
  [Fix 1] Early exit + embedding cache
           → Skip all processing if history empty
           → Cache embeddings for identical prompts (no double API call)

  [Fix 2] Two-layer explicit detection
           → Layer 1: regex (concrete: colors, fonts, tech, components)
           → Layer 2: keyword (abstract: "minimalis", "luxury", "brutalist")

  [Fix 3] Threshold raised + pattern cooldown + soft LOW tier
           → TIER_LOW: 0.65 → 0.70 (less false positive)
           → Pattern cooldown: banned 3x in a row → auto-release
           → LOW tier: soft suggestion only, not mandate

CORE PRINCIPLE:
  User's explicit requests are SACRED — anti-dupe never overrides them.
  Everything NOT explicitly requested MUST be different.
  Same prompt ≠ same output. Different prompt → no interference.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from collections import defaultdict

import httpx

from database import get_all_embeddings, get_global_embeddings, save_embedding

# ════════════════════════════════════════════════════════════════════
#  CONFIG & THRESHOLDS
# ════════════════════════════════════════════════════════════════════

EMBEDDING_MODEL = "text-embedding-004"
EMBEDDING_URL   = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{EMBEDDING_MODEL}:embedContent"
)

# FIX 3: Raised TIER_LOW from 0.65 → 0.70 to reduce false positives
TIER_CRITICAL = 0.93   # near-identical  → radical overhaul, zero mercy
TIER_HIGH     = 0.85   # very similar    → major divergence required
TIER_MEDIUM   = 0.75   # similar intent  → meaningful variation required
TIER_LOW      = 0.70   # loosely related → soft suggestion only (was 0.65)

# FIX 3: Pattern cooldown — if a pattern is banned this many times
# consecutively, release the ban (user probably always needs it)
PATTERN_COOLDOWN_LIMIT = 3

# FIX 1: In-memory embedding cache (prompt_hash → embedding vector)
# Prevents double-calling Gemini embedding API for identical prompts
_embedding_cache: dict[str, list[float]] = {}

# FIX 3: Track consecutive ban count per pattern key
# { pattern_name: ban_count }
_pattern_ban_counter: dict[str, int] = defaultdict(int)


# ════════════════════════════════════════════════════════════════════
#  FIX 1 — EARLY EXIT + EMBEDDING CACHE
# ════════════════════════════════════════════════════════════════════

def _prompt_hash(prompt: str) -> str:
    """SHA256 short hash of prompt text — used as cache key."""
    return hashlib.sha256(prompt.encode()).hexdigest()[:24]


async def embed_text(text: str, api_key: str) -> list[float]:
    """
    Embed text using Gemini text-embedding-004 (768-dim).
    FIX 1: Checks in-memory cache first — skips API call if identical prompt.
    Free tier: 1500 RPD.
    """
    key = _prompt_hash(text)

    # Cache hit → return immediately, no API call
    if key in _embedding_cache:
        print("[AntiDupe] Embedding cache hit — skipped API call")
        return _embedding_cache[key]

    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.post(
            f"{EMBEDDING_URL}?key={api_key}",
            json={
                "model":    f"models/{EMBEDDING_MODEL}",
                "content":  {"parts": [{"text": text[:8000]}]},
                "taskType": "SEMANTIC_SIMILARITY",
            },
        )
        res.raise_for_status()
        vector = res.json()["embedding"]["values"]

    # Store in cache (cap at 512 entries to avoid memory bloat)
    if len(_embedding_cache) >= 512:
        oldest = next(iter(_embedding_cache))
        del _embedding_cache[oldest]
    _embedding_cache[key] = vector

    return vector


# ════════════════════════════════════════════════════════════════════
#  PROMPT TYPE DETECTION
# ════════════════════════════════════════════════════════════════════

PROMPT_TYPE_SIGNALS: dict[str, list[str]] = {
    "ui_frontend": [
        "website", "web app", "webpage", "landing page", "portfolio",
        "dashboard", "ui", "ux", "interface", "frontend", "front-end",
        "html", "css", "react", "vue", "svelte", "next.js", "nuxt",
        "layout", "design", "navbar", "sidebar", "card", "button",
        "form", "modal", "component", "page", "responsive", "mobile",
        "animation", "transition", "hover", "theme", "dark mode",
        "light mode", "tailwind", "bootstrap", "chakra", "material ui",
        "admin panel", "login page", "hero section", "saas", "app ui",
    ],
    "algorithm": [
        "algorithm", "sort", "search", "tree", "graph", "dp",
        "dynamic programming", "recursion", "bfs", "dfs", "dijkstra",
        "binary search", "heap", "queue", "stack", "linked list",
        "leetcode", "hackerrank", "competitive", "data structure",
        "complexity", "big o", "optimize", "time complexity",
    ],
    "api_backend": [
        "api", "rest", "graphql", "endpoint", "backend", "server",
        "fastapi", "express", "django", "flask", "nest.js", "hono",
        "route", "middleware", "authentication", "jwt", "oauth",
        "microservice", "crud", "database", "orm", "prisma", "drizzle",
    ],
    "system_design": [
        "system design", "architecture", "scalable", "distributed",
        "microservices", "kafka", "redis", "cache", "load balancer",
        "cdn", "database design", "schema", "erd", "infrastructure",
        "docker", "kubernetes", "k8s", "ci/cd", "devops", "cloud",
    ],
    "script_tool": [
        "script", "cli", "tool", "automate", "bash", "python script",
        "utility", "parser", "scraper", "crawler", "bot", "cron",
    ],
}


def detect_prompt_type(prompt: str) -> str:
    """Classify prompt into domain type for targeted anti-dupe rules."""
    pl = prompt.lower()
    scores = {t: sum(1 for s in sigs if s in pl) for t, sigs in PROMPT_TYPE_SIGNALS.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "general"


# ════════════════════════════════════════════════════════════════════
#  FIX 2 — TWO-LAYER EXPLICIT REQUEST EXTRACTION
# ════════════════════════════════════════════════════════════════════

# Layer 1: Regex — concrete, specific user requests
EXPLICIT_MARKERS_REGEX: dict[str, list[str]] = {
    "colors": [
        r"\b(red|blue|green|yellow|purple|orange|pink|cyan|teal|black|white|gray|grey)\b",
        r"#[0-9a-fA-F]{3,6}",
        r"rgba?\([^)]+\)",
        r"\b(dark|light)\s+(mode|theme|scheme)\b",
    ],
    "layout": [
        r"\b(sidebar|navbar|header|footer|hero|grid|flex|split|two.?column|three.?column)\b",
        r"\b(centered|full.?width|full.?screen|sticky|fixed|floating)\b",
        r"\b(top|bottom|left|right)\s+(navigation|nav|bar|panel)\b",
    ],
    "components": [
        r"\b(modal|dropdown|accordion|carousel|slider|tabs|toast|tooltip|popover)\b",
        r"\b(table|chart|graph|form|input|button|badge|avatar|card|chip)\b",
        r"\b(infinite.?scroll|pagination|search\s+bar|filter|sort)\b",
    ],
    "typography": [
        r"\b(font|typeface|typography)\b.*?([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)",
        r"\b(monospace|mono|sans.?serif|serif)\b",
        r"(JetBrains|Fira Code|Inter|Roboto|Poppins|Syne|Orbitron|Geist)\b",
    ],
    "behavior": [
        r"\b(drag.?drop|swipe|pinch|zoom|parallax|sticky)\b",
        r"\b(real.?time|live|auto.?save|auto.?complete|auto.?suggest)\b",
        r"\b(undo|redo|versioning|collaboration|multiplayer)\b",
    ],
    "tech": [
        r"\b(react|vue|svelte|angular|solid|astro|htmx|alpine)\b",
        r"\b(tailwind|bootstrap|chakra|shadcn|radix|ant.?design|mantine)\b",
        r"\b(typescript|javascript|python|rust|go|java|php|kotlin)\b",
        r"\b(postgres|mysql|mongodb|sqlite|redis|supabase|firebase|planetscale)\b",
        r"\b(gsap|framer.?motion|three\.?js|anime\.?js|motion\.?one)\b",
    ],
}

# Layer 2: Abstract style keywords — harder to detect with regex
# FIX 2: These map to "style_preference" protected category
ABSTRACT_STYLE_KEYWORDS: dict[str, str] = {
    # Minimalism family
    "minimalis":    "minimalist",
    "minimalist":   "minimalist",
    "minimal":      "minimalist",
    "clean":        "minimalist",
    "simple":       "minimalist",
    "bare":         "minimalist",
    "stripped":     "minimalist",
    # Maximalism family
    "maximalist":   "maximalist",
    "bold":         "maximalist",
    "loud":         "maximalist",
    "rich":         "maximalist",
    "dense":        "maximalist",
    "busy":         "maximalist",
    # Aesthetic directions
    "modern":       "modern",
    "futuristic":   "futuristic",
    "cyberpunk":    "futuristic",
    "sci-fi":       "futuristic",
    "retro":        "retro",
    "vintage":      "retro",
    "oldschool":    "retro",
    "brutalist":    "brutalist",
    "brutal":       "brutalist",
    "raw":          "brutalist",
    "luxury":       "luxury",
    "premium":      "luxury",
    "elegant":      "luxury",
    "refined":      "luxury",
    "playful":      "playful",
    "fun":          "playful",
    "colorful":     "playful",
    "professional": "professional",
    "corporate":    "professional",
    "enterprise":   "professional",
    "editorial":    "editorial",
    "magazine":     "editorial",
    "artistic":     "artistic",
    "creative":     "artistic",
    "glassmorphism":"glassmorphism",
    "neumorphism":  "neumorphism",
    "flat":         "flat_design",
    "material":     "material_design",
    "dark":         "dark_theme",
    "light":        "light_theme",
    "neon":         "neon",
    "glow":         "neon",
    "pastel":       "pastel",
    "earthy":       "earth_tones",
    "monochrome":   "monochrome",
    "noir":         "monochrome",
}


def extract_explicit_requests(prompt: str) -> dict[str, list[str]]:
    """
    FIX 2: Two-layer extraction.
    Layer 1 → Regex for concrete elements (colors, tech, components, fonts)
    Layer 2 → Keyword scan for abstract style preferences
    Both layers feed into PROTECTED set — anti-dupe won't ban them.
    """
    found: dict[str, list[str]] = {}
    pl = prompt.lower()

    # ── Layer 1: Regex ────────────────────────────────────────────
    for category, patterns in EXPLICIT_MARKERS_REGEX.items():
        matches: list[str] = []
        for pat in patterns:
            hits = re.findall(pat, prompt, re.IGNORECASE)
            for h in hits:
                val = h if isinstance(h, str) else " ".join(h)
                if val.strip():
                    matches.append(val.strip().lower())
        if matches:
            found[category] = list(set(matches))

    # ── Layer 2: Abstract style keywords ─────────────────────────
    style_prefs: list[str] = []
    for keyword, canonical in ABSTRACT_STYLE_KEYWORDS.items():
        # Word boundary check to avoid partial matches
        if re.search(rf"\b{re.escape(keyword)}\b", pl):
            style_prefs.append(canonical)

    if style_prefs:
        found["style_preference"] = list(set(style_prefs))

    return found


def format_explicit_protection(explicit: dict[str, list[str]]) -> str:
    """Format protected elements into readable instruction block."""
    if not explicit:
        return ""
    lines = ["PROTECTED — user explicitly requested these (do NOT change them):"]
    for cat, items in explicit.items():
        lines.append(f"  [+] {cat}: {', '.join(items)}")
    return "\n".join(lines)


# ════════════════════════════════════════════════════════════════════
#  PATTERN EXTRACTION (code + UI)
# ════════════════════════════════════════════════════════════════════

CODE_PATTERNS: dict[str, str] = {
    "python":      r"(?:import\s+\w|def\s+\w|class\s+\w.*:)",
    "typescript":  r"(?::\s*(?:string|number|boolean|void|any)|interface\s+\w|type\s+\w+=)",
    "javascript":  r"(?:const|let|var)\s+\w+\s*=",
    "rust":        r"(?:fn\s+\w+|let\s+mut|impl\s+\w|use\s+std)",
    "go":          r"(?:func\s+\w+|:=|package\s+main)",
    "react":       r"(?:import\s+React|useState|useEffect|JSX\.Element|<[A-Z]\w+)",
    "vue":         r"(?:defineComponent|ref\(|reactive\(|<template>|setup\(\))",
    "svelte":      r"(?:<script>.*export|writable\(|svelte:|on:click)",
    "fastapi":     r"(?:from fastapi|@app\.(?:get|post)|APIRouter)",
    "express":     r"(?:require.*express|app\.(?:get|post|use)|router\.)",
    "nextjs":      r"(?:import.*next|getServerSideProps|NextPage|app/page)",
    "django":      r"(?:from django|urlpatterns|models\.Model)",
    "flask":       r"(?:from flask|@app\.route|Flask\(__name__\))",
    "async_await": r"(?:async def|await\s+\w|async function|Promise\.)",
    "class_based": r"(?:class\s+\w+.*:|\bclass\b.*\{|constructor\()",
    "functional":  r"(?:\.map\(|\.filter\(|\.reduce\(|lambda\s+\w)",
    "rest_api":    r"(?:GET|POST|PUT|DELETE|PATCH|/api/|endpoint)",
    "graphql":     r"(?:GraphQL|gql`|resolvers|typeDefs)",
    "websocket":   r"(?:WebSocket|socket\.on|socket\.emit)",
    "sql":         r"(?:SELECT\s+\w|CREATE TABLE|INSERT INTO|JOIN\s+\w)",
    "jwt":         r"(?:jwt|Bearer\s+token|sign\(|verify\()",
    "redis":       r"(?:redis|\.setex\(|\.get\(.*key|CACHE)",
    "mongodb":     r"(?:mongoose|MongoClient|\.find\(|ObjectId)",
    "linked_list": r"(?:ListNode|next\s*=\s*None|head\.next)",
    "tree":        r"(?:TreeNode|left\s*=\s*None|right\s*=\s*None)",
    "heap":        r"(?:heapq|heappush|heappop|MinHeap|MaxHeap)",
    "graph":       r"(?:adjacency|BFS|DFS|visited\s*=|neighbors)",
}

UI_PATTERNS: dict[str, str] = {
    "layout_sidebar":        r"(?:sidebar|side-nav|drawer|side\s+navigation)",
    "layout_navbar_top":     r"(?:navbar|nav-top|top-nav|header\s+nav)",
    "layout_hero":           r"(?:hero|banner|jumbotron|above.fold)",
    "layout_grid_cards":     r"(?:card-grid|grid.*card|masonry|bento)",
    "layout_split":          r"(?:split-screen|two-col|half.*half|side-by-side)",
    "layout_centered":       r"(?:centered.*layout|mx-auto.*flex|justify.*center.*flex)",
    "layout_fullscreen":     r"(?:fullscreen|full-height|100vh|min-h-screen)",
    "layout_sticky":         r"(?:sticky|fixed.*top|position.*sticky)",
    "color_dark":            r"(?:#0[0-3]|#1[0-5]|bg-gray-9|bg-slate-9|bg-zinc-9)",
    "color_light":           r"(?:#f[5-9ef]|bg-white|bg-gray-[12]|bg-slate-[12])",
    "color_gradient":        r"(?:linear-gradient|radial-gradient|gradient-to|from-.*to-)",
    "color_glassmorphism":   r"(?:backdrop-filter|bg.*\/\d+|blur|frosted)",
    "color_neon":            r"(?:neon|text-shadow.*#|drop-shadow.*#|glow)",
    "color_monochrome":      r"(?:grayscale|black.*white|monochrom)",
    "typo_mono":             r"(?:font-mono|JetBrains|Fira Code|monospace)",
    "typo_serif":            r"(?:font-serif|Georgia|Playfair|Merriweather)",
    "typo_display":          r"(?:Orbitron|Space Grotesk|Syne|Raleway|display.*font)",
    "typo_system":           r"(?:system-ui|Inter|font-sans|-apple-system)",
    "interaction_hover_scale": r"(?:hover.*scale|scale.*hover|hover:scale)",
    "interaction_hover_color": r"(?:hover.*bg-|hover.*text-|hover.*color)",
    "interaction_modal":       r"(?:modal|dialog|overlay.*click|open.*modal)",
    "interaction_dropdown":    r"(?:dropdown|select.*open|menu.*toggle|popover)",
    "interaction_slide":       r"(?:slide.*in|translateX|slide-down|slideIn)",
    "interaction_fade":        r"(?:fade.*in|opacity.*0.*1|fadeIn|transition.*opacity)",
    "interaction_scroll_trig": r"(?:scroll.*trigger|IntersectionObserver|on.*scroll|aos)",
    "interaction_drag":        r"(?:drag|draggable|ondrag|DnD|useDrag)",
    "anim_css":                r"(?:@keyframes|animation:|transition:|transform:)",
    "anim_gsap":               r"(?:gsap|TweenMax|ScrollTrigger|timeline\(\))",
    "anim_framer":             r"(?:framer.motion|motion\.|useAnimation|AnimatePresence)",
    "anim_threejs":            r"(?:THREE\.|three\.js|WebGLRenderer|Scene\(\))",
    "anim_canvas":             r"(?:canvas|getContext|requestAnimationFrame|ctx\.)",
    "comp_table":              r"(?:<table|DataTable|TanStack|react-table)",
    "comp_chart":              r"(?:recharts|chart\.js|d3\.|Victory|echarts)",
    "comp_form_steps":         r"(?:step.*form|multi.*step|wizard|stepper)",
    "comp_kanban":             r"(?:kanban|board.*column|drag.*column)",
}

LAYOUT_ALTERNATIVES = {
    "layout_sidebar":     ["full-width with floating nav", "split-screen", "bottom tab bar", "inline section nav"],
    "layout_navbar_top":  ["side rail navigation", "bottom bar", "floating pill nav", "no-nav / anchor links"],
    "layout_hero":        ["inline content start (no hero)", "split layout intro", "video background", "terminal/typing intro"],
    "layout_grid_cards":  ["list-based timeline", "magazine editorial layout", "table layout", "accordion list"],
    "layout_split":       ["stacked single column", "asymmetric grid", "masonry", "tabbed views"],
    "layout_centered":    ["left-aligned flush", "right-heavy asymmetric", "magazine offset", "full-bleed"],
    "layout_fullscreen":  ["content-height sections", "windowed boxed layout", "scroll-per-section"],
}

INTERACTION_ALTERNATIVES = {
    "interaction_modal":       ["inline expansion", "slide-out drawer", "page transition", "inline accordion"],
    "interaction_dropdown":    ["radio group inline", "segmented control", "slide panel", "chip multiselect"],
    "interaction_hover_scale": ["hover color shift", "hover reveal overlay", "hover border glow", "hover underline"],
    "interaction_fade":        ["slide-in", "scale-up", "clip-path reveal", "blur-to-sharp"],
    "interaction_scroll_trig": ["click-to-reveal", "tab-based reveal", "step wizard", "sticky progress bar"],
}

COLOR_ALTERNATIVES = {
    "color_dark":          ["light neutral", "warm cream", "cool off-white", "colored light bg"],
    "color_light":         ["deep dark", "dark navy", "charcoal", "near-black slate"],
    "color_gradient":      ["flat solid", "duotone", "texture-based", "bordered ghost"],
    "color_glassmorphism": ["solid opaque cards", "outlined ghost cards", "elevated hard shadow", "flat minimal"],
    "color_neon":          ["muted earth tones", "pastel palette", "monochrome", "natural desaturated"],
}


def extract_patterns(code_text: str, prompt_type: str = "general") -> list[str]:
    """Detect code + UI patterns in generated output."""
    detected: list[str] = []
    for name, pat in CODE_PATTERNS.items():
        if re.search(pat, code_text, re.IGNORECASE):
            detected.append(name)
    if prompt_type == "ui_frontend":
        for name, pat in UI_PATTERNS.items():
            if re.search(pat, code_text, re.IGNORECASE):
                detected.append(name)
    return detected


def summarize_response(response: str, prompt_type: str = "general") -> str:
    lang_match  = re.search(r"```(\w+)", response)
    lang        = lang_match.group(1) if lang_match else "code"
    heading     = re.search(r"^#+\s*(.+)$", response, re.MULTILINE)
    first_line  = (heading.group(1) if heading else response[:100]).strip()
    patterns    = extract_patterns(response, prompt_type)
    pattern_str = ", ".join(patterns[:6]) if patterns else "generic"
    return f"[{lang}|{prompt_type}] {first_line[:70]} — {pattern_str}"


# ════════════════════════════════════════════════════════════════════
#  COSINE SIMILARITY
# ════════════════════════════════════════════════════════════════════

def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot   = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def find_similar_prompts(
    embedding: list[float],
    history:   list[dict],
    threshold: float = TIER_MEDIUM,
) -> list[dict]:
    """Compare embedding against history. Returns matches sorted by similarity."""
    results = []
    for entry in history:
        stored = entry.get("embedding")
        if not stored:
            continue
        sim = cosine_similarity(embedding, stored)
        if sim >= threshold:
            results.append({**entry, "similarity": round(sim, 4)})
    results.sort(key=lambda x: x["similarity"], reverse=True)
    return results


# ════════════════════════════════════════════════════════════════════
#  FIX 3 — PATTERN COOLDOWN
# ════════════════════════════════════════════════════════════════════

def _apply_cooldown_filter(patterns: list[str]) -> tuple[list[str], list[str]]:
    """
    FIX 3: Pattern cooldown system.
    If a pattern has been banned PATTERN_COOLDOWN_LIMIT times in a row,
    release it — user probably always needs it, banning it is false positive.

    Returns: (active_bans, released_patterns)
    """
    active:   list[str] = []
    released: list[str] = []

    for p in patterns:
        count = _pattern_ban_counter[p]
        if count >= PATTERN_COOLDOWN_LIMIT:
            # Auto-release: reset counter, don't ban
            _pattern_ban_counter[p] = 0
            released.append(p)
        else:
            _pattern_ban_counter[p] += 1
            active.append(p)

    return active, released


def _reset_unused_ban_counters(all_patterns: list[str], used_patterns: list[str]) -> None:
    """Reset ban counter for patterns that weren't banned this round."""
    for p in all_patterns:
        if p not in used_patterns:
            _pattern_ban_counter[p] = 0


# ════════════════════════════════════════════════════════════════════
#  DIVERSITY INSTRUCTION BUILDER
# ════════════════════════════════════════════════════════════════════

def _build_ui_forbidden_block(
    ui_used:   list[str],
    explicit:  dict[str, list[str]],
) -> str:
    """Build targeted UI diversity rules. Respects explicit protection."""
    protected = {v for items in explicit.values() for v in items}

    # FIX 3: Apply cooldown filter before building bans
    active_ui, released_ui = _apply_cooldown_filter(
        [p for p in ui_used if p.lower() not in protected]
    )

    lines: list[str] = []

    if released_ui:
        lines.append(f"  ℹ Released from ban (used too consistently — user likely needs): {', '.join(released_ui)}")

    forbidden_layouts = [p for p in active_ui if p.startswith("layout_")]
    forbidden_colors  = [p for p in active_ui if p.startswith("color_")]
    forbidden_typos   = [p for p in active_ui if p.startswith("typo_")]
    forbidden_inters  = [p for p in active_ui if p.startswith("interaction_")]
    forbidden_anims   = [p for p in active_ui if p.startswith("anim_")]
    forbidden_comps   = [p for p in active_ui if p.startswith("comp_")]

    if forbidden_layouts:
        alts = []
        for fl in forbidden_layouts:
            alts.extend(LAYOUT_ALTERNATIVES.get(fl, []))
        lines.append(f"  [-] LAYOUT: avoid {', '.join(forbidden_layouts)}")
        if alts:
            lines.append(f"    → alternatives: {', '.join(alts[:4])}")

    if forbidden_colors:
        alts = []
        for fc in forbidden_colors:
            alts.extend(COLOR_ALTERNATIVES.get(fc, []))
        lines.append(f"  [-] COLOR: avoid {', '.join(forbidden_colors)}")
        if alts:
            lines.append(f"    → alternatives: {', '.join(alts[:3])}")

    if forbidden_typos:
        lines.append(f"  [-] TYPOGRAPHY: avoid {', '.join(forbidden_typos)} → use a different type category")

    if forbidden_inters:
        alts = []
        for fi in forbidden_inters:
            alts.extend(INTERACTION_ALTERNATIVES.get(fi, []))
        lines.append(f"  [-] INTERACTION: avoid {', '.join(forbidden_inters)}")
        if alts:
            lines.append(f"    → alternatives: {', '.join(alts[:3])}")

    if forbidden_anims:
        lines.append(f"  [-] ANIMATION: avoid {', '.join(forbidden_anims)} → pick a different library/technique")

    if forbidden_comps:
        lines.append(f"  [-] COMPONENTS: avoid repeating {', '.join(forbidden_comps)}")

    return "\n".join(lines) if lines else "  All UI dimensions are fresh — push for something genuinely different."


def build_diversity_instruction(
    similar_entries:   list[dict],
    prompt_type:       str = "general",
    explicit_requests: dict | None = None,
) -> str:
    """
    Build targeted anti-duplicate instruction to inject into system prompt.

    Applies:
      - Tier-based enforcement (CRITICAL / HIGH / MEDIUM / LOW)
      - FIX 2: Protection of explicitly requested elements (Layer 1 + 2)
      - FIX 3: Pattern cooldown (auto-release over-banned patterns)
      - FIX 3: LOW tier → soft suggestion only, not mandate
      - Self-check mandate (all tiers)
    """
    if not similar_entries:
        return ""

    explicit = explicit_requests or {}
    top      = similar_entries[0]
    sim      = top["similarity"]

    # ── Collect history ───────────────────────────────────────────
    all_patterns: set[str] = set()
    past_summaries: list[str] = []
    for entry in similar_entries[:5]:
        all_patterns.update(entry.get("patterns_used", []))
        s = entry.get("response_summary")
        if s:
            past_summaries.append(f"    [{entry['similarity']:.0%}] {s}")

    past_block = "\n".join(past_summaries) if past_summaries else "    (similar output generated previously)"
    used_list  = sorted(all_patterns)

    # ── Determine tier ────────────────────────────────────────────
    if sim >= TIER_CRITICAL:
        tier_name  = "CRITICAL"
        tier_emoji = "[CRITICAL]"
        is_mandate = True
        core_demand = (
            "NEAR-IDENTICAL to a previous output. "
            "Radical reimplementation is MANDATORY. "
            "The result must feel like a completely different product — "
            "different structure, different visual language, different code architecture. "
            "Zero recognizable overlap (except explicitly protected elements)."
        )
    elif sim >= TIER_HIGH:
        tier_name  = "HIGH"
        tier_emoji = "[HIGH]"
        is_mandate = True
        core_demand = (
            "HIGHLY SIMILAR to a previous output. "
            "Major divergence required across all unprotected dimensions. "
            "Must clearly look, feel, and function differently."
        )
    elif sim >= TIER_MEDIUM:
        tier_name  = "MEDIUM"
        tier_emoji = "[MEDIUM]"
        is_mandate = True
        core_demand = (
            "SIMILAR to a previous output. "
            "Meaningful variation required — different approach, "
            "different visual style, different interaction model."
        )
    else:
        # FIX 3: LOW tier → soft suggestion only
        tier_name  = "LOW"
        tier_emoji = "[LOW]"
        is_mandate = False
        core_demand = (
            "Loosely related to a previous output. "
            "Where natural and appropriate, prefer a fresh perspective. "
            "This is a SUGGESTION — do not sacrifice quality or correctness for diversity."
        )

    # ── Protection block ──────────────────────────────────────────
    protection_block   = format_explicit_protection(explicit)
    protection_section = (
        f"\n{protection_block}\n"
        if protection_block
        else "\n  (No explicit user constraints — full creative freedom on all dimensions.)\n"
    )

    # ── Separate code vs UI patterns ──────────────────────────────
    protected_vals  = {v for items in explicit.values() for v in items}
    code_used       = [p for p in used_list if p in CODE_PATTERNS]
    ui_used         = [p for p in used_list if p in UI_PATTERNS]
    code_forbidden  = [p for p in code_used if p.lower() not in protected_vals]

    # FIX 3: Apply cooldown to code patterns too
    active_code, released_code = _apply_cooldown_filter(code_forbidden)
    _reset_unused_ban_counters(list(CODE_PATTERNS.keys()), code_forbidden)

    code_forbidden_str = ", ".join(active_code) if active_code else "(none recorded)"
    released_code_str  = f"\n  ℹ Released code patterns: {', '.join(released_code)}" if released_code else ""

    # ── Domain-specific rules ─────────────────────────────────────
    mandate_word = "MUST" if is_mandate else "PREFER"

    if prompt_type == "ui_frontend":
        ui_block = _build_ui_forbidden_block(ui_used, explicit)
        domain_section = f"""
── UI/UX RULES ──────────────────────────────────────────────────────
{ui_block}

LAYOUT {mandate_word}:
  1. {mandate_word} NOT replicate layout structure from previous outputs
  2. Change spacing rhythm, alignment axis, and section flow
  3. Page {mandate_word} feel spatially different — not just recolored
  4. {mandate_word} differ in nav position, content flow, and visual hierarchy

INTERACTION {mandate_word}:
  1. Use a different primary interaction model
  2. Change user flow direction (step → single-page → progressive → etc)
  3. Different hover/focus/active state behaviors
  4. Button positions and CTAs {mandate_word} differ

CODE STRUCTURE {mandate_word}:
  1. Reorganize component hierarchy
  2. Use different state management approach
  3. Different naming conventions for components and event handlers
"""
    elif prompt_type == "algorithm":
        domain_section = f"""
── ALGORITHM RULES ──────────────────────────────────────────────────
  1. {mandate_word} NOT use the same algorithm approach (iterative ↔ recursive, top-down ↔ bottom-up)
  2. {mandate_word} use a different primary data structure
  3. Vary the space/time trade-off direction where possible
  4. Use different variable naming and loop structure
  5. Consider a different language implementation if flexible
"""
    elif prompt_type == "api_backend":
        domain_section = f"""
── BACKEND RULES ────────────────────────────────────────────────────
  1. {mandate_word} NOT use the same framework or library
  2. Change authentication approach where applicable
  3. Use different error handling pattern
  4. Different route organization and middleware chain
  5. Different data access pattern (ORM ↔ query builder ↔ raw ↔ repository)
"""
    elif prompt_type == "system_design":
        domain_section = f"""
── SYSTEM DESIGN RULES ──────────────────────────────────────────────
  1. {mandate_word} NOT replicate the same architectural style
  2. Different trade-off decisions (consistency ↔ availability ↔ partition tolerance)
  3. Use different primary infrastructure choices
  4. Different data flow and communication patterns
"""
    else:
        domain_section = f"""
── GENERAL CODE RULES ───────────────────────────────────────────────
  1. {mandate_word} NOT use the same architectural pattern
  2. Change code organization and module structure
  3. Use different naming conventions and abstraction levels
  4. Approach the problem from a genuinely different angle
"""

    # ── Self-check (all tiers, wording adjusts for LOW) ──────────
    if is_mandate:
        self_check = """
── MANDATORY SELF-CHECK (before finalizing) ─────────────────────────
Ask yourself:
  □ Does this LOOK like a template I've generated before?
  □ Does the UI/UX FEEL similar to a previous output?
  □ Am I reusing the same layout skeleton?
  □ Same color approach, font style, or spacing rhythm?
  □ Same interactions or animations?
  □ Same code structure or architectural pattern?

If ANY is YES → restructure before responding.
Goal: same function, same request → completely different experience.
"""
    else:
        self_check = """
── SOFT SELF-CHECK ───────────────────────────────────────────────────
If it's easy and natural to differentiate from past outputs, do so.
Do NOT sacrifice correctness or quality just to be different.
"""

    # ── Assemble ──────────────────────────────────────────────────
    instruction = f"""
{'═' * 62}
  {tier_emoji} ANTI-DUPLICATE — {tier_name} (similarity: {sim:.1%})
{'═' * 62}

PREVIOUS SIMILAR OUTPUT(S):
{past_block}

Previously used code patterns: {code_forbidden_str}{released_code_str}

DIRECTIVE:
{core_demand}
{protection_section}
{domain_section}
{self_check}
{'═' * 62}
""".strip()

    return instruction


# ════════════════════════════════════════════════════════════════════
#  MAIN PIPELINE
# ════════════════════════════════════════════════════════════════════

async def check_and_build_instruction(
    prompt:       str,
    session_id:   str,
    api_key:      str,
    global_scope: bool = True,
) -> tuple[str, list[float]]:
    """
    Full anti-dupe pipeline:
      1. Classify prompt type
      2. Extract explicit user requests (Layer 1 regex + Layer 2 keywords)
      3. FIX 1: Load history FIRST — early exit if empty (skip embedding)
      4. Embed prompt (with cache)
      5. Find similar past prompts (threshold: TIER_LOW = 0.70)
      6. Build tiered diversity instruction

    Returns: (instruction_str, embedding_vector)
    """
    # Step 1: classify + extract (cheap, no API)
    prompt_type       = detect_prompt_type(prompt)
    explicit_requests = extract_explicit_requests(prompt)
    print(f"[AntiDupe] type={prompt_type} | explicit={list(explicit_requests.keys())}")

    # FIX 1: Load history before embedding
    # If history is empty, skip embedding API call entirely
    history = get_global_embeddings(300) if global_scope else get_all_embeddings(session_id)
    if not history:
        print("[AntiDupe] History empty — skipping embedding, no check needed")
        # Still need embedding for storage later, but defer to store_prompt_result
        try:
            embedding = await embed_text(prompt, api_key)
        except Exception as e:
            print(f"[AntiDupe] Embed failed: {e}")
            return "", []
        return "", embedding

    # Step 2: embed (cached if same prompt)
    try:
        embedding = await embed_text(prompt, api_key)
    except Exception as e:
        print(f"[AntiDupe] Embed failed: {e} — skipping check")
        return "", []

    # Step 3: find similar (FIX 3: threshold = 0.70, up from 0.65)
    similar = find_similar_prompts(embedding, history, threshold=TIER_LOW)

    if not similar:
        print("[AntiDupe] No similar prompts found")
        return "", embedding

    # Step 4: build instruction
    instruction = build_diversity_instruction(
        similar_entries   = similar,
        prompt_type       = prompt_type,
        explicit_requests = explicit_requests,
    )

    print(f"[AntiDupe] {len(similar)} match(es) | top={similar[0]['similarity']:.2%} | tier={'CRITICAL' if similar[0]['similarity'] >= TIER_CRITICAL else 'HIGH' if similar[0]['similarity'] >= TIER_HIGH else 'MEDIUM' if similar[0]['similarity'] >= TIER_MEDIUM else 'LOW'}")
    return instruction, embedding


def store_prompt_result(
    session_id: str,
    prompt:     str,
    response:   str,
    embedding:  list[float],
) -> None:
    """
    Persist prompt embedding + response metadata after generation.
    Called after every successful AI response.
    """
    if not embedding:
        return

    prompt_type = detect_prompt_type(prompt)
    prompt_hash = _prompt_hash(prompt)
    summary     = summarize_response(response, prompt_type)
    patterns    = extract_patterns(response, prompt_type)

    save_embedding(
        session_id       = session_id,
        prompt_hash      = prompt_hash,
        prompt_text      = prompt[:500],
        embedding        = embedding,
        response_summary = summary,
        patterns_used    = patterns,
    )
    print(f"[AntiDupe] Stored | type={prompt_type} | patterns={patterns[:6]}")
