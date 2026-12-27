from base64 import b64encode

from geojson import Feature as GeoJsonFeature
from shapely.geometry import shape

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
    spatial=(),
    where=None,
    precision=None,
    binary="bytes",
    selected=None,
    predicate="intersects",
    as_shapely=False,
):
    raw = feature.Geometry()
    geometry = from_geometry(raw, header.geometry_type) if raw else None
    geom = None
    if spatial or as_shapely:
        if geometry is not None:
            geom = shape(geometry)
        if spatial:
            if geom is None:
                return SKIP
            target = geom.envelope if predicate == "bbox" else geom
            if not any(f.prep_bbox.intersects(target) for f in spatial):
                return SKIP
        if as_shapely and where is None:
            return geom
    props = parse_properties(
        feature, header.columns, selected if where is None else None
    )
    if where is not None:
        if not where(props):
            return SKIP
        if selected is not None:
            props = {k: v for k, v in props.items() if k in selected}
    if as_shapely:
        return geom
    if binary == "base64":
        props = {
            k: b64encode(v).decode("ascii") if isinstance(v, bytes) else v
            for k, v in props.items()
        }
    if precision is not None and geometry is not None:
        _round_geometry(geometry, precision)
    return GeoJsonFeature(geometry=geometry, properties=props)


def _round_geometry(geometry, precision):
    if geometry.type == "GeometryCollection":
        for part in geometry.geometries:
            _round_geometry(part, precision)
    else:
        geometry["coordinates"] = geometry.clean_coordinates(
            geometry.coordinates, precision
        )
