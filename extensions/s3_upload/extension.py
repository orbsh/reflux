"""Signed direct uploads to an S3-compatible bucket (S3, OSS via `endpoint_url`).

The page's upload field never posts its bytes to reflux: it asks this extension's sign endpoint
(`reflux.upload_sign`, ADR 0014) for one short-lived presigned PUT URL and then sends the file
straight to the bucket. The framework owns the endpoint, the boot answer and the page adapter; the
extension supplies the signature and the object key.

Credentials come from boto3's default chain (environment, instance role, shared config), never from
extension config. The object key is generated here — configured prefix, a random id and the
sanitized basename — never taken from the client. `ContentType` is signed, so the browser must PUT
the same header the sign answer names; a presigned PUT does not bound the object size.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["S3UploadConfig", "make_client", "register"]


class S3UploadConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket: str = Field(min_length=1)
    prefix: str = ""
    region: str | None = None
    endpoint_url: str | None = None
    path_style: bool = False
    expires: int = Field(default=600, gt=0, le=604800)
    require_user: bool = True


def _normalize(prefix: str) -> str:
    cleaned = prefix.strip("/")
    return f"{cleaned}/" if cleaned else ""


def _safe_name(name: str) -> str:
    """The browser-reported filename reduced to one safe key segment (never a path)."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in base)
    cleaned = cleaned.strip("._") or "file"
    return cleaned[:120]


def make_client(config: S3UploadConfig) -> Any:
    try:
        import boto3
    except ImportError as error:
        raise RuntimeError(
            "the s3_upload extension needs boto3 — `pip install reflux[s3]`"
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
    config = api.config(S3UploadConfig)
    client = make_client(config)
    prefix = _normalize(config.prefix)

    async def sign(request: Any, payload: dict[str, Any]) -> Any:
        if config.require_user and request.user is None:
            return 401, "sign-in required"
        name = payload.get("name")
        size = payload.get("size")
        kind = payload.get("type")
        if not isinstance(name, str) or not name:
            return 400, "sign request needs a name"
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            return 400, "sign request needs a size"
        if not isinstance(kind, str) or "\r" in kind or "\n" in kind:
            return 400, "sign request needs a type"
        content_type = kind or "application/octet-stream"
        key = f"{prefix}{uuid.uuid4().hex}-{_safe_name(name)}"
        url = client.generate_presigned_url(
            "put_object",
            Params={"Bucket": config.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=config.expires,
        )
        api.log("upload.s3.signed", key=key, size=size, content_type=content_type)
        return {
            "url": url,
            "method": "PUT",
            "headers": {"Content-Type": content_type},
            "key": key,
        }

    api.hook("reflux.upload_sign", sign, exclusive=True)
    api.log(
        "upload.s3.installed",
        bucket=config.bucket,
        prefix=config.prefix,
        endpoint_url=config.endpoint_url,
        expires=config.expires,
        require_user=config.require_user,
    )
