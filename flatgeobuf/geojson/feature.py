from geojson import Feature as GeoJsonFeature
from shapely.geometry import shape

from flatgeobuf.bbox_filter import BBoxFilter
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.generic.feature import parse_properties
from flatgeobuf.geojson.geometry import from_geometry
from flatgeobuf.header_meta import HeaderMeta

IGeoJsonFeature = GeoJsonFeature
SKIP = object()


def from_feature(
    feature: Feature,
    header: HeaderMeta,
    *,
    spatial: BBoxFilter | None = None,
    selected=None,
    predicate="intersects",
    as_shapely=False,
):
    raw = feature.Geometry()
    geometry = from_geometry(raw, header.geometry_type) if raw else None
    if geometry is not None and (spatial or as_shapely):
        geom = shape(geometry)
        if spatial and not spatial.prep_bbox.intersects(
            geom.envelope if predicate == "bbox" else geom
        ):
            return SKIP
        if as_shapely:
            return geom
    elif spatial:
        return SKIP
    elif as_shapely:
        return None

    return GeoJsonFeature(
        geometry=geometry,
        properties=parse_properties(feature, header.columns, selected),
    )
