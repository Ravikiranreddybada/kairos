# Runbook: encryption at rest and in transit

Cloud-neutral. Where an example is AWS-shaped, use your provider's equivalent.

## What the application enforces

With `KAIROS_ENV=prod` the process refuses to start unless:

* `KAIROS_PG_DSN`, when set, contains `sslmode=verify-full` or `sslmode=require`
  (prefer `verify-full` with the provider's CA: `require` does not check the server's identity);
* `KAIROS_ARTIFACT_BACKEND=s3` comes with `KAIROS_S3_SSE=aws:kms` or `AES256`. Every artifact
  upload then asks for that encryption, with `KAIROS_S3_KMS_KEY_ID` if given.

It cannot see disk encryption. That part is set up and checked by the platform.

## What must be encrypted, and who owns the key

| Data | How | Key owner |
|---|---|---|
| Postgres (warehouse, ledger, memory, API keys, idempotency, quarantine) | Managed-database storage encryption with a customer-managed key. Usually it can only be chosen when the instance is created; to encrypt an existing one, restore a snapshot into a new encrypted instance | Platform / security |
| WAL archive, snapshots, replicas | Same key policy as the database; check each copy region | Platform |
| Model registry (S3) | SSE-KMS per upload **and** bucket default encryption; bucket policy denying unencrypted or non-TLS requests | Platform |
| Postgres dumps (backup CronJob) | `--sse aws:kms` with a separate backup key | Platform / security |
| Kubernetes volumes (`/data`, local backends) | Encrypted StorageClass | Platform |
| Local `kairos backup` output | Not encrypted by Kairos: write it to an encrypted volume, or encrypt it before copying it anywhere | Operator |
| Redis (cache, limiter, idempotency, spend) | Provider at-rest encryption; use `rediss://` | Platform |
| Secrets | Secrets manager or encrypted Kubernetes Secrets | Security |

## KMS key setup

1. Create separate keys for data (database, volumes, registry) and for backups.
2. Key administrators and key users are different principals. The application role gets
   encrypt, decrypt and generate-data-key on the data key only. The backup job can encrypt with
   the backup key; only the restore role can decrypt with it.
3. Enable audit logging of key use, and protect keys against immediate deletion.

## Rotation

* Enable yearly automatic key rotation. Old key versions stay available, so old data still reads.
* Moving to a **different** key does not re-encrypt existing objects or storage. Copy objects in
  place with the new key, or restore the database into a new instance, then verify before
  disabling the old key.
* Never delete a key that any backup still depends on.

## Verify (after setup, then quarterly)

```bash
kairos doctor                                  # exits 1 on any failure
```

`doctor` checks the settings, the live Postgres connection (`postgres.tls.live`), the S3 bucket
default encryption and Redis TLS in prod. `disk.encryption` is always a warning for local
backends. Then confirm what it cannot:

```bash
aws s3api head-object --bucket "$KAIROS_S3_BUCKET" --key champion.json   # ServerSideEncryption
aws rds describe-db-instances --query 'DBInstances[].[DBInstanceIdentifier,StorageEncrypted,KmsKeyId]'
kubectl get storageclass -o yaml                                          # encryption parameters
```

Record the date and result of each check. No real keys or encrypted instances have been created
from this repository.
