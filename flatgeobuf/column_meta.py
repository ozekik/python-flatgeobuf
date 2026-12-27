from dataclasses import dataclass


@dataclass
class ColumnMeta:
    name: str
    type: int
    title: str | None = None
    description: str | None = None
    width: int = 0
    precision: int = 0
    scale: int = 0
    nullable: bool = False
    unique: bool = False
    primary_key: bool = False
    metadata: str | None = None
