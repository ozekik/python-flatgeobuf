from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Self

from flatgeobuf.config import Config
from flatgeobuf.constants import MAX_HEADER_BYTES, magicbytes
from flatgeobuf.errors import InvalidFeatureError, InvalidHeaderError, InvalidIndexError
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.header_meta import HeaderMeta, from_byte_buffer
from flatgeobuf.http_range_client import BufferedHttpRangeClient, HttpRangeClient
from flatgeobuf.packedrtree import MultiBounds, PackedRTree, Rect, calc_tree_size


def size_prefix(data: bytes, error=InvalidFeatureError) -> int:
    if len(data) != 4:
        raise error("Incomplete size prefix")
    size = int.from_bytes(data, "little")
    if size < 8:
        raise error("Invalid buffer size")
    return size


def decode_feature(data: bytes, size: int) -> Feature:
    if len(data) != size:
        raise InvalidFeatureError("Incomplete feature")
    if not 4 <= int.from_bytes(data[:4], "little") <= size - 4:
        raise InvalidFeatureError("Invalid feature root offset")
    return Feature.GetRootAsFeature(data)


class AsyncRangeReader:
    def __init__(
        self, header_client, header: HeaderMeta, header_length: int, index_length: int
    ):
        self.config = Config.global_instance
        self.header_client = header_client
        self.header = header
        self.header_length = header_length
        self.index_length = index_length

    @classmethod
    async def _open(cls, client) -> Self:
        prefix = await client.get_range_async(0, 12, 16384, "header")
        # The last byte is a backward-compatible patch level.
        if prefix[:7] != magicbytes[:7]:
            raise InvalidHeaderError("Not a FlatGeobuf file")
        size = size_prefix(prefix[8:], InvalidHeaderError)
        if size > MAX_HEADER_BYTES:
            raise InvalidHeaderError("Invalid header size")
        data = await client.get_range_async(12, size, 0, "header")
        if len(data) != size:
            raise InvalidHeaderError("Incomplete header")
        header = from_byte_buffer(data)
        return cls(
            client,
            header,
            size,
            calc_tree_size(header.features_count, header.index_node_size),
        )

    def length_before_tree(self) -> int:
        return 12 + self.header_length

    def length_before_features(self) -> int:
        return self.length_before_tree() + self.index_length

    def _feature_size(self, prefix):
        size = size_prefix(prefix)
        limit = self.config.max_feature_bytes
        if limit is not None and size > limit:
            raise InvalidFeatureError("Feature exceeds configured limit")
        return size

    async def _scan(self) -> AsyncGenerator[Feature, None]:
        offset = self.length_before_features()
        count = self.header.features_count
        index = 0
        while not count or index < count:
            prefix = await self.header_client.get_range_async(
                offset, 4, 65536, "feature length"
            )
            if not prefix and not count:
                return
            size = self._feature_size(prefix)
            data = await self.header_client.get_range_async(
                offset + 4, size, 0, "feature data"
            )
            yield decode_feature(data, size)
            offset += 4 + size
            index += 1

    async def select_bbox(
        self, rect: Rect | MultiBounds
    ) -> AsyncGenerator[Feature, None]:
        if not self.header.index_node_size:
            # Exact filtering is done after geometry conversion.
            async for feature in self._scan():
                yield feature
            return
        if not self.header.features_count:
            return

        async def read_node(offset: int, size: int) -> bytes:
            data = await self.header_client.get_range_async(
                self.length_before_tree() + offset, size, 0, "index"
            )
            if len(data) != size:
                raise InvalidIndexError("Incomplete index")
            return data

        tree = PackedRTree(
            self.header.features_count, self.header.index_node_size, rect, self.config
        )
        batch = []
        end = 0
        async for offset, _, length in tree.stream_search_async(read_node):
            if batch and (
                offset - end > self.config.extra_request_threshold()
                or len(batch) >= self.config.max_batch_features
                or offset + (length or 4) - batch[0][0] > self.config.max_batch_bytes
            ):
                async for feature in self.read_feature_batch(batch):
                    yield feature
                batch = []
            # The last leaf has no successor to supply the feature length.
            end = offset + (length or 4)
            batch.append((offset, length or 4))
        if batch:
            async for feature in self.read_feature_batch(batch):
                yield feature

    async def read_feature_batch(
        self, batch: list[tuple[int, int]]
    ) -> AsyncGenerator[Feature, None]:
        last, length = batch[-1]
        prefetch = min(last + length - batch[0][0], self.config.max_batch_bytes)
        client = self.build_feature_client()
        for offset, span in batch:
            yield await self.read_feature(client, offset, prefetch, span)
            prefetch = 0

    async def read_feature(
        self,
        feature_client,
        feature_offset: int,
        min_feature_req_length: int,
        span: int = 4,
    ) -> Feature:
        offset = self.length_before_features() + feature_offset
        prefix = await feature_client.get_range_async(
            offset, 4, min_feature_req_length, "feature length"
        )
        size = self._feature_size(prefix)
        if span != 4 and size + 4 != span:
            raise InvalidIndexError("Feature size does not match index")
        data = await feature_client.get_range_async(offset + 4, size, 0, "feature data")
        return decode_feature(data, size)


class AsyncHTTPReader(AsyncRangeReader):
    @classmethod
    async def open(cls, url: str | HttpRangeClient) -> Self:
        return await cls._open(BufferedHttpRangeClient(url))

    def build_feature_client(self) -> BufferedHttpRangeClient:
        return BufferedHttpRangeClient(self.header_client.http_client)


class ForwardClient:
    """Adapt sequential reads to the header and scan range requests."""

    def __init__(self, stream):
        self.stream = stream
        self.position = 0

    async def get_range_async(self, start, length, min_req_length, purpose):
        if start < self.position:
            raise InvalidFeatureError("Cannot seek backwards")
        while self.position < start:
            skipped = await self.stream.read(min(start - self.position, 65536))
            if not skipped:
                raise InvalidIndexError("Incomplete index")
            self.position += len(skipped)
        data = bytearray()
        while len(data) < length:
            chunk = await self.stream.read(min(length - len(data), 65536))
            if not chunk:
                break
            data.extend(chunk)
        self.position += len(data)
        return data
