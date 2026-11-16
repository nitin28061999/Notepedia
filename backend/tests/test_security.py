
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.security import get_current_user


@pytest.mark.asyncio
async def test_missing_credentials_returns_401():
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=None)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_invalid_token_returns_401(monkeypatch):
    async def mock_get(self, url, headers):
        request = httpx.Request("GET", url)
        return httpx.Response(401, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="invalid-test-token",
    )

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=credentials)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_valid_token_returns_user(monkeypatch):
    user_id = uuid4()

    async def mock_get(self, url, headers):
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            json={
                "id": str(user_id),
                "email": "test@example.com",
                "user_metadata": {"name": "Test User"},
            },
            request=request,
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="mock-valid-token",
    )

    result = await get_current_user(credentials=credentials)

    assert result["id"] == user_id
    assert result["email"] == "test@example.com"
    assert result["user_metadata"]["name"] == "Test User"
