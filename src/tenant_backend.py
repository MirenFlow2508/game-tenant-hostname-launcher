from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field, field_validator

if TYPE_CHECKING:
    from .infrai_client import InfraiClient


class PlayerAsset(BaseModel):
    asset_id: str = Field(min_length=1, max_length=80)
    player_id: str = Field(min_length=1, max_length=80)
    content_type: str = Field(pattern=r"^(image|audio|video)/")
    size_bytes: int = Field(gt=0, le=25_000_000)
    visibility: Literal["public", "needs_review"]


class LiveEvent(BaseModel):
    event_id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=120)
    starts_at: str = Field(min_length=1)


class ModerationQueue(BaseModel):
    queue_name: str = Field(min_length=1, max_length=80)
    reviewer_team: str = Field(min_length=1, max_length=80)


class TenantLaunchRequest(BaseModel):
    tenant_id: str = Field(min_length=2, max_length=40)
    asset: PlayerAsset
    live_event: LiveEvent
    moderation: ModerationQueue

    @field_validator("tenant_id")
    @classmethod
    def tenant_id_is_dns_safe(cls, value: str) -> str:
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", value):
            raise ValueError("tenant_id must be a lowercase DNS label")
        return value


class TenantLaunchResult(BaseModel):
    tenant_id: str
    hostname: str
    zone_id: str
    asset_key: str
    upload_url: str
    asset_state: Literal["published", "queued_for_review"]
    moderation_queue: str | None
    live_event_id: str


@dataclass(frozen=True)
class TenantSettings:
    parent_domain: str
    game_origin: str
    asset_bucket: str

    @classmethod
    def from_environment(cls) -> "TenantSettings":
        return cls(
            parent_domain=os.environ["GAME_PARENT_DOMAIN"],
            game_origin=os.environ["GAME_ORIGIN"],
            asset_bucket=os.environ.get("GAME_ASSET_BUCKET", "player-media"),
        )


def asset_destination(request: TenantLaunchRequest) -> tuple[str, str | None]:
    if request.asset.visibility == "needs_review":
        return "queued_for_review", request.moderation.queue_name
    return "published", None


def provision_tenant(
    client: "InfraiClient",
    settings: TenantSettings,
    request: TenantLaunchRequest,
) -> TenantLaunchResult:
    hostname = f"{request.tenant_id}.{settings.parent_domain}"
    asset_key = f"{hostname}/players/{request.asset.player_id}/{request.asset.asset_id}"
    state, queue = asset_destination(request)

    client.create_bucket(settings.asset_bucket)
    domain = client.ensure_domain(hostname, request.tenant_id)
    zone_id = str(domain["zone_id"])
    client.upsert_cname(zone_id, settings.game_origin, request.tenant_id)

    stable_id = hashlib.sha256(
        f"{request.tenant_id}:{request.asset.asset_id}".encode("utf-8")
    ).hexdigest()
    signed = client.presign_upload(
        settings.asset_bucket,
        asset_key,
        request.asset.content_type,
        request.asset.size_bytes,
        stable_id,
    )
    return TenantLaunchResult(
        tenant_id=request.tenant_id,
        hostname=hostname,
        zone_id=zone_id,
        asset_key=asset_key,
        upload_url=str(signed["url"]),
        asset_state=state,
        moderation_queue=queue,
        live_event_id=request.live_event.event_id,
    )
