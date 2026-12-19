"""S3 blob store + CDN read path for the snapshot cache.

The framework only knows two interfaces (`BlobStore` and a blob URL); this extension replaces the
local directory store with S3 and points the frame-entry redirect at a CDN.

Writes go to S3 under `prefix`:
    PUT <bucket>/<prefix><sha256>.acc   (Content-Type: application/octet-stream, immutable Cache-Control)

Reads go to the CDN under `cdn_base` + `cdn_prefix`:
    <cdn_base>/<cdn_prefix><sha256>.acc

The suffix and Content-Type follow the app's cache codec (`App(cache_codec=...)`, default `acc`;
`json` uses `.json` / `application/json`).

The CDN is expected to pull blobs from the bucket; the app server never serves blob bytes on the
normal path. Invalidation (`app.snapshots.delete(...)`) only drops the route index entry: old blobs
stay in place for CDN redirects that are still within their short TTL, and new content produces a
new hash.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from reflux.snapshots import BlobStore

__all__ = ["S3BlobStore", "S3CacheConfig", "register"]


class S3CacheConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket: str = Field(min_length=1)
    prefix: str = ""
    cdn_base: str = Field(min_length=1)
    cdn_prefix: str = ""
    region: str | None = None
    endpoint_url: str | None = None
    path_style: bool = False


def _normalize(prefix: str) -> str:
    cleaned = prefix.strip("/")
    return f"{cleaned}/" if cleaned else ""


class S3BlobStore(BlobStore):
    """Content-addressed blobs in an S3 bucket (client is boto3-compatible, or a fake in tests)."""

    def __init__(
        self,
        client: Any,
        *,
        bucket: str,
        prefix: str = "",
        cache_control: str = "public, max-age=31536000, immutable",
        extension: str = ".acc",
        content_type: str = "application/octet-stream",
    ) -> None:
        self._client = client
        self._bucket = bucket
        self._prefix = _normalize(prefix)
        self._cache_control = cache_control
        self._extension = extension if extension.startswith(".") else f".{extension}"
        self._content_type = content_type
        self._known: set[str] = set()

    def _check(self, digest: str) -> None:
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise ValueError(f"not a snapshot digest: {digest!r}")

    def _key(self, digest: str) -> str:
        return f"{self._prefix}{digest}{self._extension}"

    @staticmethod
    def _missing(error: Exception) -> bool:
        response = getattr(error, "response", None)
        if not isinstance(response, dict):
            return False
        status = (response.get("ResponseMetadata") or {}).get("HTTPStatusCode")
        code = str((response.get("Error") or {}).get("Code") or "")
        return status == 404 or code in ("404", "NoSuchKey", "NotFound")

    def put_if_absent(self, digest: str, data: bytes) -> None:
        self._check(digest)
        if self.exists(digest):
            return
        self._client.put_object(
            Bucket=self._bucket,
            Key=self._key(digest),
            Body=data,
            ContentType=self._content_type,
            CacheControl=self._cache_control,
        )
        self._known.add(digest)

    def exists(self, digest: str) -> bool:
        self._check(digest)
        if digest in self._known:
            return True
        try:
            self._client.head_object(Bucket=self._bucket, Key=self._key(digest))
        except Exception as error:
            if self._missing(error):
                return False
            raise
        self._known.add(digest)
        return True

    def get(self, digest: str) -> bytes | None:
        self._check(digest)
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=self._key(digest))
        except Exception as error:
            if self._missing(error):
                return None
            raise
        body = response.get("Body") if isinstance(response, dict) else getattr(response, "Body", None)
        raw = body.read() if hasattr(body, "read") else bytes(body)
        self._known.add(digest)
        return raw


def make_client(config: S3CacheConfig) -> Any:
    try:
        import boto3
    except ImportError as error:
        raise RuntimeError(
            "the s3_cache extension needs boto3 — `pip install reflux[s3]`"
        ) from error
    kwargs: dict[str, Any] = {}
    if config.region:
        kwargs["region_name"] = config.region
    if config.endpoint_url:
        kwargs["endpoint_url"] = config.endpoint_url
    if config.path_style:
        from botocore.config import Config as BotoConfig

        kwargs["config"] = BotoConfig(s3={"addressing_style": "path"})
    return boto3.client("s3", **kwargs)


def register(api: Any) -> None:
    config = api.config(S3CacheConfig)
    snapshots = getattr(api.app, "snapshots", None)
    if snapshots is None:
        raise ValueError("s3_cache needs App(mode='hybrid') or App(mode='static')")
    client = make_client(config)
    snapshots.blobs = S3BlobStore(
        client,
        bucket=config.bucket,
        prefix=config.prefix,
        extension=snapshots.blob_extension,
        content_type=snapshots.blob_content_type,
    )
    snapshots.set_cdn(config.cdn_base, config.cdn_prefix)
    api.log(
        "cache.s3.installed",
        bucket=config.bucket,
        prefix=config.prefix,
        cdn_base=config.cdn_base,
        cdn_prefix=config.cdn_prefix,
    )
