# Secrets and rotation

Production secrets are sourced by External Secrets Operator into `kairos-secrets`; they are never built into an image or committed. The secret-store path prefix `PLACEHOLDER/kairos` in the manifest must be replaced during environment bootstrap.

| Secret | Owner | Rotate | Consumers |
| --- | --- | --- | --- |
| Anthropic API key | Platform + AI owner | 90 days / incident | API, workers |
| Postgres DSN | Data platform | 90 days / incident | API, workers |
| S3 access and secret keys | Platform | 90 days / incident | workers |
| API, admin, and approver keys | Security owner | 90 days / personnel change | API |
| Redis URL/credentials | Platform | 90 days / incident | API, workers |

## Rotation

1. Create the replacement value in the approved secret manager and update the matching ExternalSecret remote value.
2. Confirm the operator has refreshed `kairos-secrets` without exposing its contents (`kubectl describe externalsecret kairos-secrets`).
3. Roll the API and worker workloads. For file-mounted secrets, set the matching `KAIROS_*_FILE` value; Kairos reads the mounted file on process start, so restart each workload after a rotation.
4. Validate `/readyz`, one authenticated request, and a worker operation. Revoke the previous credential only after those checks succeed.
5. Record the rotation date and owner in the secret-manager audit record. On suspected exposure, revoke first and open an incident.
