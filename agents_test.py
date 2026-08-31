"""
Phase 2, Day 6-7 goal: build the Planner + News Researcher agents as a
plain Python script — no FastAPI, no frontend yet. Just prove the AI
"brain" of this project works before wiring it into anything else.

Run this with:
    python agents_test.py
"""

import os
import re
import time
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, LLM
from crewai_tools import TavilySearchTool

load_dotenv()

# --- Tell CrewAI to use Groq instead of its default (OpenAI) ---
# CrewAI's LLM class works with lots of providers; the "groq/" prefix
# tells it which one and which model to actually call.
llm = LLM(
    model="groq/openai/gpt-oss-20b",
    api_key=os.environ.get("GROQ_API_KEY"),
)

# --- The search tool our researcher agent will use ---
# max_results and search_depth kept modest on purpose: Groq's free tier
# has a tokens-per-minute limit, and large search results eat into that fast.
search_tool = TavilySearchTool(
    max_results=3,
    search_depth="basic",
)


# --- Agent 1: Planner ---
# An "Agent" in CrewAI = a role + a goal + a personality (backstory).
# The backstory isn't just flavor text — it genuinely shapes how the
# AI approaches the task, similar to a system prompt.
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
    verbose=True,  # prints the agent's step-by-step thinking to the terminal
)

# --- Agent 2: News Researcher ---
news_researcher = Agent(
    role="News Researcher",
    goal="Find the most recent, relevant news about a company: funding, leadership changes, product launches, controversies, or layoffs",
    backstory=(
        "You are a business journalist who specializes in fast, accurate "
        "company research. You always prioritize recent sources and cite "
        "where information came from."
    ),
    llm=llm,
    tools=[search_tool],  # this is what lets this agent actually search the web
    verbose=True,
    max_iter=5,  # cap on tool calls — prevents runaway searching that
                 # burns through Groq's free-tier rate limit. Set to 5
                 # (not 3) because CrewAI 1.14.4 has a known rough edge
                 # where hitting max_iter can trigger a "tool_choice: none,
                 # but model called a tool" error with some models — more
                 # headroom makes that edge case less likely to trigger.
)

# --- Agent 3: Culture Researcher ---
# Same idea as the News Researcher, but pointed at a different question:
# not "what happened" but "what's it actually like to work/interview here".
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
    max_iter=5,  # same reasoning as the News Researcher — see comment above
)

# --- Agent 4: Writer ---
# Notice this agent has NO tools — it doesn't search the web itself.
# Its whole job is to take what the two Researchers already found and
# turn it into one clean, readable document. Keeping it tool-less also
# means it can't accidentally go off and "helpfully" search for more
# stuff, which would just burn more tokens and risk more fabrication.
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

# --- Agent 5: Critic ---
# Also no tools — the Critic doesn't research anything new either. Its
# only job is comparing the Writer's draft against the ORIGINAL research
# text and flagging any claim that doesn't actually trace back to it.
# This is a fact-checking pass, not a style/grammar pass.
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


def build_and_run(company_name: str, role: str):
    # --- Task 1: Planner decides what to look for ---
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

    # --- Task 2: News Researcher acts on the Planner's angles ---
    research_task = Task(
        description=(
            f"Using the research angles identified, search the web ONCE or TWICE "
            f"at most (not more) for the most recent real news about "
            f"'{company_name}'. Focus on the last few months. Include real "
            f"article titles and sources. Be efficient — don't run more "
            f"searches than necessary. "
            f"CRITICAL: if your search tool fails or returns an error, "
            f"you MUST say so explicitly in your answer (e.g. 'Web search "
            f"was unavailable, so this section could not be completed'). "
            f"NEVER invent company news, executive names, funding figures, "
            f"or sources — only report what the search tool actually returned."
        ),
        expected_output=(
            "A structured summary of recent company news with sources, "
            "organized under clear headers."
        ),
        agent=news_researcher,
        context=[planning_task],  # this passes the Planner's output into this task
    )

    # --- Task 3: Culture Researcher acts on the Planner's angles too ---
    # Note: same context=[planning_task] as the News Researcher — both
    # researchers work off the SAME plan, just looking for different things.
    culture_task = Task(
        description=(
            f"Using the research angles identified, search the web ONCE or "
            f"TWICE at most (not more) for genuine signals about "
            f"'{company_name}'s' culture and interview process: employee "
            f"sentiment, stated company values, and any real candidate "
            f"interview experiences you can find. Be efficient — don't run "
            f"more searches than necessary. "
            f"CRITICAL: if your search tool fails or returns an error, "
            f"you MUST say so explicitly in your answer. NEVER invent "
            f"employee quotes, review scores, or interview stories — only "
            f"report what the search tool actually returned. If the signal "
            f"is thin, say so honestly rather than filling gaps with "
            f"generic assumptions."
        ),
        expected_output=(
            "A structured summary of culture and interview-process signals "
            "with sources, organized under clear headers. Explicitly note "
            "if any section has limited real information available."
        ),
        agent=culture_researcher,
        context=[planning_task],
    )

    # Groq's free tier has a strict tokens-per-minute limit (8000 TPM).
    # Running 3 LLM-driven tasks back-to-back in one crew.kickoff() call
    # can burst past that limit even with retries. Instead, we run each
    # task as its OWN small crew, with a deliberate pause between them —
    # this spreads token usage out over time instead of bursting, and
    # means a failure on task 3 doesn't waste task 1 and 2's already-
    # successful work.
    def run_single_task(agent, task, label):
        single_crew = Crew(agents=[agent], tasks=[task], verbose=True)

        max_attempts = 6
        for attempt in range(1, max_attempts + 1):
            try:
                return single_crew.kickoff()
            except Exception as e:
                error_text = str(e).lower()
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
                    print(
                        f"\n[{label}: retryable error — waiting "
                        f"{wait_seconds:.1f}s before retry "
                        f"{attempt}/{max_attempts - 1}...]\n"
                    )
                    time.sleep(wait_seconds)
                else:
                    raise

    planner_result = run_single_task(planner, planning_task, "Planner")

    print("\n[Pausing 15s before News Researcher to spread out token usage...]\n")
    time.sleep(15)
    news_result = run_single_task(news_researcher, research_task, "News Researcher")

    print("\n[Pausing 15s before Culture Researcher to spread out token usage...]\n")
    time.sleep(15)
    culture_result = run_single_task(
        culture_researcher, culture_task, "Culture Researcher"
    )

    # --- Task 4: Writer combines both researchers' findings ---
    # Since each task now runs in its own separate mini-crew (not one
    # shared Crew), CrewAI's automatic context=[...] passing doesn't
    # apply here — we manually paste both researchers' actual text
    # output into the Writer's task description instead.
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

    print("\n[Pausing 15s before Writer to spread out token usage...]\n")
    time.sleep(15)
    writer_result = run_single_task(writer, writing_task, "Writer")

    # --- Task 5: Critic checks the Writer's draft, revision loop ---
    # Per the original plan: max 2 revision cycles, and the Critic must
    # give SPECIFIC, visible reasoning for what it flags — not just an
    # "approved"/"needs work" verdict with no detail.
    max_revision_cycles = 2
    current_draft = str(writer_result)

    for cycle in range(1, max_revision_cycles + 1):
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

        print(
            f"\n[Pausing 15s before Critic (cycle {cycle}) to spread out "
            f"token usage...]\n"
        )
        time.sleep(15)
        critique_result = str(
            run_single_task(critic, critique_task, f"Critic (cycle {cycle})")
        )

        print(f"\n--- CRITIC FEEDBACK (cycle {cycle}) ---\n{critique_result}\n")

        if "NEEDS_REVISION" not in critique_result.upper():
            # Approved — stop here, no more cycles needed.
            break

        if cycle == max_revision_cycles:
            # Out of revision attempts — ship the last draft anyway, but
            # we'll be honest about it in the final output below.
            break

        # --- Revision: Writer gets a second attempt, with the Critic's
        # specific complaints attached ---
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

        print(f"\n[Pausing 15s before Writer revision (cycle {cycle})...]\n")
        time.sleep(15)
        current_draft = str(
            run_single_task(writer, revision_task, f"Writer revision (cycle {cycle})")
        )

    return {
        "research_plan": str(planner_result),
        "news": str(news_result),
        "culture": str(culture_result),
        "briefing": current_draft,
        "critic_feedback": critique_result,
    }


if __name__ == "__main__":
    # Change these to test with a real company + role you care about.
    company = "Anthropic"
    role_title = "Software Engineer"

    print(f"\n{'='*60}")
    print(f"Researching: {company} — {role_title}")
    print(f"{'='*60}\n")

    output = build_and_run(company, role_title)

    print(f"\n{'='*60}")
    print("FINAL OUTPUT:")
    print(f"{'='*60}\n")

    print("--- RESEARCH PLAN ---\n")
    print(output["research_plan"])

    print("\n--- NEWS ---\n")
    print(output["news"])

    print("\n--- CULTURE ---\n")
    print(output["culture"])

    print("\n--- FINAL BRIEFING (this is what the user actually reads) ---\n")
    print(output["briefing"])

    print("\n--- CRITIC'S FINAL VERDICT ---\n")
    print(output["critic_feedback"])
