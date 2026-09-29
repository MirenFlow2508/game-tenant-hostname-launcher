from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException

from .infrai_client import InfraiClient, InfraiError
from .tenant_backend import (
    TenantLaunchRequest,
    TenantLaunchResult,
    TenantSettings,
    provision_tenant,
)

service = FastAPI(title="Game tenant launcher")


@service.post("/tenants", response_model=TenantLaunchResult, status_code=201)
def launch_tenant(request: TenantLaunchRequest) -> TenantLaunchResult:
    client = InfraiClient(
        api_key=os.environ["INFRAI_API_KEY"],
        base_url="https://api.infrai.cc/v1",
    )
    try:
        return provision_tenant(client, TenantSettings.from_environment(), request)
    except InfraiError as exc:
        status = exc.status_code if 400 <= exc.status_code < 500 else 502
        raise HTTPException(
            status_code=status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    finally:
        client.close()
