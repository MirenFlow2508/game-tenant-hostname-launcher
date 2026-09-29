from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import httpx


class InfraiError(RuntimeError):
    def __init__(self, code: str, details: dict[str, Any], status_code: int) -> None:
        super().__init__(details.get("message", code))
        self.code = code
        self.details = details
        self.status_code = status_code


class InfraiClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.infrai.cc/v1",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=20.0,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        for attempt in range(4):
            response = self._client.request(
                method=method,
                url=path,
                params=params,
                json=body,
            )
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise RuntimeError("Infrai returned a non-JSON response")

            if response.status_code == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 0.25 * (2**attempt)
                time.sleep(delay)
                continue

            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(
                    str(error.get("code", "INFRAI_REQUEST_REJECTED")),
                    error,
                    response.status_code,
                )
            if response.status_code >= 500:
                response.raise_for_status()
            data = envelope.get("data")
            return data if isinstance(data, dict) else {"value": data}
        raise RuntimeError("Infrai retry budget exhausted")

    def create_bucket(self, name: str) -> dict[str, Any]:
        try:
            return self.request(
                method="POST",
                path="/storage/bucket/create",
                body={"name": name},
            )
        except InfraiError as exc:
            if exc.status_code == 409:
                return {"name": name}
            raise

    def add_domain(self, domain: str, tenant_id: str) -> dict[str, Any]:
        return self.request(
            method="POST",
            path="/dns/domain/add",
            body={"domain": domain, "metadata": {"tenant_id": tenant_id}},
        )

    def get_domain(self, domain: str) -> dict[str, Any]:
        return self.request(
            method="GET",
            path="/dns/domain/get",
            params={"domain": domain},
        )

    def ensure_domain(self, domain: str, tenant_id: str) -> dict[str, Any]:
        try:
            return self.get_domain(domain)
        except InfraiError as exc:
            if exc.status_code != 404:
                raise
        try:
            return self.add_domain(domain, tenant_id)
        except InfraiError as exc:
            if exc.status_code == 409:
                return self.get_domain(domain)
            raise

    def upsert_cname(self, zone_id: str, origin: str, tenant_id: str) -> dict[str, Any]:
        return self.request(
            method="PUT",
            path="/dns/record/upsert",
            body={
                "zone_id": zone_id,
                "record_type": "CNAME",
                "name": "@",
                "content": origin,
                "ttl": 300,
                "metadata": {"tenant_id": tenant_id},
            },
        )

    def presign_upload(
        self,
        bucket: str,
        key: str,
        content_type: str,
        max_bytes: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        bucket_path = quote(bucket, safe="")
        key_path = quote(key, safe="")
        return self.request(
            method="POST",
            path=f"/storage/object/presign/{bucket_path}/{key_path}",
            body={
                "op": "put",
                "expires_seconds": 900,
                "content_type": content_type,
                "max_bytes": max_bytes,
                "idempotency_key": idempotency_key,
            },
        )
