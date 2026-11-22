"""S3-compatible artifact store (AWS S3, MinIO). Needs the `prod` extra (boto3)."""

from __future__ import annotations

from typing import Any


class S3ArtifactStore:
    def __init__(self, bucket: str, prefix: str = "", endpoint_url: str | None = None,
                 access_key: str | None = None, secret_key: str | None = None,
                 region: str | None = None, sse: str | None = None,
                 sse_kms_key_id: str | None = None) -> None:
        import boto3

        from kairos import config

        if sse is None:  # the registry factory passes no SSE: take it from Settings (P0-09)
            cfg = config.get_settings()
            sse, sse_kms_key_id = cfg.s3_sse, cfg.s3_sse_kms_key_id
        self._sse_args: dict[str, str] = {}
        if sse:
            self._sse_args["ServerSideEncryption"] = sse
            if sse == "aws:kms" and sse_kms_key_id:
                self._sse_args["SSEKMSKeyId"] = sse_kms_key_id

        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self._s3: Any = boto3.client(
            "s3", endpoint_url=endpoint_url, aws_access_key_id=access_key,
            aws_secret_access_key=secret_key, region_name=region or "us-east-1")

    def _k(self, key: str) -> str:
        return f"{self.prefix}/{key}" if self.prefix else key

    def put(self, key: str, data: bytes) -> None:
        self._s3.put_object(Bucket=self.bucket, Key=self._k(key), Body=data, **self._sse_args)

    def get(self, key: str) -> bytes:
        body: bytes = self._s3.get_object(Bucket=self.bucket, Key=self._k(key))["Body"].read()
        return body

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._s3.head_object(Bucket=self.bucket, Key=self._k(key))
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise
        return True

    def list_prefix(self, prefix: str) -> list[str]:
        out: list[str] = []
        strip = len(self.prefix) + 1 if self.prefix else 0
        for page in self._s3.get_paginator("list_objects_v2").paginate(
                Bucket=self.bucket, Prefix=self._k(prefix)):
            out += [o["Key"][strip:] for o in page.get("Contents", [])]
        return sorted(out)
