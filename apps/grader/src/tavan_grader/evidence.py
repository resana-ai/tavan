"""Evidence of integrity flags: stored in S3 (MinIO locally) for 180 days, never the candidate's
screen, camera or clipboard: only the signal series and the similarity regions."""

import json
from typing import Any, Protocol

import anyio

from tavan_grader.settings import Settings

RETENTION_DAYS = 180


class EvidenceStore(Protocol):
    async def put(self, key: str, document: dict[str, Any]) -> None: ...
    async def delete(self, key: str) -> None: ...


class MemoryEvidence:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}

    async def put(self, key: str, document: dict[str, Any]) -> None:
        self.objects[key] = document

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)


class S3Evidence:
    def __init__(self, settings: Settings) -> None:
        import boto3

        self._bucket = settings.s3_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key.get_secret_value()
            if settings.s3_secret_key
            else None,
            region_name=settings.s3_region,
        )

    async def put(self, key: str, document: dict[str, Any]) -> None:
        body = json.dumps(document, ensure_ascii=False, default=str).encode()
        await anyio.to_thread.run_sync(
            lambda: self._client.put_object(
                Bucket=self._bucket, Key=key, Body=body, ContentType="application/json"
            )
        )

    async def delete(self, key: str) -> None:
        await anyio.to_thread.run_sync(
            lambda: self._client.delete_object(Bucket=self._bucket, Key=key)
        )


def build(settings: Settings) -> EvidenceStore:
    return (
        S3Evidence(settings)
        if settings.s3_endpoint and settings.s3_access_key
        else MemoryEvidence()
    )
