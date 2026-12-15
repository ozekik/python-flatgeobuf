from io import BufferedIOBase
from typing import Self

from flatgeobuf.file_range_client import BufferedFileRangeClient
from flatgeobuf.http_reader import RangeReader


class FileReader(RangeReader):
    @classmethod
    def load(cls, file: BufferedIOBase) -> Self:
        return cls._open(BufferedFileRangeClient(file))

    def build_feature_client(self) -> BufferedFileRangeClient:
        return BufferedFileRangeClient(self.header_client.file_client)
