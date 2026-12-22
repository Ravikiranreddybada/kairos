# Runbook: backup and restore

Owner: the platform engineer on call. The audit ledger is a compliance record: treat losing it as
a P1 incident.

## Objectives

| Data | RPO | RTO | Met by |
|---|---|---|---|
| Decision ledger (Postgres) | 15 min | 1 h | WAL archiving / managed point-in-time recovery (PITR) |
| Other Postgres data | 15 min | 1 h | Same instance, same PITR |
| Model registry | 24 h | 1 h | Postgres backup for hosted private workspaces, object-store versioning, or a daily local backup |
| Local backends (DuckDB, SQLite, files) | the backup interval | 1 h | `kairos backup` |

The targets need Postgres for the ledger. A local backup needs the DuckDB writer lock, so it
needs a short stop of the API: it cannot give a 15-minute RPO.

## Schedule

| What | When | Where |
|---|---|---|
| PITR (WAL archiving) | Continuous; archive at least every 5 minutes; keep 14+ days | Database provider |
| Logical dump | Daily 01:30 | `infra/k8s/backup-cronjob.yaml` to the backup bucket |
| Bucket versioning for the registry and backups | Always on; lifecycle rule for old versions | Object store |
| `kairos backup` (local backends) | Daily, and before every upgrade | Encrypted volume, then off the host |
| Restore drill | Monthly (`make restore-drill`); quarterly PITR restore on real infrastructure | Scratch environment |

The daily dump is a second line of defence against provider or account loss. It does not meet the
ledger RPO.

## Set up the Postgres job

1. Enable PITR on the database. Check the earliest and latest restorable times.
2. Create the `kairos_backup` role ([tenancy.md](tenancy.md)). Without `BYPASSRLS`, `pg_dump`
   fails with a row-level security error, which is intended: it never writes a partial dump.
3. Create Secrets `kairos-backup-db` and `kairos-backup-s3`, replace the placeholders in the
   ConfigMap, then `kubectl apply -f infra/k8s/backup-cronjob.yaml`.
4. Run it once: `kubectl create job --from=cronjob/kairos-pg-backup backup-check`.
5. Alert when no job has succeeded for 26 hours.

The job uses `pg_dump` 16. Raise the image version before the server's major version passes it.

## Local backends

```bash
# stop the API and training jobs first
kairos backup --out /backups/$(date -u +%Y%m%dT%H%M%SZ)
```

Copies, for every tenant, the workspace name, the checkpointed warehouse, the ledger and memory (SQLite online backup
API) and the model registry, including its data snapshots. `manifest.json` with sha256 per file is written last, so an
interrupted backup cannot be restored. Postgres and S3 data are listed under `skipped`.

## Restore

### Local

```bash
KAIROS_DATA_DIR=/srv/kairos-restored kairos restore /backups/<name>
KAIROS_DATA_DIR=/srv/kairos-restored kairos ledger-verify
```

Every hash is checked before anything is written. The target must be empty. A mismatch or a broken
ledger chain exits 1. Point the service at the new directory only after both commands succeed.

### Postgres: point in time (preferred)

1. Stop writes (scale the API to zero).
2. Restore to a **new** instance at the time just before the damage.
3. Verify (below), then change `KAIROS_PG_DSN` to the new instance and scale up.

### Postgres: from a logical dump

```bash
aws s3 cp --recursive s3://BUCKET/postgres/YYYY/MM/DD/HHMMSSZ/ ./restore/
(cd restore && sha256sum -c kairos.dump.sha256)
# roles kairos_app and kairos_backup must exist: the dump restores their grants
createdb kairos_restored
pg_restore --exit-on-error --dbname=kairos_restored restore/kairos.dump
```

### Model registry

Restore the previous object versions under `runs/` and `snapshots/`, then `champion.json` (and
`tenants/<id>/` for other tenants). `/readyz` stays 503 until the champion manifest is readable.

## Verify (every restore and drill)

```bash
KAIROS_LEDGER_BACKEND=postgres KAIROS_PG_DSN=<application role, restored database> kairos ledger-verify
curl -fsS $URL/readyz
```

Use the application role: Kairos refuses a `BYPASSRLS` role for other tenants. `ledger-verify`
must report `ok: true` for every tenant; compare entry counts with the last known values. Chain
verification detects edits and gaps, not entries cut from the end, so the counts matter.

Record date, backup used, time taken and result.

## Status

`make restore-drill` and a dump/restore into a throwaway local Postgres were run once while this
was built. The CronJob has not run on a cluster, and no PITR restore has been done on real
infrastructure.
