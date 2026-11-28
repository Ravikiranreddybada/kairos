# ADR-0028: Layered prompt-injection defence

**Status:** Accepted

## Context

Literal regular expressions catch familiar direct attacks but miss Unicode obfuscation, encoded
instructions, paraphrases, multilingual attacks, and instructions embedded in retrieved or tool
data. The model must still receive operational data, so filtering user input alone is insufficient.

## Decision

Kairos applies four independent controls. Input is Unicode-normalised, stripped of zero-width
characters, inspected for encoded payloads, and assigned an auditable risk score by a replaceable
classifier interface. Tool and retrieval results are scanned, JSON-serialized, and placed inside
explicit untrusted-data delimiters before returning to the model. Tool names remain restricted to
the typed `TOOLS` registry and schemas reject extra arguments. Model output is scored again before
release. High-risk user input or output receives the existing safe refusal.

The system prompt remains byte-stable. An offline red-team corpus covers direct, paraphrased,
multilingual, encoded, role-play, indirect, SQL, exfiltration, and forbidden-action attacks in CI.

## Consequences

- Obfuscation and indirect injection receive deterministic protection without a network dependency.
- Reasons attached to scores make false positives and classifier changes reviewable.
- Delimiters reinforce the trust boundary but do not rely on model compliance as the sole control.
- Rule scoring can produce false positives; the pluggable interface permits a separately gated
  classifier later without changing graph policy.

## Alternatives

- Expanding only the original regex list does not establish tool-data or output trust boundaries.
- An online classifier would add latency, cost, availability risk, and nondeterminism to CI.
- Sanitizing suspicious text silently would destroy potentially useful source evidence.
