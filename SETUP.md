# Mock mode — test the frontend without spending real API tokens

## What this is
`fake_pipeline.py` mimics the real 5-agent pipeline's exact shape and
timing pattern, but finishes in ~7 seconds using pre-written sample data
instead of real API calls. Zero cost, zero rate limits, perfect for
testing and tweaking the frontend UI repeatedly.

## Setup

1. Download `fake_pipeline.py` and `main.py`, put both in
   `Desktop\Job intel crew\` (replacing your existing `main.py`)

2. Open your `.env` file and add one line:
   ```
   USE_FAKE_PIPELINE=true
   ```

3. Start the backend as usual:
   ```
   uvicorn main:app --reload
   ```

   You should see this printed when it starts:
   ```
   *** Running in MOCK mode — no real API calls will be made. ***
   ```

4. Use the frontend exactly as before — type any company/role, click
   Research. It'll finish in about 7 seconds with realistic-looking
   (but fake) results.

## Switching back to the real pipeline

Open `.env` and either:
- Delete the `USE_FAKE_PIPELINE=true` line, or
- Change it to `USE_FAKE_PIPELINE=false`

Then restart `uvicorn`. You'll see the mock-mode message disappear,
confirming you're back to real agents and real API calls.

## When to use which

- **Mock mode**: tweaking colors, layout, animations, the cost footer
  display, error states — anything about how things LOOK
- **Real mode**: final testing before considering a feature done, or
  when you specifically want to verify the real research pipeline works

This keeps your daily Groq token quota available for when you actually
need real research, instead of burning it on "does this button look
right" iterations.
