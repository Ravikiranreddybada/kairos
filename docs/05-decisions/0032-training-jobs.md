# ADR 0032: Training as a job

## Context

API background tasks disappear on pod failure and provide no durable status.

## Decision

Create a job run before launching training. Local deployments use an in-process launcher; clusters use a Kubernetes Job with bounded retries and deadline. The per-tenant training lock remains mandatory.

## Consequences

Callers can poll status; production needs a shared JobStore implementation before multi-replica use.
