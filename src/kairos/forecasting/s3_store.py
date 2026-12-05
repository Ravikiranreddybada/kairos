"""S3-compatible artifact storage, imported only when explicitly configured."""

from __future__ import annotations

from typing import Any


class S3ArtifactStore:
    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        region: str = "us-east-1",
        prefix: str = "",
        sse: str | None = None,
        kms_key_id: str | None = None,
    ) -> None:
        import boto3

        self.bucket = bucket
        self.prefix = prefix  # "" for the default tenant, "tenants/<id>/" otherwise
        self._encryption: dict[str, str] = {}
        if sse:
            self._encryption["ServerSideEncryption"] = sse
            if sse == "aws:kms" and kms_key_id:
                self._encryption["SSEKMSKeyId"] = kms_key_id
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )

    def create_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except Exception:
            self._client.create_bucket(Bucket=self.bucket)

    def put(self, key: str, content: bytes, *, immutable: bool = False) -> None:
        if immutable and self.exists(key):
            raise FileExistsError(f"immutable artifact already exists: {key}")
        self._client.put_object(
            Bucket=self.bucket, Key=self.prefix + key, Body=content, **self._encryption
        )

    def get(self, key: str) -> bytes:
        return self._client.get_object(Bucket=self.bucket, Key=self.prefix + key)["Body"].read()

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket, Key=self.prefix + key)
            return True
        except Exception:
            return False

    def list(self, prefix: str) -> list[str]:
        paginator = self._client.get_paginator("list_objects_v2")
        wanted = self.prefix + prefix.rstrip("/") + "/"
        pages = paginator.paginate(Bucket=self.bucket, Prefix=wanted)
        return sorted(
            obj["Key"].removeprefix(self.prefix)
            for page in pages
            for obj in page.get("Contents", [])
        )
