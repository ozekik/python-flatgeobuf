from pathlib import Path

import pytest
from shapely import wkb

from flatgeobuf import Reader, dump

path = Path("tests/data/countries.fgb")


def test_batches():
    pytest.importorskip("pyarrow")
    batches = list(Reader(path, columns=["id"], limit=5).iter_batches(2))
    assert [b.num_rows for b in batches] == [2, 2, 1]
    assert batches[0].schema.names == ["id", "geometry"]
    assert wkb.loads(batches[0]["geometry"][0].as_py()).equals(
        next(Reader(path).geometries())
    )


def test_geopandas(tmp_path):
    pytest.importorskip("geopandas")
    out = tmp_path / "points.fgb"
    dump(Reader(path, limit=3), out, epsg=4326)
    frame = Reader(out, columns=["id"]).to_geopandas()
    assert len(frame) == 3 and frame.crs.to_epsg() == 4326
    assert list(frame.columns) == ["id", "geometry"]


@pytest.mark.parametrize(
    "value, dtype",
    [(-(2**53 + 1), "Int64"), (2**63 + 1, "UInt64"), (2**64 - 1, "UInt64")],
)
def test_geopandas_nullable_integers(tmp_path, value, dtype):
    pytest.importorskip("geopandas")
    out = tmp_path / "ids.fgb"
    dump([{"properties": {"id": v}} for v in (None, value, 0)], out)
    ids = Reader(out).to_geopandas()["id"]
    assert str(ids.dtype) == dtype
    assert ids.isna().tolist() == [True, False, False]
    assert int(ids[1]) == value
    assert ids[2] == 0


def test_fsspec():
    fsspec = pytest.importorskip("fsspec")
    with fsspec.open("memory://test.fgb", "wb") as out:
        out.write(path.read_bytes())
    with fsspec.open("memory://test.fgb", "rb") as stream:
        assert len(list(Reader(stream))) == 179
