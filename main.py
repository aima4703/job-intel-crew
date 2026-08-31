"""
Day 1-2 goal: understand the absolute basics of FastAPI.

A FastAPI app is just a Python object (`app`) that you attach "routes" to.
A route = a URL path + what should happen when someone visits it.

Run this with:
    uvicorn main:app --reload

Then open http://127.0.0.1:8000/docs — FastAPI auto-generates an
interactive API tester for you. This is one of the best things about it.
"""

import os
import asyncio
import json
import queue
import threading
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

# --- Mock mode switch ---
# Set USE_FAKE_PIPELINE=true in your .env file to test the frontend with
# instant, free fake data instead of spending real Groq API tokens.
# This is genuinely useful during frontend/UI work — flip it back to
# false (or remove the line) when you want to test the real pipeline.
if os.environ.get("USE_FAKE_PIPELINE", "false").lower() == "true":
    from fake_pipeline import run_pipeline_streaming
    print("\n*** Running in MOCK mode — no real API calls will be made. ***\n")
else:
    from crew_pipeline import run_pipeline_streaming

# Only ONE app instance for the whole file — everything (CORS, routes)
# attaches to this same object.
app = FastAPI(title="Job Market Intelligence Crew API")

# CORS = tells the browser "requests coming from localhost:3000
# (my Next.js frontend) are trusted, let them through."
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# We create ONE Groq client and reuse it, instead of creating a new one
# every request. Cheap performance habit worth building early.
groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY", ""))


# --- Endpoint 1: the "hello world" sanity check ---
@app.get("/")
def read_root():
    # FastAPI automatically turns this Python dict into JSON.
    return {"status": "ok", "message": "Job Intel Crew API is alive"}


# --- Endpoint 2: a path with a variable in it ---
@app.get("/health")
def health_check():
    # Real projects use this so deployment platforms (Render/Railway)
    # can automatically check "is my server still alive?"
    return {"status": "healthy"}


# --- Endpoint 3: actually calls an LLM (Groq) and returns its answer ---
@app.get("/test-llm")
def test_llm(prompt: str = "Say hello in one short sentence."):
    """
    Try it at:
    http://127.0.0.1:8000/test-llm?prompt=What is FastAPI in one sentence?
    """
    if not os.environ.get("GROQ_API_KEY"):
        return {"error": "No GROQ_API_KEY set. Add one to your .env file first."}

    response = groq_client.chat.completions.create(
        model="openai/gpt-oss-20b",  # small, fast, cheap model — good for testing
        messages=[{"role": "user", "content": prompt}],
    )
    answer = response.choices[0].message.content

    return {"prompt": prompt, "answer": answer}


# --- Endpoint 4: Day 5 — SSE test with fake status updates ---
async def fake_progress_generator():
    """
    A "generator" is a Python function that produces values one at a time,
    pausing in between, instead of returning everything at once.
    This is what lets us send messages to the browser gradually.
    """
    steps = [
        "Planner: deciding what to research...",
        "News Researcher: searching recent articles...",
        "Culture Researcher: checking company values...",
        "Writer: drafting the briefing...",
        "Critic: reviewing for accuracy...",
        "Done: briefing ready!",
    ]

    for step in steps:
        # SSE messages MUST be formatted exactly like this:
        # "data: <your text>\n\n"  (note the two newlines at the end)
        payload = json.dumps({"message": step})
        yield f"data: {payload}\n\n"

        # Fake a delay, like a real research step taking time.
        await asyncio.sleep(1)


@app.get("/test-stream")
async def test_stream():
    """
    Try it at: http://127.0.0.1:8000/test-stream
    (though it's more useful tested from the frontend, since browsers
    don't render SSE nicely on their own)
    """
    return StreamingResponse(
        fake_progress_generator(),
        media_type="text/event-stream",
    )


# --- Endpoint 5: Phase 3 — REAL streaming from the actual agent crew ---
#
# Our agent pipeline (run_pipeline_streaming, in crew_pipeline.py) is a
# SYNCHRONOUS generator — it uses plain time.sleep(), and CrewAI itself
# runs synchronously too. But FastAPI's SSE endpoints need to be ASYNC
# generators so the server can keep handling other requests while we wait.
#
# The bridge: run the synchronous pipeline in a background thread, and
# have that thread push each status update into a queue. Our async
# generator then just watches that queue and forwards anything it finds
# straight to the browser. This pattern — "run blocking code in a thread,
# stream its output asynchronously" — is common whenever you wrap a
# synchronous library (like CrewAI) in an async web framework.
def run_pipeline_in_thread(company: str, role: str, update_queue: queue.Queue):
    try:
        # This callback lets crew_pipeline.py push a status update straight
        # into our queue even in the middle of a blocked agent call (like
        # while waiting out a rate-limit retry) — not just at its own
        # yield points. Without this, retries were only visible in the
        # server's terminal, never in the browser.
        def on_update(update):
            update_queue.put(update)

        for update in run_pipeline_streaming(company, role, on_update=on_update):
            update_queue.put(update)
    except Exception as e:
        # If the pipeline crashes, tell the frontend instead of just
        # hanging forever waiting for a queue item that will never come.
        update_queue.put({"status": f"Error: {e}", "error": True, "done": True})
    finally:
        # A sentinel value telling the async side "no more updates coming".
        update_queue.put(None)


@app.get("/research")
async def research(company: str, role: str = "Software Engineer"):
    """
    Try it at:
    http://127.0.0.1:8000/research?company=Anthropic&role=Software%20Engineer

    This is the real endpoint — it actually runs the 5-agent CrewAI
    pipeline and streams genuine progress updates as they happen, then
    finishes with the complete briefing.
    """
    update_queue: queue.Queue = queue.Queue()

    # Start the actual agent work in a background thread so it doesn't
    # block FastAPI's event loop.
    thread = threading.Thread(
        target=run_pipeline_in_thread,
        args=(company, role, update_queue),
        daemon=True,
    )
    thread.start()

    async def event_generator():
        loop = asyncio.get_event_loop()
        while True:
            # queue.get() is a BLOCKING call — running it directly here
            # would freeze the whole server. run_in_executor runs it in
            # a background thread instead, so the async event loop stays
            # free to handle other requests while we wait for the next
            # update to arrive.
            update = await loop.run_in_executor(None, update_queue.get)

            if update is None:
                # Sentinel value — the pipeline thread is finished.
                break

            payload = json.dumps(update)
            yield f"data: {payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
    )
