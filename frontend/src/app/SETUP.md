# Frontend redesign — setup

## Files to replace
- `src/app/page.tsx`
- `src/app/globals.css`
- `src/app/layout.tsx` (adds Google Fonts: JetBrains Mono, Source Serif 4, Inter)

No new npm packages needed — this reuses `react-markdown` from before.

## What changed, and why

**Design direction:** technical/dev-tool aesthetic, not a generic AI-app
look. Two deliberate "registers":

- **Working state** (graphite-blue `#12151c`, monospace, faint grid
  texture) — feels like an instrument panel / build log while agents run.
- **Delivered state** (warm paper `#faf8f3`, serif body) — feels like
  reading an actual finished report once the briefing is ready.

Amber (`#c9a961`) is the one accent color tying both together — used for
the pipeline dots, the focus states, and the "Fact-checked" badge. It's
intentionally not blue (generic "AI" color) or Claude's own orange.

**Signature element:** the 5-node pipeline indicator across the top of
the live section — Plan → News → Culture → Write → Verify. Each node
fills in as that agent's real status text arrives in the stream, with a
connecting line animating between them. This is the one "memorable"
piece, and it's specific to this product (a 5-agent pipeline) rather than
a generic spinner or progress bar.

**Typography:** JetBrains Mono for the live log (status text, timestamps
— genuinely earns a monospace font). Source Serif 4 for the finished
briefing (readable, feels like a real document). Inter for headings and
UI chrome. Three fonts doing three different jobs, not one font stretched
across everything.

## Test it
1. Replace the 3 files
2. Run both servers as usual
3. Try it in **mock mode** first (`USE_FAKE_PIPELINE=true` in `.env`) —
   since it finishes in ~7 seconds, this is the fastest way to see the
   full pipeline animation (all 5 nodes lighting up) without waiting or
   spending tokens
4. Switch back to real mode when you're happy with how it looks
