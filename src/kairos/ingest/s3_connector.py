"""S3-prefix connector (CSV or Parquet objects). Credentials come from ``Settings`` only."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from kairos.config import Settings
from kairos.ingest.base import IngestError, RawFile

SUPPORTED = (".csv", ".parquet")


class S3Connector:
    name = "s3"

    def __init__(self, client: Any, bucket: str) -> None:
        self._s3 = client
        self.bucket = bucket

    @classmethod
    def from_settings(cls, settings: Settings) -> S3Connector:
        if not settings.s3_bucket:
            raise IngestError("s3 connector needs a bucket: set KAIROS_S3_BUCKET")
        import boto3

        client = boto3.client(
            "s3", endpoint_url=settings.s3_endpoint_url, aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key, region_name=settings.s3_region or "us-east-1")
        return cls(client, settings.s3_bucket)

    def fetch(self, source: str) -> Iterator[RawFile]:
        prefix = source.lstrip("/")
        keys: list[str] = []
        for page in self._s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
            keys += [o["Key"] for o in page.get("Contents", []) if o["Key"].lower().endswith(SUPPORTED)]
        for key in sorted(keys):
            yield RawFile(key, self._s3.get_object(Bucket=self.bucket, Key=key)["Body"].read())
