from __future__ import annotations

from dataclasses import dataclass

from flatgeobuf.column_meta import ColumnMeta
from flatgeobuf.crs_meta import CrsMeta
from flatgeobuf.errors import InvalidHeaderError, decode_errors
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.FlatGeobuf.Header import Header


@dataclass
class HeaderMeta:
    geometry_type: int
    columns: list[ColumnMeta] | None
    envelope: list[float] | None  # Float64Array
    features_count: int
    index_node_size: int
    crs: CrsMeta | None
    title: str | None
    description: str | None
    metadata: str | None
    name: str | None = None
    has_z: bool = False
    has_m: bool = False
    has_t: bool = False
    has_tm: bool = False


def _text(value: bytes | None) -> str | None:
    return value.decode() if value is not None else None


def read_columns(source: Header | Feature) -> list[ColumnMeta]:
    columns = []
    for j in range(source.ColumnsLength()):
        column = source.Columns(j)
        if not column:
            raise InvalidHeaderError("Column unexpectedly missing")
        # NOTE: FlatBuf returns bytes, not str
        column_name = column.Name()
        if not column_name:
            raise InvalidHeaderError("Column name unexpectedly missing")
        columns.append(
            ColumnMeta(
                name=column_name.decode("utf-8"),
                type=column.Type(),
                title=_text(column.Title()),
                description=_text(column.Description()),
                width=column.Width(),
                precision=column.Precision(),
                scale=column.Scale(),
                nullable=column.Nullable(),
                unique=column.Unique(),
                primary_key=column.PrimaryKey(),
                metadata=_text(column.Metadata()),
            )
        )
    return columns


@decode_errors(InvalidHeaderError)
def from_byte_buffer(bb: bytes | bytearray) -> HeaderMeta:
    if not 4 <= int.from_bytes(bb[:4], "little") <= len(bb) - 4:
        raise InvalidHeaderError("Invalid header root offset")
    header = Header.GetRootAsHeader(bb, 0)
    features_count = header.FeaturesCount()
    index_node_size = header.IndexNodeSize()

    crs = header.Crs()
    crs_meta = None
    if crs:
        crs_meta = CrsMeta(
            org=_text(crs.Org()),
            code=crs.Code(),
            name=_text(crs.Name()),
            description=_text(crs.Description()),
            wkt=_text(crs.Wkt()),
            code_string=_text(crs.CodeString()),
        )

    header_meta = HeaderMeta(
        geometry_type=header.GeometryType(),
        columns=read_columns(header),
        name=_text(header.Name()),
        has_z=header.HasZ(),
        has_m=header.HasM(),
        has_t=header.HasT(),
        has_tm=header.HasTm(),
        envelope=header.EnvelopeAsNumpy().tolist() if header.EnvelopeLength() else None,
        features_count=features_count,
        index_node_size=index_node_size,
        crs=crs_meta,
        title=_text(header.Title()),
        description=_text(header.Description()),
        metadata=_text(header.Metadata()),
    )

    return header_meta
