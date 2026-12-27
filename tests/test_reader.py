from unittest import IsolatedAsyncioTestCase, TestCase

# The reference file stores coordinates rounded to six decimals.

import geojson
import pytest

from flatgeobuf.geojson.reader import (
    HTTPReader,
    Reader,
    load,
    load_http,
    load_http_async,
)


@pytest.mark.usefixtures("countries_url")
class TestAsyncReader(IsolatedAsyncioTestCase):
    def setUp(self):
        with open("tests/data/countries.geojson") as f:
            self.COUNTRIES_GEOJSON = geojson.load(f)

    async def test_load_http_async(self):
        result = await load_http_async(self.url)
        self.assertDictEqual(
            geojson.loads(geojson.dumps(result)), self.COUNTRIES_GEOJSON
        )

    async def test_load_http_async_bbox(self):
        bbox = (-26.5699, 63.1191, -12.1087, 67.0137)
        result = await load_http_async(self.url, bbox=bbox)
        ids = [feat.properties["id"] for feat in result.features]
        self.assertListEqual(ids, ["ISL"])

    async def test_http_reader_async(self):
        reader = HTTPReader(self.url)
        features = []
        async for feature in reader:
            features.append(feature)
        self.assertListEqual(
            geojson.loads(geojson.dumps(features)), self.COUNTRIES_GEOJSON.features
        )

        bbox = (-26.5699, 63.1191, -12.1087, 67.0137)
        reader = HTTPReader(self.url, bbox=bbox)
        features = []
        async for feature in reader:
            features.append(feature)
        ids = [feat.properties["id"] for feat in features]
        self.assertListEqual(ids, ["ISL"])


class TestReader(TestCase):
    def setUp(self):
        with open("tests/data/countries.geojson") as f:
            self.COUNTRIES_GEOJSON = geojson.load(f)

    def test_load(self):
        with open("tests/data/countries.fgb", "rb") as f:
            result = load(f)

        self.assertDictEqual(
            geojson.loads(geojson.dumps(result)), self.COUNTRIES_GEOJSON
        )

    def test_load_bbox(self):
        bbox = (-26.5699, 63.1191, -12.1087, 67.0137)

        with open("tests/data/countries.fgb", "rb") as f:
            result = load(f, bbox=bbox)

        ids = [feat.properties["id"] for feat in result.features]
        self.assertListEqual(ids, ["ISL"])

    @pytest.mark.usefixtures("countries_url")
    def test_load_http(self):
        result = load_http(self.url)

        self.assertDictEqual(
            geojson.loads(geojson.dumps(result)), self.COUNTRIES_GEOJSON
        )

    @pytest.mark.usefixtures("countries_url")
    def test_load_http_bbox(self):
        bbox = (-26.5699, 63.1191, -12.1087, 67.0137)

        result = load_http(self.url, bbox=bbox)

        ids = [feat.properties["id"] for feat in result.features]
        self.assertListEqual(ids, ["ISL"])

    def test_reader(self):
        features = []

        with open("tests/data/countries.fgb", "rb") as f:
            reader = Reader(f)

            for feature in reader:
                features.append(feature)

        self.assertListEqual(
            geojson.loads(geojson.dumps(features)), self.COUNTRIES_GEOJSON.features
        )

        features = []
        bbox = (-26.5699, 63.1191, -12.1087, 67.0137)

        with open("tests/data/countries.fgb", "rb") as f:
            reader = Reader(f, bbox=bbox)

            for feature in reader:
                features.append(feature)

        ids = [feat.properties["id"] for feat in features]
        self.assertListEqual(ids, ["ISL"])

    @pytest.mark.usefixtures("countries_url")
    def test_http_reader(self):
        features = []

        reader = HTTPReader(self.url)

        for feature in reader:
            features.append(feature)

        self.assertListEqual(
            geojson.loads(geojson.dumps(features)), self.COUNTRIES_GEOJSON.features
        )

        features = []
        bbox = (-26.5699, 63.1191, -12.1087, 67.0137)

        reader = HTTPReader(self.url, bbox=bbox)

        for feature in reader:
            features.append(feature)

        ids = [feat.properties["id"] for feat in features]
        self.assertListEqual(ids, ["ISL"])


def test_header():
    headers = []
    with open("tests/data/countries.fgb", "rb") as f:
        assert (
            list(Reader(f, bbox=(300, 300, 301, 301), header_meta_fn=headers.append))
            == []
        )
    (header,) = headers
    assert header.features_count == 179
    assert len(header.envelope) == 4
    assert header.columns[0].name == "id"
