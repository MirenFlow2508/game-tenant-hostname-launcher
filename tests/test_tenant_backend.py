from src.tenant_backend import TenantLaunchRequest, TenantSettings, provision_tenant


class RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def create_bucket(self, name: str) -> dict[str, object]:
        self.calls.append(("bucket", name))
        return {"name": name}

    def ensure_domain(self, domain: str, tenant_id: str) -> dict[str, object]:
        self.calls.append(("domain", domain))
        return {"zone_id": "zone_arcade"}

    def upsert_cname(
        self, zone_id: str, origin: str, tenant_id: str
    ) -> dict[str, object]:
        self.calls.append(("cname", (zone_id, origin)))
        return {"record_id": "record_1"}

    def presign_upload(
        self,
        bucket: str,
        key: str,
        content_type: str,
        max_bytes: int,
        idempotency_key: str,
    ) -> dict[str, object]:
        self.calls.append(("presign", (bucket, key, content_type, max_bytes)))
        return {"url": "https://uploads.example/signed"}


def test_review_asset_is_routed_after_tenant_dns_is_ready() -> None:
    request = TenantLaunchRequest.model_validate(
        {
            "tenant_id": "pixel-club",
            "asset": {
                "asset_id": "skin-42",
                "player_id": "player-7",
                "content_type": "image/png",
                "size_bytes": 42000,
                "visibility": "needs_review",
            },
            "live_event": {
                "event_id": "launch-night",
                "title": "Launch Night",
                "starts_at": "2026-09-20T18:00:00Z",
            },
            "moderation": {
                "queue_name": "creator-art-review",
                "reviewer_team": "trust-art",
            },
        }
    )
    client = RecordingClient()

    result = provision_tenant(
        client,
        TenantSettings("games.example.com", "edge.game.example", "player-media"),
        request,
    )

    assert result.hostname == "pixel-club.games.example.com"
    assert result.zone_id == "zone_arcade"
    assert result.asset_state == "queued_for_review"
    assert result.moderation_queue == "creator-art-review"
    assert result.asset_key.startswith("pixel-club.games.example.com/players/")
    assert client.calls[:3] == [
        ("bucket", "player-media"),
        ("domain", "pixel-club.games.example.com"),
        ("cname", ("zone_arcade", "edge.game.example")),
    ]
