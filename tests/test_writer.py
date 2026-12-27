from io import BytesIO
import pytest
import flatgeobuf as fgb


@pytest.mark.parametrize("size", [0, 2, 16, 256])
def test_roundtrip(tmp_path, size):
    path = tmp_path / "countries.fgb"
    original = fgb.load("tests/data/countries.fgb")
    fgb.dump(original, path, index_node_size=size, name="world", epsg=4326)
    assert fgb.load(path) == original
    header = fgb.inspect(path)
    assert header.name == "world" and header.crs.code == 4326
    assert header.index_node_size == size
    bbox = (-26.5699, 63.1191, -12.1087, 67.0137)
    assert [f.properties["id"] for f in fgb.Reader(path, bbox=bbox)] == ["ISL"]


def test_properties_and_z():
    props = {
        "bool": True,
        "int": 2**45,
        "float": 1.25,
        "string": "東京",
        "json": [1],
        "bytes": b"abc",
    }
    geometry = {"type": "Point", "coordinates": [1.123456789, 2, 3]}
    data = fgb.dumps([dict(properties=props, geometry=geometry)], index_node_size=2)
    result = fgb.load(BytesIO(data), bbox=(1, 1, 2, 3)).features[0]
    assert result.geometry == geometry
    assert result.properties == props


def test_empty_and_null():
    assert not fgb.load(BytesIO(fgb.dumps([]))).features
    assert (
        fgb.load(BytesIO(fgb.dumps([{"geometry": None}]))).features[0].geometry is None
    )
    with pytest.raises(ValueError, match="null"):
        fgb.dumps([{"geometry": None}], index_node_size=2)
