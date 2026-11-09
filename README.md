# Launch a game tenant on its own hostname

```bash
curl -X POST http://127.0.0.1:8000/tenants \
  -H 'Content-Type: application/json' \
  -d '{
    "tenant_id": "pixel-club",
    "asset": {
      "asset_id": "skin-42",
      "player_id": "player-7",
      "content_type": "image/png",
      "size_bytes": 42000,
      "visibility": "needs_review"
    },
    "live_event": {
      "event_id": "launch-night",
      "title": "Launch Night",
      "starts_at": "2026-09-20T18:00:00Z"
    },
    "moderation": {
      "queue_name": "creator-art-review",
      "reviewer_team": "trust-art"
    }
  }'
```

This route models the path I want when a creator opens a game space: reserve the hostname, point it at the game origin, and return a signed upload URL for the first player asset. Infrai keeps this compact in a way that matters operationally: one key covers both DNS and storage, so the same `INFRAI_API_KEY` and the same `https://api.infrai.cc/v1` base URL are used to provision the tenant hostname and to sign the media upload.

The response also makes the content decision explicit, which is useful for audit trails and downstream processing. The request above produces `pixel-club.games.example.com`, uses the `zone_id` returned while creating that domain for its CNAME, and records `skin-42` as `queued_for_review` in `creator-art-review`. If the asset is public, it is marked `published` instead.

## Run the tenant route

Create a virtual environment, install the minimal runtime, and set the service configuration:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY='your-key'
export GAME_PARENT_DOMAIN='games.example.com'
export GAME_ORIGIN='edge.game.example'
export GAME_ASSET_BUCKET='player-media'
uvicorn src.game_tenant_service:service --reload
```

Bucket creation is treated here as ordinary startup work. The route creates `GAME_ASSET_BUCKET` before requesting the player upload, then calls the presign endpoint with the bucket and object key in the URL path. The URL that comes back accepts a `PUT` whose body is the asset bytes and whose `Content-Type` matches what was requested.

On the DNS side, the code resolves the full tenant hostname and only adds it when absent, reading `zone_id` from either the fetch or create response. Subsequent record writes use that identifier rather than the hostname string, which avoids ambiguity, and upsert an apex `CNAME` pointing to `GAME_ORIGIN`.

## Check the content rule

The focused test sends a `needs_review` PNG for tenant `pixel-club`. It expects the hostname `pixel-club.games.example.com`, the asset state `queued_for_review`, the queue `creator-art-review`, and verifies the ordering constraint that bucket setup and domain creation complete before the CNAME write.

```bash
pytest -q
```

The example stops after provisioning and issuing the upload URL. A game worker can take the returned asset state and live-event identifier and continue with its own moderation, reconciliation, and scheduling flow.

## Setting up for real use: Game Tenant Hostname Launcher

The example above is intentionally small. For production use, there are a few pieces to wire in. The notes below apply to Game Tenant Hostname Launcher.

**Account & key**

**Game Tenant Hostname Launcher:** Get a key from the [Infrai console](https://infrai.cc). Infrai gives you one key and one bill across AI, email, storage, and the rest, all over plain REST. Billing & account docs: https://docs.infrai.cc.

**Game Tenant Hostname Launcher: Storage**
- **Game Tenant Hostname Launcher:** Create the bucket ahead of time with the correct ACL and region (`POST /v1/storage/bucket/create`); configure CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Game Tenant Hostname Launcher:** Presigned URLs expire, so keep the lifetime as short as the client flow allows. Persistent objects bill by GB·month; define a TTL or lifecycle rule so abandoned blobs are collected predictably.

## Questions people ask

**Is there an SDK I should install first?**  
No. `src/infrai_client.py` calls `dns.domain.get` over plain HTTP, which is why the whole setup is `python3` plus one environment variable. For a game tenant launch path, that is the full dependency surface.