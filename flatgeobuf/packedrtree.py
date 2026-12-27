from __future__ import annotations

from collections import deque
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from logging import getLogger
from struct import Struct
from typing import (
    Annotated,
)

from .config import Config
from .errors import InvalidIndexError

logger = getLogger(__name__)

_NODE = Struct("<4dQ")
_OFFSET = Struct("<Q")
NODE_ITEM_BYTE_LEN = _NODE.size

DEFAULT_NODE_SIZE = 16

Rect = tuple[float, float, float, float] | Annotated[list[float], 4]
SearchResult = tuple[int, int, int | None]


def calc_tree_size(num_items: int, node_size: int) -> int:
    if not num_items or not node_size:
        return 0
    return generate_level_bounds(num_items, node_size)[0][1] * NODE_ITEM_BYTE_LEN


def generate_level_bounds(num_items: int, node_size: int) -> list[tuple[int, int]]:
    if node_size < 2:
        raise InvalidIndexError("Node size must be at least 2")
    if num_items == 0:
        raise InvalidIndexError("Number of items must be greater than 0")

    n = num_items
    num_nodes = n
    level_num_nodes = [n]
    while n > 1 or len(level_num_nodes) == 1:
        n = (n + node_size - 1) // node_size
        num_nodes += n
        level_num_nodes.append(n)

    level_offsets = []
    n = num_nodes
    for size in level_num_nodes:
        level_offsets.append(n - size)
        n -= size

    level_bounds = []
    for i in range(len(level_num_nodes)):
        level_bounds.append((level_offsets[i], level_offsets[i] + level_num_nodes[i]))
    return level_bounds


class NodeRange:
    def __init__(self, nodes: tuple[int, int], level: int):
        self._level = level
        self.nodes = nodes

    def level(self) -> int:
        return self._level

    def start_node_idx(self) -> int:
        return self.nodes[0]

    def end_node_idx(self) -> int:
        return self.nodes[1]

    def extend_end_node_idx(self, new_idx: int):
        assert new_idx > self.nodes[1]
        self.nodes = (self.nodes[0], new_idx)

    def __str__(self) -> str:
        return (
            f"[NodeRange level: {self._level}, nodes: {self.nodes[0]}-{self.nodes[1]}]"
        )


class PackedRTree:
    def __init__(
        self, num_items: int, node_size: int, rect: Rect, config: Config | None = None
    ):
        self.config = config or Config.global_instance
        self.num_items = num_items
        self.node_size = node_size
        self.rect = rect

        self.min_x, self.min_y, self.max_x, self.max_y = rect
        self.level_bounds = generate_level_bounds(num_items, node_size)
        self.first_leaf_node_idx = self.level_bounds[0][0]
        self.root_node_range = NodeRange((0, 0), len(self.level_bounds) - 1)

        self.queue = deque([self.root_node_range])

    def _prefetch(self):
        self.node_range = self.queue.popleft()

        logger.debug(f"popped node: {self.node_range}, queue_length: {len(self.queue)}")

        self.node_range_start_idx = self.node_range.start_node_idx()
        self.is_leaf_node = self.node_range_start_idx >= self.first_leaf_node_idx

        # find the end index of the node
        _node_range_end_idx = self.node_range.end_node_idx()
        level_bound = self.level_bounds[self.node_range.level()][1]
        node_idx = min(_node_range_end_idx + self.node_size, level_bound)
        self.search_end = node_idx
        if self.is_leaf_node and node_idx < level_bound:
            # We can infer the length of *this* feature by getting the start of the *next*
            # feature, so we get an extra node.
            # This approach doesn't work for the final node in the index,
            # but in that case we know that the feature runs to the end of the FGB file and
            # could make an open ended range request to get "the rest of the data".
            self.node_range_end_idx = node_idx + 1
        else:
            self.node_range_end_idx = node_idx

        self.num_nodes_in_range = self.node_range_end_idx - self.node_range_start_idx

    def iterate(self, node_idx: int) -> SearchResult | None:
        node_idx_in_data_view = node_idx - self.node_range_start_idx
        data_view_byte_start = node_idx_in_data_view * NODE_ITEM_BYTE_LEN

        xmin, ymin, xmax, ymax, offset = _NODE.unpack_from(
            self.data_view, data_view_byte_start
        )
        if (
            self.max_x < xmin
            or self.max_y < ymin
            or self.min_x > xmax
            or self.min_y > ymax
        ):
            return None

        if self.is_leaf_node:
            feature_byte_offset = offset
            feature_length = None
            if node_idx + 1 < self.level_bounds[0][1]:
                next_pos = (node_idx_in_data_view + 1) * NODE_ITEM_BYTE_LEN
                next_offset = _OFFSET.unpack_from(self.data_view, next_pos + 32)[0]
                feature_length = next_offset - feature_byte_offset
                if feature_length <= 0:
                    raise InvalidIndexError("Non-increasing feature offsets")
            if node_idx == self.first_leaf_node_idx and offset != 0:
                raise InvalidIndexError("Invalid first feature offset")
            feature_idx = node_idx - self.first_leaf_node_idx
            return (feature_byte_offset, feature_idx, feature_length)

        level = self.node_range.level()
        child_start = self.level_bounds[level - 1][0]
        if (
            offset
            != child_start + (node_idx - self.level_bounds[level][0]) * self.node_size
        ):
            raise InvalidIndexError("Invalid child offset")
        first_child_node_idx = offset

        extra_request_threshold_nodes = (
            self.config.extra_request_threshold() // NODE_ITEM_BYTE_LEN
        )

        nearest_node_range = self.queue[-1] if self.queue else None
        if (
            nearest_node_range
            and nearest_node_range.level() == self.node_range.level() - 1
            and first_child_node_idx
            - nearest_node_range.start_node_idx()
            + self.node_size
            <= self.config.max_batch_bytes // NODE_ITEM_BYTE_LEN
            and first_child_node_idx
            < nearest_node_range.end_node_idx() + extra_request_threshold_nodes
        ):
            nearest_node_range.extend_end_node_idx(first_child_node_idx)
            return

        new_node_range = NodeRange(
            (first_child_node_idx, first_child_node_idx),
            self.node_range.level() - 1,
        )

        if nearest_node_range and nearest_node_range.level() == new_node_range.level():
            logger.info(
                f"Same level, but too far away. Pushing new request for node_idx: {first_child_node_idx} rather than merging with distant {nearest_node_range}"
            )
        else:
            logger.info(
                f"Pushing new level for {new_node_range} onto queue with nearest_node_range: {nearest_node_range} since there's not already a range for this level."
            )

        self.queue.append(new_node_range)

    async def stream_search_async(
        self, read_node: Callable[[int, int], Awaitable[bytes]]
    ) -> AsyncGenerator[SearchResult, None]:
        while self.queue:
            self._prefetch()

            buffer = await read_node(
                self.node_range_start_idx * NODE_ITEM_BYTE_LEN,
                self.num_nodes_in_range * NODE_ITEM_BYTE_LEN,
            )

            self.data_view = memoryview(buffer)

            for node_idx in range(self.node_range_start_idx, self.search_end):
                iteration = self.iterate(node_idx)
                if iteration:
                    yield iteration

    def stream_search(
        self, read_node: Callable[[int, int], bytes]
    ) -> Generator[SearchResult, None, None]:
        while self.queue:
            self._prefetch()

            buffer = read_node(
                self.node_range_start_idx * NODE_ITEM_BYTE_LEN,
                self.num_nodes_in_range * NODE_ITEM_BYTE_LEN,
            )

            self.data_view = memoryview(buffer)

            for node_idx in range(self.node_range_start_idx, self.search_end):
                iteration = self.iterate(node_idx)
                if iteration:
                    yield iteration
