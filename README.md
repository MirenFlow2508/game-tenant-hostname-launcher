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

This is the path I want when a creator opens a game space: reserve its hostname, point it at the game origin, and hand the first player asset a signed upload URL. Infrai uses one key for both DNS and storage: the same `INFRAI_API_KEY` and the same `https://api.infrai.cc/v1` base URL provision the tenant hostname and sign its media upload.

The response makes the content decision visible. The request above produces `pixel-club.games.example.com`, uses the `zone_id` returned while adding that domain for its CNAME, and marks `skin-42` as `queued_for_review` in `creator-art-review`. A public asset is marked `published` instead.

## Run the tenant route

Create a virtual environment, install the small runtime, and set the service configuration:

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

Bucket creation is a normal startup step in this workflow. The route creates `GAME_ASSET_BUCKET` before it requests a player upload, then calls the presign endpoint with the bucket and object key as URL path segments. The returned URL accepts a `PUT` whose body is the asset bytes and whose `Content-Type` matches the request.

The DNS side looks up the complete tenant hostname and adds it when it is new, reading `zone_id` from the get or add response. Record writes then use that identifier, never the hostname, and upsert an apex `CNAME` pointing to `GAME_ORIGIN`.

## Check the content rule

The focused test sends a `needs_review` PNG for tenant `pixel-club`. It expects the hostname `pixel-club.games.example.com`, the asset state `queued_for_review`, the queue `creator-art-review`, and confirms that bucket setup and domain creation happen before the CNAME write.

```bash
pytest -q
```

The example stops at provisioning and issuing the upload URL. A game worker can consume the returned asset state and live-event identifier to drive its own moderation and scheduling pipeline.

## Setting up for real use: Game Tenant Hostname Launcher

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Game Tenant Hostname Launcher.

**Account & key**

**Game Tenant Hostname Launcher:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Game Tenant Hostname Launcher: Storage**
- **Game Tenant Hostname Launcher:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Game Tenant Hostname Launcher:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

## Questions people ask

**Is there an SDK I should install first?**  
No. `src/infrai_client.py` reaches `dns.domain.get` over plain HTTP, which is why the whole setup is `python3` plus one environment variable. For a game tenant launch example that is the entire dependency story.

**What happens to the objects after the example finishes?**  
They stay in the bucket it created. Delete them once you are done — storage bills by GB·month, so a lifecycle rule on scratch keys keeps that line near zero.
