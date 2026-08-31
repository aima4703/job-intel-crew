"""
Mock version of crew_pipeline.py — same function signature, same final
output shape, but instant and completely free. Use this while developing
or testing the FRONTEND, so you don't burn through your real Groq daily
token quota just to check how the UI looks.

To use it: in main.py, change this one line:
    from crew_pipeline import run_pipeline_streaming
to:
    from fake_pipeline import run_pipeline_streaming
Then change it back when you want to test the real thing.
"""

import time

FAKE_BRIEFING = """# Interview Briefing – Software Engineer at Anthropic

## 1. Recent News

- **Series H funding** – Anthropic closed a $65 billion round at a $965
  billion post-money valuation, led by Altimeter Capital, Dragoneer,
  Greenoaks, and Sequoia Capital.
- **Opus 5 launch** – The company released its next-generation model,
  with improvements in coding and agentic tasks.
- **Chief Global Affairs Officer hired** – Tino Cuéllar joined to manage
  government relationships as the company scales.

## 2. Culture Signals

- Widely described as **high-trust, low-ego**, with a strong safety-first
  mission driving day-to-day decisions.
- The culture interview is a 45-minute round focused on values and
  ethical reasoning rather than technical casework.
- Employee sentiment data (e.g. Glassdoor scores) was limited in the
  research — signal here is thinner than for News.

## 3. Likely Interview Focus Areas

| Area | Basis for Consideration |
|------|-------------------------|
| Safety-first engineering | Company mission centers on responsible AI development |
| System design at scale | Recent funding earmarked for infrastructure expansion |
| Cross-functional collaboration | Culture emphasizes low-ego, high-trust teamwork |

## 4. Smart Questions to Ask the Interviewer

1. "How does the safety team collaborate with engineering day-to-day?"
2. "What does the path from individual contributor to technical lead
   look like here?"
3. "How has the recent funding changed near-term engineering priorities?"

---
*This is a MOCK briefing for frontend testing — not real research.*
"""

FAKE_CRITIC_FEEDBACK = "VERDICT: APPROVED\nISSUES: None found. (mock data)"


def run_pipeline_streaming(company_name: str, role: str, on_update=None):
    """
    Same signature and same final shape as the real
    run_pipeline_streaming, but with short delays instead of real agent
    calls, and fixed sample content instead of real research.
    """

    steps = [
        "Warming up (letting API rate limits settle)...",
        "Planner: deciding what to research...",
        "Planner: done.",
        "News Researcher: searching recent articles...",
        "News Researcher: done.",
        "Culture Researcher: checking company values...",
        "Culture Researcher: done.",
        "Writer: drafting the briefing...",
        "Writer: draft ready, sending to Critic...",
        "Critic: reviewing for accuracy (pass 1)...",
        "Critic: pass 1 complete.",
    ]

    for step in steps:
        time.sleep(0.6)  # fast, but slow enough to see the log fill in
        yield {"status": step}

    yield {
        "status": "Done: briefing ready!",
        "done": True,
        "research_plan": (
            "- Recent funding and investor focus\n"
            "- Product roadmap and safety initiatives\n"
            "- Leadership changes\n"
            "- Competitive landscape (mock data)"
        ),
        "news": "Mock news research summary would appear here.",
        "culture": "Mock culture research summary would appear here.",
        "briefing": FAKE_BRIEFING.format(company=company_name, role=role)
        if "{company}" in FAKE_BRIEFING
        else FAKE_BRIEFING,
        "critic_feedback": FAKE_CRITIC_FEEDBACK,
        "cost": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "estimated_usd": 0.0,
            "per_call": [
                {"label": "Planner", "prompt_tokens": 0, "completion_tokens": 0},
                {"label": "News Researcher", "prompt_tokens": 0, "completion_tokens": 0},
                {"label": "Culture Researcher", "prompt_tokens": 0, "completion_tokens": 0},
                {"label": "Writer", "prompt_tokens": 0, "completion_tokens": 0},
                {"label": "Critic (cycle 1)", "prompt_tokens": 0, "completion_tokens": 0},
            ],
        },
    }
