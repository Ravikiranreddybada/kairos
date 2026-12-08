# Logging

Kairos writes structured JSON only to stderr. Never put request bodies, API keys,
authorization headers, or source files in a log field. Application logs include a
`trace_id`; tenant-scoped callers should add a `tenant_id` field only when needed
for operations, never as a Grafana dashboard variable available to untrusted users.

## Local search

`docker compose up` starts Loki, Promtail and Grafana. Open Grafana on port 3000 (or `GRAFANA_PORT`),
select the **Loki** datasource, and use:

```logql
{container=~".*api.*"} | json | trace_id="<x-trace-id>"
```

The local Loki retention period is seven days. Its volume is operational data:
back it up only under the same access policy as production logs.

## Kubernetes

`infra/k8s/logging.yaml` is a DaemonSet example. Create its ConfigMap from
`infra/promtail.yml` after setting the cluster-local Loki service URL, then apply
the manifest. Limit access to Loki and Grafana to operators; logs may contain
business identifiers and exception details. The manifest deliberately does not
collect request bodies.

For an incident, start with the request `x-trace-id`, find the JSON logs in Loki,
then correlate the span and parent span fields. Retention, object storage, and
access auditing are deployment choices; document them alongside the managed Loki
service before using this example in production.
