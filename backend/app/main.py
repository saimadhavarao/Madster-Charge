import asyncio
from contextlib import asynccontextmanager, suppress
from hashlib import sha256
from hmac import compare_digest
import json
import os
from secrets import token_urlsafe
from time import perf_counter
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from .agent import stream_reply, workflow
from .db import DemoSession, consume, engine, save
from .domain import PERSONAS, new_state, retire_for_message
from .planner import redact
from .rag import Knowledge, MODE

kb = None
REALTIME = os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime")
VOICE_LIMIT = int(os.getenv("VOICE_MAX_SECONDS", "120"))
active_calls: dict[str, tuple[str, asyncio.Task]] = {}


@asynccontextmanager
async def lifespan(_):
    global kb
    kb = Knowledge()
    await kb.index()
    yield
    await kb.store.close()


app = FastAPI(title="Madster Charge", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv(
    "FRONTEND_ORIGINS", "http://localhost:3000").split(","), allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Demo-Key", "X-Reviewer-Key"], expose_headers=["X-Voice-Seconds"])


@app.middleware("http")
async def limit_request(request, call_next):
    if request.method == "POST":
        try:
            length = int(request.headers.get("content-length", "-1"))
        except ValueError:
            length = -1
        if length < 0 or length > 32000:
            return JSONResponse({"detail": "Invalid request size."}, 413)
    try:
        return await call_next(request)
    except Exception:
        return JSONResponse({"detail": "The demo service is temporarily unavailable."}, 503)


class NewSession(BaseModel):
    persona: Literal["plus", "flex", "fleet", "expired"]


class Verify(BaseModel):
    code: str = Field(min_length=1, max_length=32)


class Turn(BaseModel):
    message: str = Field(default="", max_length=1500)
    channel: Literal["chat", "voice"] = "chat"
    action_id: str | None = Field(default=None, min_length=36, max_length=36)

    @model_validator(mode="after")
    def content(self):
        if bool(self.message.strip()) == bool(self.action_id):
            raise ValueError("Send a message or confirm an action.")
        return self


class Fault(BaseModel):
    kind: Literal["", "reset_failure", "llm_timeout", "rate_limit", "retrieval_failure", "low_confidence", "voice_disconnect"]


class VoiceRecord(BaseModel):
    turn_id: str = Field(max_length=36)
    transcript: str = Field(default="", max_length=3000)
    interrupted: bool = False
    interruption_ms: float | None = Field(default=None, ge=0, le=60000)
    usage: dict | None = None


def digest(key):
    return sha256(key.encode()).hexdigest()


def authorize(sid, key):
    with Session(engine) as db:
        row = db.get(DemoSession, sid)
        if not row or not compare_digest(row.key_hash, digest(key or "")):
            raise HTTPException(404, "Demo session unavailable.")
        db.expunge(row)
        return row


def meter_global(request, kind):
    address = request.client.host if request.client else "unknown"
    if not consume(kind + ":ip:" + digest(address), int(os.getenv("IP_DAILY_LIMIT", "80"))):
        raise HTTPException(429, "Daily visitor limit reached.")
    if not consume(kind + ":global", int(os.getenv("GLOBAL_DAILY_LIMIT", "250"))):
        raise HTTPException(429, "Daily demo limit reached.")


def meter(sid, column, limit):
    with Session(engine) as db, db.begin():
        result = db.execute(update(DemoSession).where(DemoSession.id == sid, column < limit)
                            .values({column: column + 1}))
        if result.rowcount != 1:
            raise HTTPException(429, "Demo session limit reached.")


@app.get("/health")
def health():
    with Session(engine) as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "ai_mode": MODE, "voice_available": MODE == "openai"}


@app.post("/sessions")
def create(data: NewSession, request: Request, x_reviewer_key: str = Header(default="")):
    gate = os.getenv("REVIEWER_KEY", "")
    if gate and not compare_digest(gate, x_reviewer_key):
        raise HTTPException(403, "Reviewer access code required.")
    meter_global(request, "session")
    sid, key = str(uuid4()), token_urlsafe(32)
    state = new_state(data.persona)
    with Session(engine) as db, db.begin():
        db.add(DemoSession(id=sid, key_hash=digest(key), persona=data.persona, state=state))
    return {"id": sid, "key": key, "state": state}


@app.get("/sessions/{sid}")
def fetch(sid: str, x_demo_key: str = Header(default="")):
    return authorize(sid, x_demo_key).state


@app.post("/sessions/{sid}/verify")
def verify(sid: str, data: Verify, x_demo_key: str = Header(default="")):
    row = authorize(sid, x_demo_key)
    if not consume("verify:" + sid, 10):
        raise HTTPException(429, "Verification limit reached.")
    if not compare_digest(data.code, "7164"):
        raise HTTPException(403, "Invalid synthetic verification code.")
    row.state["verified"] = True
    save(sid, row.version, row.state)
    return row.state


@app.post("/sessions/{sid}/fault")
async def fault(sid: str, data: Fault, x_demo_key: str = Header(default="")):
    row = authorize(sid, x_demo_key)
    if not consume("fault:" + sid, 80):
        raise HTTPException(429, "Reviewer fault limit reached.")
    for attempt in range(3):
        row.state["fault"] = data.kind
        if data.kind == "voice_disconnect":
            row.state["events"] = (row.state["events"] + [{
                "id": str(uuid4()), "type": "voice.disconnected",
                "trace_id": row.state.get("current_trace"), "reason": "simulated",
            }])[-240:]
        try:
            save(sid, row.version, row.state)
            break
        except RuntimeError:
            if attempt == 2:
                raise HTTPException(409, "The session changed. Try the fault control again.")
            row = authorize(sid, x_demo_key)
    if data.kind == "voice_disconnect":
        await close_voice(sid)
    return row.state


@app.post("/sessions/{sid}/reset")
def reset(sid: str, x_demo_key: str = Header(default="")):
    row = authorize(sid, x_demo_key)
    state = new_state(row.persona)
    save(sid, row.version, state)
    return state


@app.post("/sessions/{sid}/turn")
async def turn(sid: str, data: Turn, request: Request, x_demo_key: str = Header(default="")):
    row = authorize(sid, x_demo_key)
    meter_global(request, "turn")
    meter(sid, DemoSession.turns, int(os.getenv("SESSION_TURN_LIMIT", "45")))
    state = row.state
    version = row.version
    trace = str(uuid4())
    state["current_trace"] = trace
    retired = retire_for_message(state, data.message) if not data.action_id else None
    # Claim the current revision and store the user input before streaming.
    state["messages"].append({"role": "user", "text": redact(data.message) or "Confirm proposed action",
                              "channel": data.channel, "turn_id": trace})
    try:
        version = save(sid, version, state)
    except RuntimeError:
        raise HTTPException(409, "The session changed. Refresh and retry.")
    queue = asyncio.Queue(maxsize=256)
    seq = 0
    start = perf_counter()

    async def emit(event, **fields):
        nonlocal seq
        seq += 1
        payload = {"id": f"{trace}:{seq}", "trace_id": trace, "session_id": sid,
                   "type": event, "elapsed_ms": round((perf_counter()-start)*1000,1), **fields}
        if event != "response.delta":
            state["events"] = (state["events"] + [payload])[-240:]
        await queue.put(payload)

    async def checkpoint():
        nonlocal version
        version = save(sid, version, state)

    async def run():
        output = ""
        try:
            await emit("turn.started", channel=data.channel)
            body, citations = await workflow(state, data, kb, emit, checkpoint, retired)
            await checkpoint()
            first = True
            async for delta in stream_reply(body, citations, state, data, emit):
                if first:
                    await emit("response.first_delta")
                    first = False
                output += delta
                await emit("response.delta", delta=delta)
            if data.channel == "chat":
                state["messages"].append({"role": "assistant", "text": output,
                    "citations": citations, "channel": "chat", "turn_id": trace})
            else:
                state["voice_context"] = {"turn_id": trace, "citations": citations, "answer": output}
            await emit("response.completed", text=output, citations=citations, outcome=state["outcome"])
            await checkpoint()
        except asyncio.CancelledError:
            state["events"].append({"id": trace + ":cancel", "trace_id": trace, "session_id": sid,
                                    "type": "response.interrupted", "elapsed_ms": round((perf_counter()-start)*1000,1)})
            with suppress(Exception):
                await checkpoint()
            raise
        except Exception as err:
            await emit("error", message="The session changed. Refresh and retry." if str(err) == "Concurrent change"
                       else "The turn was interrupted by a temporary service error.")
        finally:
            if not asyncio.current_task().cancelling():
                await queue.put(None)

    async def stream():
        task = asyncio.create_task(run())
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=8)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if event is None:
                    break
                yield "id: " + event["id"] + "\ndata: " + json.dumps(event) + "\n\n"
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/sessions/{sid}/voice-record")
def voice_record(sid: str, data: VoiceRecord, x_demo_key: str = Header(default="")):
    row = authorize(sid, x_demo_key)
    state = row.state
    current = state.get("voice_context")
    if not current or current["turn_id"] != data.turn_id:
        return {"recorded": False}
    if not data.interrupted:
        state["messages"].append({"role": "assistant", "text": current.get("answer", redact(data.transcript)), "citations": current["citations"],
                                  "channel": "voice", "turn_id": data.turn_id})
    state["events"].append({"id": data.turn_id + ":playback", "trace_id": data.turn_id, "session_id": sid,
                            "type": "voice.interrupted" if data.interrupted else "voice.played",
                            "interruption_ms": data.interruption_ms, "usage": data.usage})
    state.pop("voice_context")
    save(sid, row.version, state)
    return {"recorded": True}


async def hangup(call_id):
    key = os.getenv("OPENAI_API_KEY")
    if key:
        async with httpx.AsyncClient(timeout=3) as http:
            with suppress(httpx.HTTPError):
                await http.post(f"https://api.openai.com/v1/realtime/calls/{call_id}/hangup",
                                headers={"Authorization": f"Bearer {key}"})


async def close_voice(sid):
    active = active_calls.pop(sid, None)
    if active:
        call_id, watchdog = active
        if watchdog is not asyncio.current_task():
            watchdog.cancel()
        await hangup(call_id)


async def voice_deadline(sid, call_id):
    await asyncio.sleep(VOICE_LIMIT)
    if active_calls.get(sid, (None,))[0] == call_id:
        await close_voice(sid)


@app.post("/sessions/{sid}/voice")
async def voice(sid: str, request: Request, x_demo_key: str = Header(default="")):
    row = authorize(sid, x_demo_key)
    key = os.getenv("OPENAI_API_KEY")
    if MODE != "openai" or not key:
        raise HTTPException(503, "Real voice requires OpenAI mode and a server-side API key.")
    if row.state["fault"] == "voice_disconnect":
        raise HTTPException(503, "Simulated voice connection loss. Clear the fault to reconnect.")
    offer = await request.body()
    if not offer.startswith(b"v=0"):
        raise HTTPException(400, "Invalid WebRTC session description.")
    meter_global(request, "voice")
    meter(sid, DemoSession.voice_calls, int(os.getenv("SESSION_VOICE_LIMIT", "4")))
    session = {"type": "realtime", "model": REALTIME, "output_modalities": ["audio"],
               "instructions": "You are a voice renderer. Speak only the exact text supplied in the response instructions. Never add facts, actions, or advice.",
               "audio": {"input": {"transcription": {"model": "gpt-4o-mini-transcribe", "language": "en"},
                                   "noise_reduction": {"type": "near_field"},
                                   "turn_detection": {"type": "semantic_vad", "eagerness": "low",
                                                      "create_response": False,
                                                      "interrupt_response": True}},
                         "output": {"voice": "marin"}}}
    async with httpx.AsyncClient(timeout=15) as http:
        response = await http.post("https://api.openai.com/v1/realtime/calls",
            files={"sdp": (None, offer, "application/sdp"),
                   "session": (None, json.dumps(session), "application/json")},
            headers={"Authorization": f"Bearer {key}"})
    if response.status_code >= 300:
        raise HTTPException(503, "The Realtime provider did not establish this call.")
    call_id = response.headers.get("Location", "").split("/")[-1]
    if not call_id.startswith("rtc_"):
        raise HTTPException(503, "The Realtime provider did not return a call identifier.")
    await close_voice(sid)
    row = authorize(sid, x_demo_key)
    if row.state["fault"] == "voice_disconnect":
        await hangup(call_id)
        raise HTTPException(503, "Simulated voice connection loss. Clear the fault to reconnect.")
    active_calls[sid] = (call_id, asyncio.create_task(voice_deadline(sid, call_id)))
    row.state["events"] = (row.state["events"] + [{"id": str(uuid4()), "type": "voice.connected",
                                                 "trace_id": row.state.get("current_trace")}])[-240:]
    with suppress(RuntimeError):
        save(sid, row.version, row.state)
    return PlainTextResponse(response.text, media_type="application/sdp",
                             headers={"X-Voice-Seconds": str(VOICE_LIMIT)})
