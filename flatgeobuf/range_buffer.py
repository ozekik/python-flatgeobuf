from logging import getLogger

logger = getLogger(__name__)


class RangeBuffer:
    """One read-ahead window shared by the synchronous and asynchronous paths."""

    def __init__(self, client):
        self.client = client
        self.buffer = memoryview(b"")
        self.head = 0
        self.bytes_ever_used = 0
        self.bytes_ever_fetched = 0

    def _lookup(self, start, length):
        self.bytes_ever_used += length
        offset = start - self.head
        if offset >= 0 and offset + length <= len(self.buffer):
            return self.buffer[offset : offset + length]
        return None

    def _store(self, start, length, data):
        self.head = start
        self.buffer = memoryview(data)
        self.bytes_ever_fetched += len(data)
        return self.buffer[:length]

    def get_range(self, start, length, min_req_length, purpose):
        cached = self._lookup(start, length)
        if cached is not None:
            return cached
        data = self.client.get_range(start, max(length, min_req_length), purpose)
        return self._store(start, length, data)

    def log_usage(self, purpose):
        fetched = self.bytes_ever_fetched
        logger.info(
            "%s bytes used/fetched: %d / %d = %.2f%%",
            purpose.split(" ")[0],
            self.bytes_ever_used,
            fetched,
            100 * self.bytes_ever_used / fetched if fetched else 0,
        )
