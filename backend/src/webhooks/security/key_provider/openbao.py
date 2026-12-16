"""The V1.1 key provider: OpenBao's Transit engine (FR-SEC-06, ADR-0004).

The master key never leaves OpenBao: `wrap` sends a data key to `transit/encrypt/<key>` and
stores the returned `vault:v1:...` ciphertext; `unwrap` sends it to `transit/decrypt/<key>`.
Network errors, timeouts and 5xx answers raise KeyProviderUnavailableError, so the worker
defers the job without using up an attempt (T4). The token is read from a file and never
logged.
"""

import base64

import httpx

from webhooks.core.errors import KeyProviderUnavailableError


class OpenBaoKeyProvider:
    def __init__(
        self, url: str, token: str, key_name: str, client: httpx.AsyncClient | None = None
    ) -> None:
        self._url = url.rstrip("/")
        self._key = key_name
        self._headers = {"X-Vault-Token": token}
        self._client = client or httpx.AsyncClient(timeout=3.0)
        self.key_id = f"openbao:{key_name}"

    async def _call(self, operation: str, payload: dict[str, str]) -> dict[str, str]:
        try:
            response = await self._client.post(
                f"{self._url}/v1/transit/{operation}/{self._key}",
                json=payload,
                headers=self._headers,
            )
        except httpx.HTTPError as exc:
            raise KeyProviderUnavailableError("OpenBao is unreachable.") from exc
        if response.status_code >= 500:
            raise KeyProviderUnavailableError("OpenBao is unavailable.")
        if response.status_code != 200:  # 4xx: a configuration problem, not an outage
            raise ValueError(f"OpenBao refused the {operation} ({response.status_code}).")
        data: dict[str, str] = response.json()["data"]
        return data

    async def wrap(self, data_key: bytes) -> bytes:
        data = await self._call("encrypt", {"plaintext": base64.b64encode(data_key).decode()})
        return data["ciphertext"].encode()

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes:
        if key_id != self.key_id:
            raise ValueError(f"Data key was wrapped by {key_id}, which is not loaded.")
        data = await self._call("decrypt", {"ciphertext": wrapped.decode()})
        return base64.b64decode(data["plaintext"])
