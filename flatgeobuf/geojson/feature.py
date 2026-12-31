from base64 import b64encode

from geojson import Feature as GeoJsonFeature
from shapely.geometry import shape

from flatgeobuf.errors import InvalidGeometryError, decode_errors
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.generic.feature import parse_properties
from flatgeobuf.geojson.geometry import from_geometry
from flatgeobuf.header_meta import HeaderMeta

IGeoJsonFeature = GeoJsonFeature
SKIP = object()


@decode_errors(InvalidGeometryError)
def _read_geometry(feature, header, spatial, direct):
    raw = feature.Geometry()
    geometry = geom = None
    if raw is not None:
        if direct:
            geom = from_geometry(raw, header.geometry_type, as_shapely=True)
        else:
            geometry = from_geometry(raw, header.geometry_type)
            if spatial:
                geom = shape(geometry)
    return geometry, geom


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
    as_row=False,
):
    geometry, geom = _read_geometry(
        feature, header, spatial, (as_shapely or as_row) and precision is None
    )
    if spatial:
        if geom is None:
            return SKIP
        target = geom.envelope if predicate == "bbox" else geom
        if not any(f.prep_bbox.intersects(target) for f in spatial):
            return SKIP
    if precision is not None and geometry is not None:
        _round_geometry(geometry, precision)
        if as_shapely or as_row:
            geom = shape(geometry)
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
    if as_row:
        return props, geom
    return GeoJsonFeature(geometry=geometry, properties=props)


def _round_geometry(geometry, precision):
    if geometry.type == "GeometryCollection":
        for part in geometry.geometries:
            _round_geometry(part, precision)
    else:
        geometry["coordinates"] = geometry.clean_coordinates(
            geometry.coordinates, precision
        )
