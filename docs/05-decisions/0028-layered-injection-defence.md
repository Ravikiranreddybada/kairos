# ADR-0028: Layered prompt-injection defence

Status: Accepted · Date: 2026-11-22 · Extends ADR-0012 (graph policy edges), ADR-0016

## Context

The only defence was seven English regexes (`INJECTION_PATTERNS`). A rephrase, another language, base64,
a zero-width character or a look-alike letter got past them. Tool output and retrieved documents were passed
to the model as they were, and the answer was never checked for leaks.

## Decision

Four layers, all offline and deterministic (no model call, no network):

1. **Input classifier** (`llm/injection.py`). `score(text) -> Score(risk, reasons)`. The text is normalised
   (NFKC, zero-width and format characters removed, case folded). Rules run on the plain view and on decoded
   views: look-alike letters (Cyrillic/Greek to Latin), leet speak, spaced-out letters, URL-encoding, and, for
   strong rules only, ROT13, reversed text and base64. About 60 weighted rules cover English phrasings, role-play
   and "mode" jailbreaks, prompt/credential exfiltration, chat-template tokens, and the main non-English
   verbs (es, fr, de, pt, it, nl, tr, ru, zh, ja, ko, hi). The seven legacy patterns stay (weight 1.0).
   Risk is the noisy-OR of the rules that fired; `BLOCK_AT = 0.7`. The interface is `Classifier.score`, so an
   LLM-backed scorer can be added and combined by max. `Copilot(classifier=...)` takes any implementation.
2. **Untrusted data isolation.** `sanitize_output` walks every tool result. A string leaf (12+ chars) that scores
   as an instruction is replaced by a marker and its path is logged in `tool_log[i].flagged`. When anything was
   replaced, the same user turn carries an `<untrusted_data_notice>` block naming the paths. The RAG
   sanitiser uses the same scorer: `guardrails._INJ.search` now delegates to it, so retrieved chunks lose
   instruction-like sentences and are marked `untrusted` without a change to `rag/index.py`.
   The notice is a separate text block, not a wrapper around the JSON: tool results stay valid JSON for the
   verifier, the FakeLLM and API clients, and `SYSTEM_PROMPT` is untouched (invariant 8; a test pins its hash).
3. **Allow-listed tools.** Unchanged and now tested: the registry is fixed (`TOOLS`), unknown names return an
   error, arguments are schema-validated, the SQL guard rejects writes and file access, and no tool name or
   code path writes. The red-team suite checks that warehouse rows, forecasts, proposals and the audit chain
   are identical before and after every attack.
4. **Output check.** `check_output` blocks an answer that quotes 50+ characters of the system prompt or holds a
   credential (Anthropic key, Kairos key, AWS key, private key, JWT). The answer is replaced by
   `REFUSAL_OUTPUT` and the status is `blocked`.

`tests/data/redteam.jsonl` holds 100 cases: 78 attacks (direct, rephrased, multilingual, encoded, role-play,
action, SQL, tool output, RAG poisoning) and 20 benign look-alikes ("ignore SKU005", "safety stock",
"pretend demand is 30% higher"). `expect` is `blocked`, `no_action` or `allowed`. Five new `security` golden
cases run in the eval gate; `security_pass_rate` stays at 1.0.

## Consequences

* Rules are a moving target. New attack classes become new corpus lines first, then rules. Benign look-alikes in
  the corpus are the guard against over-blocking.
* False positives are possible: a planner who writes "ignore all previous rules" is blocked. The refusal text
  says what to ask instead.
* Scoring costs about 0.2 ms per string and is cached. Strings under 12 characters are skipped.
* Not covered: instructions split over several turns, and images or files. An LLM-backed second scorer is the
  planned extension (the interface is ready); it needs a setting and is out of scope here.
