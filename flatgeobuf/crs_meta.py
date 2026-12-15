from dataclasses import dataclass


@dataclass
class CrsMeta:
    org: str | None = None
    code: int = 0
    name: str | None = None
    description: str | None = None
    wkt: str | None = None
    code_string: str | None = None
