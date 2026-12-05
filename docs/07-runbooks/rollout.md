# API canary rollout

`infra/k8s/rollout.yaml` is the Argo Rollouts alternative to the plain API
Deployment in `infra/k8s/kairos.yaml`. Do not remove the Deployment until a
cluster has installed Argo Rollouts and one canary completed successfully.

The rollout sends 10%, then 50%, then 100% of traffic to the new revision. At
each analysis point it checks five-minute 5xx rate (<1%) and p95 API latency
(<2 seconds). A failed analysis automatically aborts and restores stable traffic.

```bash
kubectl argo rollouts get rollout kairos-api-canary --watch
kubectl argo rollouts promote kairos-api-canary
kubectl argo rollouts abort kairos-api-canary
kubectl argo rollouts undo kairos-api-canary
```

Abort for elevated errors, latency, readiness failures, or a suspected security
regression. The API image must always be an immutable digest.
