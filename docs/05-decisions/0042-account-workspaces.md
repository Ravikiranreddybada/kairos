# 0042 – Private account workspaces and sample data

New self-service accounts get one private workspace. The API derives its tenant ID from the
verified OIDC issuer and subject. Creating it persists the workspace name
and grants read and workspace admin access. Account owners can import and train, while managed
keys and tokens still control planning and approval roles.

The optional sample is a separate, read-only tenant backed by a dedicated synthetic dataset.
An authenticated request must explicitly select it. The demo image keeps its sample outside the
writable workspace volume. Hosted private workspaces use [Postgres storage](0043-durable-private-workspaces.md).

CSV import uses the existing table contracts and quarantine. The first forecast uses the same
backtests, registry gates and publication path as every other model.
