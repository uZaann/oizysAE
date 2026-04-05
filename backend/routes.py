"""
oizysAE — API Routes v1.0.0
All /api/* endpoints. Multi-provider aware.
"""

import os
import time
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent import (
    MODELS,
    PROVIDERS,
    auto_route,
    build_system_prompt,
    build_user_content,
    generate,
    generate_stream,
    get_api_key,
)
from anti_dupe import check_and_build_instruction, store_prompt_result
from database import (
    create_session,
    delete_session,
    get_messages,
    get_sessions,
    save_message,
)

router = APIRouter()


# ── REQUEST MODELS ────────────────────────────────────────────────

class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    prompt:     str
    mode:       str = "generate"
    language:   str = ""
    model:      str = "auto"   # "auto" = use MODE_ROUTING
    stream:     bool = False


class SessionCreateRequest(BaseModel):
    model: str = "gemini-2.5-pro"
    label: Optional[str] = None


# ── HELPERS ───────────────────────────────────────────────────────

def resolve_model(req_model: str, mode: str) -> str:
    """Resolve 'auto' to the best model for the given mode."""
    if req_model == "auto":
        return auto_route(mode)
    if req_model not in MODELS:
        return auto_route(mode)
    return req_model


def get_gemini_key() -> str:
    """Get Gemini key for embedding (anti-dupe). Falls back gracefully."""
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY not set.")
    return key


def build_gemini_history(db_messages: list) -> list:
    return [
        {"role": m["role"], "parts": [{"text": m["content"]}]}
        for m in db_messages
    ]


# ── STATUS ────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    keys_status = {}
    for pid, p in PROVIDERS.items():
        keys_status[pid] = bool(os.getenv(p["key_env"], ""))

    return {
        "status":    "ok",
        "timestamp": int(time.time()),
        "version":   "1.0.0",
        "providers": keys_status,
    }


@router.get("/models")
async def list_models():
    return {"models": MODELS}


@router.get("/providers")
async def list_providers():
    result = {}
    for pid, p in PROVIDERS.items():
        result[pid] = {
            "configured": bool(os.getenv(p["key_env"], "")),
            "format":     p["format"],
        }
    return {"providers": result}


# ── SESSIONS ─────────────────────────────────────────────────────

@router.get("/sessions")
async def list_sessions():
    return {"sessions": get_sessions()}


@router.post("/sessions")
async def new_session(req: SessionCreateRequest):
    session_id = str(uuid.uuid4())
    session    = create_session(session_id, req.model, req.label)
    return {"session": session}


@router.delete("/sessions/{session_id}")
async def remove_session(session_id: str):
    delete_session(session_id)
    return {"ok": True}


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(session_id: str, limit: int = 20):
    return {"messages": get_messages(session_id, limit)}


# ── CHAT (non-streaming) ──────────────────────────────────────────

@router.post("/chat")
async def chat(req: ChatRequest):
    model_key  = resolve_model(req.model, req.mode)
    session_id = req.session_id or str(uuid.uuid4())

    create_session(session_id, model_key)

    # Anti-duplicate check (uses Gemini embedding — fallback if key missing)
    try:
        gemini_key = get_gemini_key()
        anti_dupe_instruction, embedding = await check_and_build_instruction(
            prompt       = req.prompt,
            session_id   = session_id,
            api_key      = gemini_key,
            global_scope = True,
        )
    except HTTPException:
        anti_dupe_instruction, embedding = "", []

    system_prompt = build_system_prompt(anti_dupe_instruction)
    user_content  = build_user_content(req.prompt, req.mode, req.language)

    db_messages = get_messages(session_id, limit=10)
    history     = build_gemini_history(db_messages)
    history.append({"role": "user", "parts": [{"text": user_content}]})

    try:
        response_text, model_used = await generate(
            messages      = history,
            model_key     = model_key,
            system_prompt = system_prompt,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=429, detail=str(e))

    save_message(session_id, "user",  user_content, req.mode, req.language)
    save_message(session_id, "model", response_text)
    store_prompt_result(session_id, req.prompt, response_text, embedding)

    return {
        "session_id":        session_id,
        "response":          response_text,
        "model_used":        model_used,
        "model_label":       MODELS[model_used]["label"],
        "anti_dupe_applied": bool(anti_dupe_instruction),
    }


# ── CHAT (streaming) ─────────────────────────────────────────────

@router.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    model_key  = resolve_model(req.model, req.mode)
    session_id = req.session_id or str(uuid.uuid4())

    create_session(session_id, model_key)

    try:
        gemini_key = get_gemini_key()
        anti_dupe_instruction, embedding = await check_and_build_instruction(
            prompt       = req.prompt,
            session_id   = session_id,
            api_key      = gemini_key,
            global_scope = True,
        )
    except HTTPException:
        anti_dupe_instruction, embedding = "", []

    system_prompt = build_system_prompt(anti_dupe_instruction)
    user_content  = build_user_content(req.prompt, req.mode, req.language)

    db_messages = get_messages(session_id, limit=10)
    history     = build_gemini_history(db_messages)
    history.append({"role": "user", "parts": [{"text": user_content}]})

    save_message(session_id, "user", user_content, req.mode, req.language)

    full_response: list[str] = []

    async def event_generator():
        import json as _json

        # Send model info first
        yield f"data: {_json.dumps({'meta': {'model_key': model_key, 'model_label': MODELS[model_key]['label'], 'session_id': session_id}})}\n\n"

        async for chunk in generate_stream(
            messages      = history,
            model_key     = model_key,
            system_prompt = system_prompt,
        ):
            full_response.append(chunk)
            yield f"data: {_json.dumps({'chunk': chunk})}\n\n"

        response_text = "".join(full_response)
        save_message(session_id, "model", response_text)
        store_prompt_result(session_id, req.prompt, response_text, embedding)

        yield f"data: {_json.dumps({'done': True, 'session_id': session_id, 'anti_dupe': bool(anti_dupe_instruction)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type = "text/event-stream",
        headers    = {
            "Cache-Control":               "no-cache",
            "X-Accel-Buffering":           "no",
            "Access-Control-Allow-Origin": "*",
        },
    )
