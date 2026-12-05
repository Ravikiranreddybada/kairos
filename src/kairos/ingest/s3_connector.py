"""Objects under an S3 (or S3-compatible) prefix. Credentials come from ``Settings`` only."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from kairos.config import Settings
from kairos.ingest.base import SUFFIXES, IngestError, SourceRef


class S3Connector:
    name = "s3"

    def __init__(self, uri: str, settings: Settings, client: Any | None = None) -> None:
        parts = urlsplit(uri)
        if parts.scheme != "s3" or not parts.netloc:
            raise IngestError(f"expected s3://bucket/prefix, got {uri!r}")
        self.bucket = parts.netloc
        self.prefix = parts.path.lstrip("/")
        if client is None:
            import boto3

            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
            )
        self._client = client

    def list_files(self) -> Sequence[SourceRef]:
        pages = self._client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=self.prefix
        )
        refs = [
            SourceRef(f"s3://{self.bucket}/{obj['Key']}", int(obj["Size"]))
            for page in pages
            for obj in page.get("Contents", [])
            if PurePosixPath(obj["Key"]).suffix.lower() in SUFFIXES
        ]
        if not refs:
            raise IngestError(f"no {' or '.join(SUFFIXES)} objects under s3://{self.bucket}/{self.prefix}")
        return sorted(refs, key=lambda ref: ref.name)

    def read(self, ref: SourceRef) -> bytes:
        key = urlsplit(ref.name).path.lstrip("/")
        return self._client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
