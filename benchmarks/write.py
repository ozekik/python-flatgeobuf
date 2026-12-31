"""Run with python -m benchmarks.write [count] from the project root."""

import sys
import tracemalloc
from tempfile import TemporaryFile
from time import perf_counter

from flatgeobuf import dump


def measure(count, schema=None):
    rows = ({"properties": {"id": i, "text": "a" * 128}} for i in range(count))
    with TemporaryFile() as output:
        tracemalloc.start()
        start = perf_counter()
        dump(rows, output, schema=schema)
        elapsed = perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(
            f"{count} rows, {schema=}, {output.tell()} output bytes, "
            f"{peak} peak Python bytes, {elapsed:.4f} s"
        )


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
    measure(count)
    measure(count, {"id": "Long", "text": "String"})
