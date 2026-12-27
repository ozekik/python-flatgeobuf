class FlatGeobufError(ValueError):
    """Malformed FlatGeobuf data or range response."""


class InvalidHeaderError(FlatGeobufError):
    pass


class InvalidFeatureError(FlatGeobufError):
    pass


class InvalidGeometryError(InvalidFeatureError):
    pass


class InvalidIndexError(FlatGeobufError):
    pass


class RangeRequestError(FlatGeobufError):
    pass
