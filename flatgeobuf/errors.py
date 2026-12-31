from functools import wraps
from struct import error as StructError

from shapely.errors import ShapelyError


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


def decode_errors(error):
    """Translate decoder failures while leaving user callbacks outside the boundary."""

    def decorate(fn):
        @wraps(fn)
        def decode(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except FlatGeobufError:
                raise
            except (
                StructError,
                IndexError,
                ValueError,
                OverflowError,
                RecursionError,
                ShapelyError,
            ) as exc:
                raise error(f"Malformed FlatGeobuf data in {fn.__name__}") from exc

        return decode

    return decorate
