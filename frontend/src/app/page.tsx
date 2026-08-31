"use client";

import { useState, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type LogEntry = { status: string; time: string };

type Result = {
  briefing: string;
  critic_feedback: string;
  cost: {
    prompt_tokens: number;
    completion_tokens: number;
    estimated_usd: number;
    per_call: { label: string; prompt_tokens: number; completion_tokens: number }[];
  };
};

// The five agents, in pipeline order. Used to drive the signature
// progress indicator — each node lights up as that agent's status
// text appears in the stream.
const AGENTS = [
  { key: "Planner", label: "Plan" },
  { key: "News Researcher", label: "News" },
  { key: "Culture Researcher", label: "Culture" },
  { key: "Writer", label: "Write" },
  { key: "Critic", label: "Verify" },
];

function activeAgentIndex(log: LogEntry[]): number {
  let idx = -1;
  for (const entry of log) {
    const found = AGENTS.findIndex((a) => entry.status.startsWith(a.key));
    if (found !== -1) idx = found;
  }
  return idx;
}

export default function Home() {
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("Software Engineer");
  const [running, setRunning] = useState(false);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [copied, setCopied] = useState(false);
  const sourceRef = useRef<EventSource | null>(null);

  async function copyBriefing() {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.briefing);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setErrorMsg("Couldn't copy — your browser may be blocking clipboard access.");
    }
  }

  // Groq's free tier tracks tokens on a ROLLING 60-second window. Firing
  // a second research request right after one finishes can inherit
  // leftover usage from the first and fail immediately. This cooldown
  // gives that window real time to clear between requests.
  const COOLDOWN_SECONDS = 75;

  function startCooldown() {
    setCooldown(COOLDOWN_SECONDS);
    const interval = setInterval(() => {
      setCooldown((prev) => {
        if (prev <= 1) {
          clearInterval(interval);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
  }

  function startResearch() {
    if (!company.trim() || running || cooldown > 0) return;

    setLog([]);
    setResult(null);
    setErrorMsg("");
    setRunning(true);

    const url = `http://127.0.0.1:8000/research?company=${encodeURIComponent(
      company
    )}&role=${encodeURIComponent(role)}`;
    const source = new EventSource(url);
    sourceRef.current = source;

    source.onmessage = (event) => {
      const data = JSON.parse(event.data);

      if (data.error) {
        setErrorMsg(data.status);
        source.close();
        setRunning(false);
        startCooldown();
        return;
      }

      setLog((prev) => [
        ...prev,
        { status: data.status, time: new Date().toLocaleTimeString() },
      ]);

      if (data.done) {
        setResult({
          briefing: data.briefing,
          critic_feedback: data.critic_feedback,
          cost: data.cost,
        });
        source.close();
        setRunning(false);
        startCooldown();
      }
    };

    source.onerror = () => {
      setErrorMsg("Connection to the research server was lost. Check that the backend is running.");
      source.close();
      setRunning(false);
    };
  }

  const activeIdx = activeAgentIndex(log);
  const isDone = result !== null;

  return (
    <main className="min-h-screen bg-[var(--ink)]">
      {/* ================= WORKING REGISTER ================= */}
      <div className="relative overflow-hidden">
        {/* faint grid texture, instrument-panel feel */}
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.04]"
          style={{
            backgroundImage:
              "linear-gradient(var(--mist) 1px, transparent 1px), linear-gradient(90deg, var(--mist) 1px, transparent 1px)",
            backgroundSize: "32px 32px",
          }}
        />

        <header className="relative border-b border-[var(--ink-line)] px-4 py-4 sm:px-6 sm:py-5">
          <div className="mx-auto flex max-w-3xl flex-col gap-1 sm:flex-row sm:items-center sm:justify-between sm:gap-0">
            <div className="flex items-center gap-2.5">
              <span
                className="h-2 w-2 flex-shrink-0 rounded-full"
                style={{ background: "var(--amber)" }}
              />
              <h1 className="font-mono text-[13px] font-medium tracking-[0.15em] text-white/80">
                JOB INTEL CREW
              </h1>
            </div>
            <p className="font-mono text-[11px] text-white/30">
              5-agent research pipeline
            </p>
          </div>
        </header>

        <section className="relative mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
          <p
            className="mb-3 font-mono text-[11px] uppercase tracking-[0.2em]"
            style={{ color: "var(--amber)" }}
          >
            Interview prep, researched live
          </p>
          <h2 className="mb-2 max-w-xl text-2xl font-semibold leading-tight text-white sm:text-3xl">
            Who are you interviewing with?
          </h2>
          <p className="mb-8 max-w-md text-[15px] leading-relaxed text-white/40">
            Give us a company and role. Five specialized agents research it
            in real time and hand you a fact-checked briefing.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row">
            <input
              className="flex-1 rounded-lg border border-white/10 bg-white/[0.04] px-4 py-3.5 text-[15px] text-white placeholder-white/25 outline-none transition focus:border-[var(--amber)]/50 focus:bg-white/[0.06]"
              placeholder="Company — e.g. Anthropic"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && startResearch()}
            />
            <input
              className="w-full rounded-lg border border-white/10 bg-white/[0.04] px-4 py-3.5 text-[15px] text-white placeholder-white/25 outline-none transition focus:border-[var(--amber)]/50 focus:bg-white/[0.06] sm:w-56"
              placeholder="Role"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && startResearch()}
            />
            <button
              onClick={startResearch}
              disabled={running || !company.trim() || cooldown > 0}
              className="rounded-lg px-7 py-3.5 text-[15px] font-medium transition disabled:cursor-not-allowed disabled:opacity-30"
              style={{ background: "var(--amber)", color: "var(--ink)" }}
            >
              {running
                ? "Researching…"
                : cooldown > 0
                ? `Wait ${cooldown}s`
                : "Research"}
            </button>
          </div>

          {cooldown > 0 && !running && (
            <p className="mt-3 text-xs text-white/30">
              Cooling down so the next request doesn&apos;t hit the API rate
              limit — this is a free-tier constraint, not a bug.
            </p>
          )}

          {errorMsg && (
            <p className="mt-4 rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-300">
              {errorMsg}
            </p>
          )}

          {/* ---- Signature element: five-agent pipeline indicator ---- */}
          {(running || log.length > 0) && (
            <div className="mt-10">
              <div className="mb-6 flex items-center">
                {AGENTS.map((agent, i) => {
                  const state =
                    i < activeIdx || isDone
                      ? "done"
                      : i === activeIdx
                      ? "active"
                      : "pending";
                  return (
                    <div key={agent.key} className="flex flex-1 items-center last:flex-none">
                      <div className="flex flex-col items-center gap-1.5 sm:gap-2">
                        <div
                          className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full border font-mono text-[9px] transition-all duration-500 sm:h-8 sm:w-8 sm:text-[11px]"
                          style={{
                            borderColor:
                              state === "pending" ? "var(--ink-line)" : "var(--amber)",
                            background:
                              state === "done"
                                ? "var(--amber)"
                                : state === "active"
                                ? "var(--amber-soft)"
                                : "transparent",
                            color: state === "done" ? "var(--ink)" : "var(--amber)",
                          }}
                        >
                          {state === "done" ? "✓" : i + 1}
                        </div>
                        <span
                          className="hidden font-mono text-[10px] uppercase tracking-wider sm:block"
                          style={{
                            color: state === "pending" ? "rgba(255,255,255,0.25)" : "var(--amber)",
                          }}
                        >
                          {agent.label}
                        </span>
                      </div>
                      {i < AGENTS.length - 1 && (
                        <div
                          className="mx-1 h-px flex-1 transition-all duration-500"
                          style={{
                            background: i < activeIdx || isDone ? "var(--amber)" : "var(--ink-line)",
                          }}
                        />
                      )}
                    </div>
                  );
                })}
              </div>

              {/* live log */}
              <div className="rounded-lg border border-[var(--ink-line)] bg-black/30 p-3 font-mono text-[12px] sm:p-4 sm:text-[13px]">
                {log.map((entry, i) => {
                  const isLast = i === log.length - 1;
                  const active = isLast && running;
                  return (
                    <div
                      key={i}
                      className="flex flex-col gap-0.5 py-1 sm:flex-row sm:items-baseline sm:gap-3 sm:py-[3px]"
                      style={{ color: active ? "white" : "rgba(255,255,255,0.35)" }}
                    >
                      <span className="flex items-baseline gap-2 sm:contents">
                        <span style={{ color: "rgba(255,255,255,0.2)" }}>{entry.time}</span>
                        <span
                          className="sm:hidden"
                          style={{ color: active ? "var(--amber)" : undefined }}
                        >
                          {active ? "▸" : "✓"}
                        </span>
                      </span>
                      <span className="hidden sm:inline" style={{ color: active ? "var(--amber)" : undefined }}>
                        {active ? "▸" : "✓"}
                      </span>
                      <span>{entry.status}</span>
                    </div>
                  );
                })}
                {running && (
                  <div className="flex items-baseline gap-3 py-[3px]" style={{ color: "var(--amber)" }}>
                    <span className="animate-pulse">▸ working…</span>
                  </div>
                )}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* ================= DELIVERED REGISTER ================= */}
      {result && (
        <section style={{ background: "var(--paper)" }}>
          <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-16">
            <div
              className="mb-8 flex flex-col gap-4 border-b pb-5 sm:mb-10 sm:flex-row sm:items-center sm:justify-between"
              style={{ borderColor: "var(--paper-line)" }}
            >
              <div className="min-w-0">
                <p
                  className="mb-1 font-mono text-[11px] uppercase tracking-[0.2em]"
                  style={{ color: "var(--text-soft)" }}
                >
                  Briefing ready
                </p>
                <h2
                  className="truncate text-xl font-semibold sm:text-2xl"
                  style={{ color: "var(--text)", fontFamily: "var(--font-serif)" }}
                >
                  {company}
                </h2>
              </div>
              <div className="flex flex-shrink-0 items-center gap-2 sm:gap-3">
                <button
                  onClick={copyBriefing}
                  className="flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition hover:bg-black/[0.03]"
                  style={{
                    borderColor: "var(--paper-line)",
                    color: copied ? "#8a6d2f" : "var(--text-soft)",
                  }}
                >
                  {copied ? "✓ Copied" : "Copy briefing"}
                </button>
                <span
                  className="flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium"
                  style={{ background: "var(--amber-soft)", color: "#8a6d2f" }}
                >
                  ✓ Fact-checked
                </span>
              </div>
            </div>

            <article
              className="prose prose-neutral max-w-none overflow-x-auto prose-headings:font-semibold prose-h1:hidden prose-h2:mt-10 prose-h2:text-lg prose-p:leading-relaxed prose-strong:text-inherit briefing-table"
              style={{ fontFamily: "var(--font-serif)", color: "var(--text)" }}
            >
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.briefing}</ReactMarkdown>
            </article>

            <div
              className="mt-12 flex flex-col gap-2 border-t pt-5 font-mono text-xs"
              style={{ borderColor: "var(--paper-line)", color: "var(--text-soft)" }}
            >
              <p>
                {result.cost.prompt_tokens + result.cost.completion_tokens} tokens ·
                5 agent calls · ~
                <span style={{ color: "var(--text)" }}>
                  ${result.cost.estimated_usd.toFixed(4)}
                </span>{" "}
                in API usage
              </p>
              <details>
                <summary className="cursor-pointer transition hover:opacity-70">
                  Per-agent breakdown
                </summary>
                <ul className="mt-2 space-y-1 pl-4">
                  {result.cost.per_call.map((c, i) => (
                    <li key={i}>
                      {c.label}: {c.prompt_tokens} in / {c.completion_tokens} out
                    </li>
                  ))}
                </ul>
              </details>
            </div>
          </div>
        </section>
      )}
    </main>
  );
}
