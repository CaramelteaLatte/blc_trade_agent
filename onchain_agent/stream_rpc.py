"""Connection pooling for large read-only collections; reuse RpcClient safeguards."""

import io
import logging
import threading
import time
from urllib.error import HTTPError, URLError

from .rpc import RpcClient


class PersistentRpcClient(RpcClient):
    def __init__(self, settings):
        super().__init__(settings)
        import httpx
        # HTTPX info logs otherwise include the credential-bearing RPC URL.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        self.client = httpx.Client(follow_redirects=False, trust_env=True,
                                   limits=httpx.Limits(max_connections=settings.workers,
                                                      max_keepalive_connections=settings.workers, keepalive_expiry=60))
        self._pace_lock = threading.Lock()
        self._next_request = 0.0
        self.rate_limit_responses = 0

    def pace(self):
        while True:
            with self._pace_lock:
                delay = self._next_request - time.monotonic()
                if delay <= 0:
                    self._next_request = time.monotonic() + 0.5
                    return
            time.sleep(min(delay, self.remaining()))

    def request_body(self, request, timeout):
        import httpx
        self.pace()
        try:
            with self.client.stream("POST", self.settings.url, content=request.data,
                                    headers={"Content-Type": "application/json"}, timeout=timeout) as response:
                raw = bytearray()
                limit = 8 * 1024 * 1024 + 1
                for chunk in response.iter_bytes(chunk_size=65536):
                    self.remaining()
                    raw.extend(chunk[:limit - len(raw)])
                    if len(raw) >= limit:
                        break
                if response.status_code >= 300:
                    if response.status_code == 429:
                        with self._pace_lock:
                            self.rate_limit_responses += 1
                            self._next_request = max(self._next_request, time.monotonic() + 5)
                    raise HTTPError("RPC endpoint", response.status_code, "RPC HTTP error", {}, io.BytesIO(raw))
                return bytes(raw)
        except httpx.HTTPError:
            raise URLError("RPC connection/timeout error") from None

    def close(self):
        self.client.close()
