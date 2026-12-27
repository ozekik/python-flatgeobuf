from __future__ import annotations

import asyncio
import re
import sys
import urllib.request
from dataclasses import dataclass, field
from logging import getLogger
from tempfile import SpooledTemporaryFile
from urllib.error import HTTPError, URLError

from flatgeobuf.errors import RangeRequestError

logger = getLogger(__name__)


class BufferedHttpRangeClient:
    def __init__(self, source: str | HttpRangeClient):
        self.bytes_ever_used = 0
        self.bytes_ever_fetched = 0
        self.buffer = bytearray()
        self.head = 0

        if isinstance(source, str):
            self.http_client = HttpRangeClient(source)
        elif isinstance(source, HttpRangeClient):
            self.http_client = source
        else:
            raise RangeRequestError("Unknown source")

    async def get_range_async(
        self, start: int, length: int, min_req_length: int, purpose: str
    ) -> bytes:
        self.bytes_ever_used += length

        start_i = start - self.head
        end_i = start_i + length
        if start_i >= 0 and end_i <= len(self.buffer):
            return self.buffer[start_i:end_i]

        length_to_fetch = max(length, min_req_length)

        self.bytes_ever_fetched += length_to_fetch
        self.buffer = await self.http_client.get_range_async(
            start, length_to_fetch, purpose
        )
        self.head = start

        return self.buffer[:length]

    def get_range(
        self, start: int, length: int, min_req_length: int, purpose: str
    ) -> bytes:
        self.bytes_ever_used += length

        start_i = start - self.head
        end_i = start_i + length
        if start_i >= 0 and end_i <= len(self.buffer):
            return self.buffer[start_i:end_i]

        length_to_fetch = max(length, min_req_length)

        self.bytes_ever_fetched += length_to_fetch
        self.buffer = self.http_client.get_range(start, length_to_fetch, purpose)
        self.head = start

        return self.buffer[:length]

    def log_usage(self, purpose: str) -> None:
        category = purpose.split(" ")[0]
        used = self.bytes_ever_used
        requested = self.bytes_ever_fetched
        efficiency = f"{(100.0 * used / requested if requested else 0):.2f}"

        logger.info(
            f"{category} bytes used/requested: {used} / {requested} = {efficiency}%"
        )


@dataclass(frozen=True)
class HTTPOptions:
    timeout: float | None = None
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    retries: int = 0
    max_download_bytes: int | None = None

    def __post_init__(self):
        if self.retries < 0 or (
            self.max_download_bytes is not None and self.max_download_bytes < 0
        ):
            raise RangeRequestError("Negative HTTP limit")


class HttpRangeClient:
    def __init__(self, url: str, options: HTTPOptions | None = None):
        self.options = options or HTTPOptions()
        self.url = url
        self.requests_ever_made = 0
        self.bytes_ever_requested = 0

        self._full = None
        self.bytes_received = 0
        self.etag = None

    def close(self):
        if self._full is not None:
            self._full.close()
            self._full = None

    async def get_range_async(self, begin: int, length: int, purpose: str) -> bytes:
        # Pyodide's patched urllib runs on the browser thread.
        if sys.platform == "emscripten":
            return self.get_range(begin, length, purpose)
        return await asyncio.to_thread(self.get_range, begin, length, purpose)

    def get_range(self, begin: int, length: int, purpose: str) -> bytes:
        if self._full is not None:
            self._full.seek(begin)
            return self._full.read(length)
        for attempt in range(self.options.retries + 1):
            try:
                return self._request(begin, length)
            except HTTPError as exc:
                if attempt == self.options.retries or exc.code not in (
                    408,
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise
                exc.close()
            except (URLError, TimeoutError, ConnectionError):
                if attempt == self.options.retries:
                    raise

    def _request(self, begin, length):
        self.requests_ever_made += 1
        self.bytes_ever_requested += length
        end = begin + length - 1
        req = urllib.request.Request(
            self.url, headers={"Range": f"bytes={begin}-{end}"}
        )
        for name, value in self.options.headers.items():
            if name.lower() != "range":
                req.add_unredirected_header(name, value)
        if self.etag:
            req.add_header("If-Match", self.etag)
        try:
            kwargs = (
                {}
                if self.options.timeout is None
                else {"timeout": self.options.timeout}
            )
            response = urllib.request.urlopen(req, **kwargs)
        except HTTPError as exc:
            # A scan with no declared feature count probes exactly at EOF.
            if (
                exc.code == 416
                and exc.headers.get("Content-Range") == f"bytes */{begin}"
            ):
                exc.close()
                return b""
            raise
        with response:
            etag = response.headers.get("ETag")
            if self.etag and etag and self.etag != etag:
                raise RangeRequestError("HTTP resource changed during read")
            if etag and not etag.startswith("W/"):
                self.etag = etag
            if response.status == 200:
                limit = self.options.max_download_bytes
                expected = response.headers.get("Content-Length")
                cache = SpooledTemporaryFile(max_size=4 * 1024 * 1024)
                try:
                    if limit is not None and expected and int(expected) > limit:
                        raise RangeRequestError("Full download exceeds limit")
                    while chunk := response.read(65536):
                        self.bytes_received += len(chunk)
                        if limit is not None and cache.tell() + len(chunk) > limit:
                            raise RangeRequestError("Full download exceeds limit")
                        cache.write(chunk)
                    if expected and cache.tell() != int(expected):
                        raise RangeRequestError("Incomplete HTTP download")
                    cache.seek(begin)
                    data = cache.read(length)
                except BaseException:
                    cache.close()
                    raise
                self._full = cache
                return data
            match = re.fullmatch(
                r"bytes (\d+)-(\d+)/(?:\d+|\*)",
                response.headers.get("Content-Range", ""),
                re.I,
            )
            if response.status != 206 or not match:
                raise RangeRequestError("Expected HTTP partial content")
            first, last = map(int, match.groups())
            if first != begin or not first <= last <= end:
                raise RangeRequestError("Unexpected HTTP range")
            data = response.read(last - first + 2)
            self.bytes_received += len(data)
            if len(data) != last - first + 1:
                raise RangeRequestError("Incomplete HTTP range")
            return data
