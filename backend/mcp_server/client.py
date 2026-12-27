"""The few SpecSage API calls that the tools need."""

from typing import Any

import httpx

# Longer than an answer may take, including the API's own retries.
_TIMEOUT_SECONDS = 150


class SpecSageError(Exception):
    """A failed call, with a message that is safe and useful to show to the assistant."""


class SpecSage:
    def __init__(
        self, url: str, api_key: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        if not url.startswith(("http://", "https://")):
            raise ValueError("SPECSAGE_URL must start with http:// or https://.")
        if not api_key.isascii() or any(c.isspace() for c in api_key):
            raise ValueError("SPECSAGE_API_KEY is not a valid API key.")
        self._url = f"{url.rstrip('/')}/api/v1"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._transport = transport

    async def search(self, query: str, limit: int) -> dict[str, Any]:
        return await self._call("POST", "/search", json={"query": query, "limit": limit})

    async def ask(self, question: str) -> dict[str, Any]:
        return await self._call("POST", "/ask", json={"question": question})

    async def list_documents(self, limit: int, offset: int) -> dict[str, Any]:
        return await self._call("GET", "/documents", params={"limit": limit, "offset": offset})

    async def _call(self, method: str, path: str, **options: Any) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                headers=self._headers, timeout=_TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                response = await client.request(method, self._url + path, **options)
        except httpx.TimeoutException:
            raise SpecSageError("SpecSage took too long to respond. Please try again.") from None
        except httpx.HTTPError:
            raise SpecSageError(
                "SpecSage could not be reached. Check SPECSAGE_URL and that it is running."
            ) from None
        try:
            body = response.json()
            if response.is_success:
                return dict(body)
            message = str(body["error"]["message"])
        except (ValueError, KeyError, TypeError):
            raise SpecSageError(
                f"SPECSAGE_URL did not answer like SpecSage (status {response.status_code})."
            ) from None
        if retry_after := response.headers.get("retry-after"):
            message += f" Try again in {retry_after} seconds."
        raise SpecSageError(message)
