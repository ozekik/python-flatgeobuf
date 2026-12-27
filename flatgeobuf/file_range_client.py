from __future__ import annotations

from io import BufferedIOBase

from flatgeobuf.range_buffer import RangeBuffer


class BufferedFileRangeClient(RangeBuffer):
    def __init__(self, source: BufferedIOBase | FileRangeClient):
        if isinstance(source, FileRangeClient):
            self.file_client = source
        elif hasattr(source, "read") and hasattr(source, "seek"):
            self.file_client = FileRangeClient(source)
        else:
            raise ValueError("Expected a seekable binary file")
        super().__init__(self.file_client)


class FileRangeClient:
    def __init__(self, file: BufferedIOBase):
        self.file = file
        self.requests_ever_made = 0
        self.bytes_ever_requested = 0

    def get_range(self, begin: int, length: int, purpose: str) -> bytes:
        self.requests_ever_made += 1
        self.bytes_ever_requested += length

        if begin > 2**63 - 1:
            raise ValueError("Invalid file offset")
        self.file.seek(begin)
        return self.file.read(length)
