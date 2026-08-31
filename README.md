# Job Intel Crew

A multi-agent AI system that researches a company and role in real time and produces a fact-checked interview briefing — built with CrewAI, FastAPI, and Next.js.

Type a company and role → watch five specialized AI agents research it live → get a structured, source-cited briefing with recent news, culture signals, likely interview questions, and smart questions to ask back.

---

## What it does

1. **Planner** — decides which 3–4 research angles actually matter for this company/role combination, instead of researching everything generically
2. **News Researcher** — searches the live web (via Tavily) for recent funding, leadership changes, product launches
3. **Culture Researcher** — searches for company values, interview-process reports, and employee sentiment
4. **Writer** — combines both research streams into one structured briefing
5. **Critic** — fact-checks the Writer's draft against the original research, flags any claim that doesn't trace back to a real source, and sends it back for one revision if needed

All five agents' progress streams to the browser live via Server-Sent Events, and the real Groq API token usage (and estimated cost) is tracked and shown per-agent at the end.

---

## Architecture

```
┌─────────────┐      SSE stream       ┌──────────────┐
│  Next.js UI  │ ◄──────────────────  │   FastAPI    │
│  (frontend)  │  /research endpoint   │  (backend)   │
└─────────────┘                       └───────┬──────┘
                                               │
                                       ┌───────▼──────┐
                                       │  CrewAI       │
                                       │  5-agent      │
                                       │  pipeline     │
                                       └───┬───────┬───┘
                                           │       │
                                    ┌──────▼─┐   ┌─▼──────┐
                                    │  Groq   │   │ Tavily │
                                    │ (LLM)   │   │(search)│
                                    └─────────┘   └────────┘
```

**Backend**: FastAPI wraps a synchronous CrewAI pipeline. Since CrewAI blocks and FastAPI's SSE streaming needs async code, the pipeline runs in a background thread and pushes status updates into a queue; an async generator watches that queue and forwards each update to the browser as it arrives.

**Frontend**: Next.js (App Router) with a single page that opens an `EventSource` connection to the backend and renders live updates as they stream in, then the finished briefing once done.

---

## Setup

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Mac/Linux

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your keys:
```
GROQ_API_KEY=your_key_here      # free tier at console.groq.com
TAVILY_API_KEY=your_key_here    # free tier at tavily.com
```

Run it:
```bash
uvicorn main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. Both servers need to run at the same time.

### Mock mode (recommended for UI development)

Set `USE_FAKE_PIPELINE=true` in `.env` to test the frontend against instant, free sample data instead of real API calls. Useful for iterating on the UI without spending API tokens or waiting several minutes per run.

---

## Known limitations

Being upfront about these because they're real, and understanding them is part of the point of this project:

- **Free-tier rate limits.** Groq's free tier caps usage at 8,000 tokens/minute and 200,000 tokens/day. A single full research run typically uses 40,000–70,000 tokens across 5–7 agent calls, so repeated testing in a short window will hit the daily cap. The pipeline includes automatic retry-with-backoff and a client-side cooldown timer to handle the per-minute limit gracefully, but the daily cap is a hard ceiling that just requires waiting for reset.
- **Small-model imprecision.** `openai/gpt-oss-20b` (chosen for its generous free-tier limits) occasionally pulls in older or slightly outdated information despite explicit "only use search results, never invent facts" instructions in every prompt. The Critic agent's fact-checking pass catches unsupported claims most of the time, but isn't perfect — treat outputs as a strong starting point for prep, not a verified source of truth.
- **Search depth on obscure companies.** For small or low-profile companies, the researchers will honestly report "no verifiable information found" rather than fabricate a briefing — tested and confirmed working, but it does mean thinner results for less-known companies.

---

## What makes this different from the standard CrewAI tutorial pattern

Most public CrewAI portfolio projects use a Researcher → Writer → Reviewer pattern with a Streamlit UI. This project differs in three ways:

1. **A real, custom frontend** (Next.js + Server-Sent Events) instead of the default Streamlit wrapper — including a from-scratch design system, not a component library default
2. **Visible Critic reasoning** — the fact-checker doesn't just approve/reject, it lists specific unsupported claims it found, and there's a real revision loop (max 2 cycles) that sends the draft back to the Writer with that feedback attached
3. **Real cost transparency** — actual token counts from the Groq API, converted to a real dollar estimate using Groq's published per-token pricing, broken down per agent call

---

## Tech stack

| Layer | Tool |
|---|---|
| Agent orchestration | CrewAI |
| LLM | Groq (`openai/gpt-oss-20b`) |
| Web search | Tavily |
| Backend | FastAPI + Server-Sent Events |
| Frontend | Next.js (App Router) + Tailwind CSS |
| Markdown rendering | react-markdown + remark-gfm |

---

## Project structure

```
backend/
  main.py              FastAPI app, SSE endpoint, mock-mode switch
  crew_pipeline.py      The real 5-agent pipeline (generator function)
  fake_pipeline.py      Mock pipeline for free/instant frontend testing
  agents_test.py        Standalone script version (no FastAPI) — useful for debugging agents in isolation
  requirements.txt

frontend/
  src/app/page.tsx      The whole UI — input, live progress, final briefing
  src/app/layout.tsx     Fonts, metadata
  src/app/globals.css    Design tokens, table styling
```
