# ADR-0039: Gemini as a second real-model provider

Status: accepted (2026-12-14)

## Decisions

1. `KAIROS_LLM_PROVIDER=gemini` selects `llm/gemini.py`; `anthropic` and `fake` (default) are unchanged.
2. It calls the `generateContent` REST API through `httpx`, so there is no new dependency.
3. The canonical message format stays the Anthropic shape. The adapter translates, and keeps
   `thoughtSignature` on assistant blocks because Gemini rejects a tool loop without it.
4. Defaults: `gemini-3.8-flash` (strong) and `gemini-3.5-flash-lite` (fast); both have a free tier.
   Effort settings map to `thinkingLevel`. The breaker and daily spend cap wrap it like Claude.

## Consequences

- With Gemini, questions and tool results go to Google. Google's free tier may use them to improve its
  products, so use a paid key for anything but synthetic data.
- `generateContent` is labelled legacy in Google's docs (the newer one is the Interactions API).
- Unit tests use a mock transport. Nothing has run against the live API yet.
- The nightly real-model CI job still uses Claude only.
