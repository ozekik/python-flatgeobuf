from io import BytesIO

import flatbuffers

from flatgeobuf import Reader
from flatgeobuf.constants import magicbytes
from flatgeobuf.FlatGeobuf import Column, Header
from flatgeobuf.FlatGeobuf.ColumnType import ColumnType


def column_vector(builder, table, name, kind):
    key = builder.CreateString(name)
    metadata = builder.CreateString("単位")
    Column.Start(builder)
    Column.AddName(builder, key)
    Column.AddType(builder, kind)
    Column.AddMetadata(builder, metadata)
    column = Column.End(builder)
    table.StartColumnsVector(builder, 1)
    builder.PrependUOffsetTRelative(column)
    return builder.EndVector()


def make_header(with_columns=True):
    b = flatbuffers.Builder(128)
    name = b.CreateString("観測")
    if with_columns:
        columns = column_vector(b, Header, "global", ColumnType.Int)
    Header.Start(b)
    Header.AddIndexNodeSize(b, 0)
    Header.AddName(b, name)
    Header.AddHasZ(b, True)
    Header.AddHasM(b, True)
    Header.AddHasT(b, True)
    Header.AddHasTm(b, True)
    if with_columns:
        Header.AddColumns(b, columns)
    b.FinishSizePrefixed(Header.End(b))
    return magicbytes + b.Output()


def test_header_metadata():
    headers = []
    list(Reader(BytesIO(make_header()), header_meta_fn=headers.append))
    (header,) = headers
    assert header.name == "観測"
    assert header.has_z and header.has_m and header.has_t and header.has_tm
    assert header.columns[0].metadata == "単位"
