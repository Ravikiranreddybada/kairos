# Runbook: encryption at rest

Scope: data that Kairos writes to disk or object storage. Transport encryption (TLS to clients) is a separate control.

## What is encrypted, and by what

| Data | Where | Control | Enforced by Kairos |
|---|---|---|---|
| Warehouse, ledger, memory, keystore (Postgres mode) | Managed Postgres | Provider disk encryption (KMS key) + TLS in transit | Prod refuses to start unless the DSN has `sslmode=verify-full`, `verify-ca` or `require` |
| Model registry artifacts | S3 / MinIO bucket | SSE-KMS (`aws:kms`) or SSE-S3 (`AES256`) | Prod refuses `artifact_backend=s3` without `KAIROS_S3_SSE`; every upload carries the SSE headers |
| Database backups and snapshots | Provider | Same KMS key as the database | Checked by operators (see Verify) |
| Local DuckDB/SQLite files (`var/`, dev and single-node only) | Host disk | Encrypted volume (LUKS, EBS, PD) | Not enforced. Do not use local mode for customer data in prod |

## Settings

```bash
KAIROS_ENV=prod
KAIROS_PG_DSN='postgresql://user:***@db.internal:5432/kairos?sslmode=verify-full'
KAIROS_ARTIFACT_BACKEND=s3
KAIROS_S3_BUCKET=kairos-models
KAIROS_S3_SSE=aws:kms                  # or AES256
KAIROS_S3_SSE_KMS_KEY_ID=arn:aws:kms:...:key/...   # optional; omit to use the bucket's default key
```

If `KAIROS_ENV=prod` and a rule is broken, the API and CLI fail at start-up with a message that names the setting.

## Key ownership and rotation

- **Owner:** the platform team owns the KMS keys. The application role can use the key (`kms:GenerateDataKey`, `kms:Decrypt`) but cannot change its policy or delete it.
- **One key per environment.** Never share a key between prod and staging.
- **Rotation:** turn on automatic annual rotation on the KMS key. Provider rotation keeps old key versions, so old objects stay readable. No re-upload is needed.
- **Compromise:** disable the key, create a new one, set the bucket default and `KAIROS_S3_SSE_KMS_KEY_ID`, then re-copy objects in place (`aws s3 cp --recursive` with the new key). Rotate DB credentials at the same time.
- **Key deletion** is a destructive, scheduled action with a waiting period of 7 days or more. Never delete a key that backups still need.

## Verify

```bash
kairos doctor            # PASS/FAIL list; exit 1 on any FAIL. Add --json for machines
```

Checks: `db_tls`, `artifact_sse`, `dev_keys`, `cors`. A FAIL on config validation means prod would not start.
Output never prints a DSN or a secret.

Manual checks, outside Kairos:

```bash
aws s3api get-bucket-encryption --bucket kairos-models
aws s3api head-object --bucket kairos-models --key kairos/runs/<run>/manifest.json   # ServerSideEncryption present
aws rds describe-db-instances --query 'DBInstances[].StorageEncrypted'               # true
psql "$KAIROS_PG_DSN" -c 'SHOW ssl;' -c 'SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid();'
```

Other clouds: use the same controls under other names (Azure Storage CMK, GCS CMEK, Cloud SQL CMEK).

## Not covered

- Application-level (field) encryption. The decision ledger is tamper-evident (hash chain), not secret.
- Existing objects uploaded before SSE was set. Re-copy them in place.
