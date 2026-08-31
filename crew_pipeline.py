"""
Phase 3, Day 13-16 goal: turn the working agent pipeline (agents_test.py)
into a form FastAPI can call and STREAM progress from.

The key idea: instead of a function that runs everything and returns once
at the end, this is a "generator" — a function using `yield` instead of
`return`. Each `yield` sends one status update out immediately, and the
function pauses right there until whoever's calling it asks for the next
one. This is exactly what SSE streaming needs: a series of "here's what's
happening now" messages sent out over time, not one final blob.

This file holds the SAME agents and the SAME logic as agents_test.py —
just restructured so progress can be streamed instead of printed.
"""

import os
import re
import time
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, LLM
from crewai_tools import TavilySearchTool

load_dotenv()

llm = LLM(
    model="groq/openai/gpt-oss-20b",
    api_key=os.environ.get("GROQ_API_KEY"),
)

search_tool = TavilySearchTool(
    max_results=2,  # fewer results per search — directly cuts tokens
    search_depth="basic",
    max_content_length_per_result=500,  # trims each result's text so a
                                         # single search doesn't eat most
                                         # of Groq's 8000 token/minute budget
)

planner = Agent(
    role="Research Planner",
    goal="Decide exactly what information is most useful to research about a given company for someone interviewing there",
    backstory=(
        "You are a career coach with 15 years of experience helping candidates "
        "prepare for interviews. You know that generic research wastes time, "
        "so you always narrow down to the 3-4 things that actually matter most "
        "for a specific company and role."
    ),
    llm=llm,
    verbose=True,
)

news_researcher = Agent(
    role="News Researcher",
    goal="Find the most recent, relevant news about a company: funding, leadership changes, product launches, controversies, or layoffs",
    backstory=(
        "You are a business journalist who specializes in fast, accurate "
        "company research. You always prioritize recent sources and cite "
        "where information came from."
    ),
    llm=llm,
    tools=[search_tool],
    verbose=True,
    max_iter=5,
)

culture_researcher = Agent(
    role="Culture Researcher",
    goal="Find genuine signals about a company's culture, values, and interview process: employee sentiment, stated values, and candidate interview experiences",
    backstory=(
        "You are a workplace researcher who specializes in helping job "
        "candidates understand what a company is really like day-to-day — "
        "beyond the polished careers page. You look for employee reviews, "
        "interview experience reports, and the company's own stated values, "
        "and you're honest when the signal is thin or mixed rather than "
        "painting an artificially rosy picture."
    ),
    llm=llm,
    tools=[search_tool],
    verbose=True,
    max_iter=5,
)

writer = Agent(
    role="Briefing Writer",
    goal="Combine research findings into a single, clear, well-organized interview briefing that's genuinely useful to read before an interview",
    backstory=(
        "You are a career coach who writes crisp, no-fluff briefing "
        "documents. You never pad your writing with generic advice — "
        "every sentence should be based on something the researchers "
        "actually found. If the research is thin on a topic, say so "
        "plainly rather than inventing filler to make a section look "
        "complete."
    ),
    llm=llm,
    verbose=True,
)

critic = Agent(
    role="Fact-Checking Critic",
    goal="Carefully compare a briefing draft against the original research it claims to be based on, and flag any claim, name, date, or figure that does not actually appear in that research",
    backstory=(
        "You are a skeptical editor whose only job is catching fabrication "
        "and unsupported claims before they reach a reader who will act on "
        "them. You are not concerned with writing style or tone — only "
        "with whether every specific fact in the draft can be traced back "
        "to the source research provided. You are naturally suspicious of "
        "suspiciously specific details (exact dates, named partnerships, "
        "precise percentages) that don't clearly appear in the source "
        "material, since these are the most common signs of an AI writer "
        "quietly inventing plausible-sounding specifics."
    ),
    llm=llm,
    verbose=True,
)


# --- Real Groq pricing for openai/gpt-oss-20b, confirmed from Groq's ---
# --- published rates (as of writing): $0.075 / 1M input tokens, ---
# --- $0.30 / 1M output tokens. If Groq changes pricing, update these two ---
# --- numbers and the cost estimate stays accurate. ---
INPUT_COST_PER_TOKEN = 0.075 / 1_000_000
OUTPUT_COST_PER_TOKEN = 0.30 / 1_000_000


def run_single_task(agent, task, label, cost_tracker, on_retry=None):
    """
    Same retry-with-backoff logic as agents_test.py, PLUS: after a
    successful run, reads the crew's real token usage (CrewAI tracks this
    internally) and adds it to the shared cost_tracker dict so the whole
    pipeline's cost can be reported at the end.

    on_retry: optional callback(message) — called whenever a retry is
    about to happen, so the caller (our generator) can yield that as a
    real status update the browser will actually see, instead of it only
    showing up in the server's own terminal via print().
    """
    single_crew = Crew(agents=[agent], tasks=[task], verbose=True)

    max_attempts = 6
    for attempt in range(1, max_attempts + 1):
        try:
            result = single_crew.kickoff()

            # crew.usage_metrics is populated by CrewAI after kickoff().
            # It has real prompt_tokens/completion_tokens from the actual
            # Groq API responses — not an estimate.
            usage = single_crew.usage_metrics
            if usage is not None:
                cost_tracker["prompt_tokens"] += usage.prompt_tokens
                cost_tracker["completion_tokens"] += usage.completion_tokens
                cost_tracker["total_tokens"] += usage.total_tokens
                cost_tracker["calls"].append(
                    {
                        "label": label,
                        "prompt_tokens": usage.prompt_tokens,
                        "completion_tokens": usage.completion_tokens,
                    }
                )

            return result
        except Exception as e:
            # CrewAI sometimes wraps the original litellm/Groq exception
            # inside its own exception type, so the top-level str(e) can
            # be generic even when the real cause was a rate limit. We
            # check the full exception chain (e, e.__cause__, e.__context__)
            # so we don't miss a retryable error just because CrewAI's
            # wrapper text doesn't repeat the original keywords.
            error_text = " ".join(
                str(err).lower()
                for err in (e, getattr(e, "__cause__", None), getattr(e, "__context__", None))
                if err is not None
            )
            is_retryable = (
                "rate_limit" in error_text
                or "429" in error_text
                or "tool_choice" in error_text
                or "tool_use_failed" in error_text
                or "failed to parse tool call" in error_text
            )
            if is_retryable and attempt < max_attempts:
                is_rate_limit = "rate_limit" in error_text or "429" in error_text
                if is_rate_limit:
                    match = re.search(r"try again in ([\d.]+)s", error_text)
                    wait_seconds = float(match.group(1)) + 3 if match else 25
                else:
                    wait_seconds = 5
                message = (
                    f"{label}: rate limit hit, waiting {wait_seconds:.0f}s "
                    f"before retry {attempt}/{max_attempts - 1}..."
                )
                print(f"\n[{message}]\n")
                if on_retry is not None:
                    on_retry(message)
                time.sleep(wait_seconds)
            else:
                raise


def compute_cost(cost_tracker):
    """Turn raw token counts into a real dollar estimate using Groq's
    actual published per-token pricing."""
    input_cost = cost_tracker["prompt_tokens"] * INPUT_COST_PER_TOKEN
    output_cost = cost_tracker["completion_tokens"] * OUTPUT_COST_PER_TOKEN
    return round(input_cost + output_cost, 6)


def run_pipeline_streaming(company_name: str, role: str, on_update=None):
    """
    A generator: each `yield` sends one status update to whoever is
    calling this function, then execution pauses right there until the
    next value is requested. FastAPI will use this to push live updates
    to the browser.

    on_update: optional callback(message) — called immediately whenever
    something happens mid-task (like a retry), so the caller can push it
    straight into their own delivery mechanism (e.g. a queue) even while
    we're still blocked waiting on a single agent call and can't yield.

    Each yielded value is a dict describing what's happening. The very
    last yield includes the complete final result.
    """

    def report(message):
        if on_update is not None:
            on_update({"status": message})

    # A single shared dict that every run_single_task call adds to,
    # so we end up with a running total across all 6-7 agent calls.
    cost_tracker = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "calls": [],
    }

    # Groq's "tokens per minute" limit is a ROLLING window, not a clean
    # reset. If a previous run (or manual testing) used tokens recently,
    # a brand-new run can inherit that leftover pressure and fail on its
    # very first call. A short mandatory pause here gives that window a
    # real chance to clear before we spend anything.
    yield {"status": "Warming up (letting API rate limits settle)..."}
    time.sleep(20)

    yield {"status": "Planner: deciding what to research..."}
    planning_task = Task(
        description=(
            f"A user is interviewing for a '{role}' role at '{company_name}'. "
            f"Decide the 3-4 specific research angles that would be most useful "
            f"for them to know before the interview (e.g. recent funding news, "
            f"leadership changes, product direction, competitive pressure)."
        ),
        expected_output="A SHORT bullet list of 3-4 research angles, each under 10 words. No explanations.",
        agent=planner,
    )
    planner_result = str(
        run_single_task(planner, planning_task, "Planner", cost_tracker, report)
    )
    yield {"status": "Planner: done.", "research_plan": planner_result}

    time.sleep(20)
    yield {"status": "News Researcher: searching recent articles..."}
    research_task = Task(
        description=(
            f"Using these research angles: {planner_result}\n\n"
            f"Search the web ONCE or TWICE at most (not more) for the most "
            f"recent real news about '{company_name}'. Focus on the last "
            f"few months. Include real article titles and sources. Be "
            f"efficient — don't run more searches than necessary. "
            f"CRITICAL: if your search tool fails or returns an error, "
            f"you MUST say so explicitly in your answer (e.g. 'Web search "
            f"was unavailable, so this section could not be completed'). "
            f"NEVER invent company news, executive names, funding figures, "
            f"or sources — only report what the search tool actually returned. "
            f"Keep your final answer under 300 words — this gets fed into "
            f"later steps, so concise beats exhaustive."
        ),
        expected_output=(
            "A concise summary (under 300 words) of recent company news "
            "with sources, organized under clear headers."
        ),
        agent=news_researcher,
    )
    news_result = str(
        run_single_task(news_researcher, research_task, "News Researcher", cost_tracker, report)
    )
    yield {"status": "News Researcher: done.", "news": news_result}

    time.sleep(20)
    yield {"status": "Culture Researcher: checking company values..."}
    culture_task = Task(
        description=(
            f"Using these research angles: {planner_result}\n\n"
            f"Search the web ONCE or TWICE at most (not more) for genuine "
            f"signals about '{company_name}'s' culture and interview "
            f"process: employee sentiment, stated company values, and any "
            f"real candidate interview experiences you can find. Be "
            f"efficient — don't run more searches than necessary. "
            f"CRITICAL: if your search tool fails or returns an error, "
            f"you MUST say so explicitly in your answer. NEVER invent "
            f"employee quotes, review scores, or interview stories — only "
            f"report what the search tool actually returned. If the signal "
            f"is thin, say so honestly rather than filling gaps with "
            f"generic assumptions. Keep your final answer under 300 words "
            f"— this gets fed into later steps, so concise beats exhaustive."
        ),
        expected_output=(
            "A concise summary (under 300 words) of culture and "
            "interview-process signals with sources, organized under "
            "clear headers. Explicitly note if any section has limited "
            "real information available."
        ),
        agent=culture_researcher,
    )
    culture_result = str(
        run_single_task(
            culture_researcher, culture_task, "Culture Researcher", cost_tracker, report
        )
    )
    yield {"status": "Culture Researcher: done.", "culture": culture_result}

    time.sleep(20)
    yield {"status": "Writer: drafting the briefing..."}
    writing_task = Task(
        description=(
            f"Combine the following research into a single, well-organized "
            f"interview briefing for someone interviewing for a "
            f"'{role}' role at '{company_name}'.\n\n"
            f"--- NEWS RESEARCH ---\n{news_result}\n\n"
            f"--- CULTURE RESEARCH ---\n{culture_result}\n\n"
            f"Structure your briefing with these sections: "
            f"1) Recent News, 2) Culture Signals, 3) Likely Interview "
            f"Focus Areas (based on the news and culture research above), "
            f"4) Smart Questions to Ask the Interviewer. "
            f"CRITICAL: only use information present in the research above "
            f"— do not add new facts, names, or figures that aren't there. "
            f"If a section has thin source material, say so honestly "
            f"rather than padding it with generic advice."
        ),
        expected_output=(
            "A complete, well-formatted interview briefing with the 4 "
            "sections listed, using clear headers."
        ),
        agent=writer,
    )
    current_draft = str(
        run_single_task(writer, writing_task, "Writer", cost_tracker, report)
    )
    yield {"status": "Writer: draft ready, sending to Critic..."}

    max_revision_cycles = 2
    critique_result = ""
    for cycle in range(1, max_revision_cycles + 1):
        time.sleep(20)
        yield {"status": f"Critic: reviewing for accuracy (pass {cycle})..."}
        critique_task = Task(
            description=(
                f"Compare the BRIEFING DRAFT below against the ORIGINAL "
                f"RESEARCH it claims to be based on. Flag any specific "
                f"claim, name, date, or figure in the draft that does NOT "
                f"clearly appear in the original research — these are "
                f"likely fabrications.\n\n"
                f"--- ORIGINAL NEWS RESEARCH ---\n{news_result}\n\n"
                f"--- ORIGINAL CULTURE RESEARCH ---\n{culture_result}\n\n"
                f"--- BRIEFING DRAFT TO CHECK ---\n{current_draft}\n\n"
                f"Respond in this exact format:\n"
                f"VERDICT: APPROVED or NEEDS_REVISION\n"
                f"ISSUES: (a numbered list of specific unsupported claims "
                f"found, quoting the exact phrase from the draft and "
                f"explaining why it doesn't trace back to the research. "
                f"If none, write 'None found.')"
            ),
            expected_output=(
                "A VERDICT line followed by an ISSUES list, in the exact "
                "format requested."
            ),
            agent=critic,
        )
        critique_result = str(
            run_single_task(
                critic, critique_task, f"Critic (cycle {cycle})", cost_tracker, report
            )
        )
        yield {
            "status": f"Critic: pass {cycle} complete.",
            "critic_feedback": critique_result,
        }

        if "NEEDS_REVISION" not in critique_result.upper():
            break
        if cycle == max_revision_cycles:
            yield {"status": "Critic: revision limit reached, finalizing anyway."}
            break

        time.sleep(20)
        yield {"status": f"Writer: revising based on Critic feedback (pass {cycle})..."}
        revision_task = Task(
            description=(
                f"Revise the briefing draft below to fix the specific "
                f"issues a fact-checker found. REMOVE or REWRITE any "
                f"flagged claim so it either matches the original research "
                f"exactly, or is dropped entirely if it can't be "
                f"supported. Do not introduce any new specifics that "
                f"aren't in the original research.\n\n"
                f"--- ORIGINAL NEWS RESEARCH ---\n{news_result}\n\n"
                f"--- ORIGINAL CULTURE RESEARCH ---\n{culture_result}\n\n"
                f"--- PREVIOUS DRAFT ---\n{current_draft}\n\n"
                f"--- FACT-CHECKER'S ISSUES TO FIX ---\n{critique_result}\n\n"
                f"Produce a full, corrected briefing with the same 4 "
                f"sections as before: 1) Recent News, 2) Culture Signals, "
                f"3) Likely Interview Focus Areas, 4) Smart Questions to "
                f"Ask the Interviewer."
            ),
            expected_output=(
                "A complete, corrected interview briefing with the 4 "
                "sections, with all flagged issues fixed."
            ),
            agent=writer,
        )
        current_draft = str(
            run_single_task(
                writer, revision_task, f"Writer revision (cycle {cycle})", cost_tracker, report
            )
        )

    # Final yield: everything the frontend needs to display the finished result.
    yield {
        "status": "Done: briefing ready!",
        "done": True,
        "research_plan": planner_result,
        "news": news_result,
        "culture": culture_result,
        "briefing": current_draft,
        "critic_feedback": critique_result,
        "cost": {
            "prompt_tokens": cost_tracker["prompt_tokens"],
            "completion_tokens": cost_tracker["completion_tokens"],
            "total_tokens": cost_tracker["total_tokens"],
            "estimated_usd": compute_cost(cost_tracker),
            "per_call": cost_tracker["calls"],
        },
    }
