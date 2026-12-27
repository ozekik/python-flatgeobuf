"""Run with python -m benchmarks.read [path] from the project root."""

import sys
import tracemalloc
from io import BufferedReader, FileIO
from time import perf_counter

from flatgeobuf import Reader


class Meter(BufferedReader):
    calls = 0
    fetched = 0

    def read(self, size=-1):
        data = super().read(size)
        self.calls += 1
        self.fetched += len(data)
        return data


def measure(path, **query):
    with Meter(FileIO(path, "rb")) as file:
        tracemalloc.start()
        start = perf_counter()
        count = sum(1 for _ in Reader(file, **query))
        elapsed = perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(
            f"{query} {count} features, {file.calls} reads, {file.fetched} bytes, {peak} peak Python bytes, {elapsed:.4f} s"
        )


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "tests/data/countries.fgb"
    measure(path, limit=1)
    measure(path)
    measure(path, bbox=(-26.5699, 63.1191, -12.1087, 67.0137))
