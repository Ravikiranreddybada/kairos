# Incident playbook

## Availability burn
Symptom: multi-window 5xx budget burn. Check traces and recent deploys; roll back the canary or restore a dependency; escalate to platform on-call.

## Latency burn
Symptom: p95 API latency exceeds the SLO. Check queue depth, database latency and LLM provider health; scale workers or shed nonessential traffic; escalate to the service owner.

## LLM breaker
Symptom: an LLM tier is open. Check provider status, budget and authentication; wait for the configured probe or switch to the approved fallback; escalate to AI owner.

## Ledger chain
Symptom: ledger integrity gauge is zero. Stop approvals, preserve evidence, run ledger verification and escalate immediately to security and compliance.

## Queue saturation
Symptom: bounded executor queue exceeds 90%. Check long-running requests, scale workers or reduce intake; escalate to platform if capacity cannot recover.
