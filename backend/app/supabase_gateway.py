from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from . import config


_transport: httpx.AsyncBaseTransport | None = None


def _client() -> httpx.AsyncClient:
    timeout = httpx.Timeout(config.SUPABASE_REQUEST_TIMEOUT_SECONDS, write=60.0)
    return httpx.AsyncClient(timeout=timeout, transport=_transport)


def _headers(access_token: str | None, content_type: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": config.SUPABASE_PUBLISHABLE_KEY,
    }
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def _raise_for_response(response: httpx.Response) -> None:
    if response.is_success:
        return
    status_code = response.status_code
    if status_code in {400, 401, 403, 404, 409, 413, 422}:
        messages = {
            400: "Supabase rejected this request. Check that all database migrations are applied and submitted fields are valid.",
            401: "Supabase rejected this session. Sign in again.",
            403: "Supabase denied this action. Check case ownership and row-level security policies.",
            404: "The requested Supabase resource was not found.",
            409: "The Supabase record conflicts with an existing record.",
            413: "The uploaded file exceeds the Supabase Storage size limit.",
            422: "Supabase could not accept this record. Check the migration and submitted fields.",
        }
        raise HTTPException(status_code=status_code, detail=messages[status_code])
    raise HTTPException(status_code=502, detail="The Supabase service returned an unexpected error.")


async def request_json(
    method: str,
    path: str,
    access_token: str | None,
    *,
    params: dict[str, str] | None = None,
    payload: Any = None,
    prefer: str | None = None,
) -> Any:
    headers = _headers(access_token)
    if prefer:
        headers["Prefer"] = prefer
    try:
        async with _client() as client:
            response = await client.request(
                method,
                f"{config.SUPABASE_URL}{path}",
                headers=headers,
                params=params,
                json=payload,
            )
    except httpx.TimeoutException as error:
        raise HTTPException(status_code=504, detail="Supabase timed out. Retry the request.") from error
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail="Supabase could not be reached.") from error
    _raise_for_response(response)
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Supabase returned an invalid response.") from error


async def request_bytes(
    method: str,
    path: str,
    access_token: str,
    *,
    content: bytes | None = None,
    content_type: str | None = None,
    payload: Any = None,
) -> bytes:
    try:
        async with _client() as client:
            response = await client.request(
                method,
                f"{config.SUPABASE_URL}{path}",
                headers=_headers(access_token, content_type),
                content=content,
                json=payload,
            )
    except httpx.TimeoutException as error:
        raise HTTPException(status_code=504, detail="Supabase Storage timed out. Retry the request.") from error
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail="Supabase Storage could not be reached.") from error
    _raise_for_response(response)
    return response.content


async def verify_access_token(access_token: str) -> dict[str, Any]:
    user = await request_json("GET", "/auth/v1/user", access_token)
    if not isinstance(user, dict) or not isinstance(user.get("id"), str):
        raise HTTPException(status_code=401, detail="Supabase returned an invalid user session.")
    return user


async def select(table: str, params: dict[str, str], access_token: str) -> list[dict[str, Any]]:
    result = await request_json("GET", f"/rest/v1/{table}", access_token, params=params)
    if not isinstance(result, list):
        raise HTTPException(status_code=502, detail="Supabase returned an invalid table response.")
    return result


async def insert(table: str, payload: dict[str, Any], access_token: str) -> list[dict[str, Any]]:
    result = await request_json(
        "POST",
        f"/rest/v1/{table}",
        access_token,
        payload=payload,
        prefer="return=representation",
    )
    if not isinstance(result, list):
        raise HTTPException(status_code=502, detail="Supabase did not return the inserted record.")
    return result


async def update(
    table: str,
    filters: dict[str, str],
    payload: dict[str, Any],
    access_token: str,
) -> list[dict[str, Any]]:
    result = await request_json(
        "PATCH",
        f"/rest/v1/{table}",
        access_token,
        params=filters,
        payload=payload,
        prefer="return=representation",
    )
    if not isinstance(result, list):
        raise HTTPException(status_code=502, detail="Supabase did not return the updated record.")
    return result


async def delete(table: str, filters: dict[str, str], access_token: str) -> list[dict[str, Any]]:
    result = await request_json(
        "DELETE",
        f"/rest/v1/{table}",
        access_token,
        params=filters,
        prefer="return=representation",
    )
    if result is None:
        return []
    if not isinstance(result, list):
        raise HTTPException(status_code=502, detail="Supabase returned an invalid delete response.")
    return result


async def rpc(function: str, payload: dict[str, Any], access_token: str) -> Any:
    return await request_json(
        "POST",
        f"/rest/v1/rpc/{function}",
        access_token,
        payload=payload,
    )


async def consume_public_research_quota(subject_hash: str, reserved_cost_usd: float, daily_budget_usd: float) -> bool:
    """Call the narrowly scoped, database-enforced anonymous research quota RPC."""
    result = await request_json(
        "POST",
        "/rest/v1/rpc/consume_public_research_quota",
        None,
        payload={
            "p_subject_hash": subject_hash,
            "p_reserved_cost_usd": reserved_cost_usd,
            "p_daily_budget_usd": daily_budget_usd,
        },
    )
    if not isinstance(result, bool):
        raise HTTPException(status_code=502, detail="Supabase returned an invalid public research quota response.")
    return result


async def upload_object(path: str, content: bytes, content_type: str, access_token: str) -> None:
    encoded_path = quote(path, safe="/")
    await request_bytes(
        "POST",
        f"/storage/v1/object/{config.SUPABASE_BUCKET}/{encoded_path}",
        access_token,
        content=content,
        content_type=content_type,
    )


async def download_object(path: str, access_token: str) -> bytes:
    encoded_path = quote(path, safe="/")
    return await request_bytes(
        "GET",
        f"/storage/v1/object/{config.SUPABASE_BUCKET}/{encoded_path}",
        access_token,
    )


async def remove_objects(paths: list[str], access_token: str) -> None:
    if not paths:
        return
    await request_bytes(
        "DELETE",
        f"/storage/v1/object/{config.SUPABASE_BUCKET}",
        access_token,
        payload={"prefixes": paths},
    )
