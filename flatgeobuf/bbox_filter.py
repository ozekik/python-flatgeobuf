from math import isfinite

from geojson import Feature
from shapely.geometry import box, shape
from shapely.prepared import prep

from flatgeobuf.packedrtree import Rect


class BBoxFilter:
    def __init__(self, bbox: Rect):
        if (
            len(bbox) != 4
            or not all(map(isfinite, bbox))
            or bbox[0] > bbox[2]
            or bbox[1] > bbox[3]
        ):
            raise ValueError("Invalid bbox")
        self.box = box(*bbox)
        self.prep_bbox = prep(self.box)

    def has_intersection(self, feature: Feature) -> bool:
        return feature.geometry is not None and self.prep_bbox.intersects(
            shape(feature.geometry)
        )
