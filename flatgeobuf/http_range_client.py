from __future__ import annotations

import asyncio
import re
import sys
import urllib.request
from urllib.error import HTTPError
from logging import getLogger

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
            raise ValueError("Unknown source")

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
        efficiency = f"{(100.0 * used / requested):.2f}"

        logger.info(
            f"{category} bytes used/requested: {used} / {requested} = {efficiency}%"
        )


class HttpRangeClient:
    def __init__(self, url: str):
        self.url = url
        self.requests_ever_made = 0
        self.bytes_ever_requested = 0

        self._full: bytes | None = None

    async def get_range_async(self, begin: int, length: int, purpose: str) -> bytes:
        # Pyodide's patched urllib runs on the browser thread.
        if sys.platform == "emscripten":
            return self.get_range(begin, length, purpose)
        return await asyncio.to_thread(self.get_range, begin, length, purpose)

    def get_range(self, begin: int, length: int, purpose: str) -> bytes:
        if self._full is not None:
            return self._full[begin : begin + length]
        self.requests_ever_made += 1
        self.bytes_ever_requested += length
        end = begin + length - 1
        req = urllib.request.Request(
            self.url, headers={"Range": f"bytes={begin}-{end}"}
        )
        try:
            response = urllib.request.urlopen(req)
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
            if response.status == 200:
                self._full = response.read()
                return self._full[begin : begin + length]
            match = re.fullmatch(
                r"bytes (\d+)-(\d+)/(?:\d+|\*)",
                response.headers.get("Content-Range", ""),
                re.I,
            )
            if response.status != 206 or not match:
                raise ValueError("Expected HTTP partial content")
            first, last = map(int, match.groups())
            if first != begin or not first <= last <= end:
                raise ValueError("Unexpected HTTP range")
            data = response.read()
            if len(data) != last - first + 1:
                raise ValueError("Incomplete HTTP range")
            return data
