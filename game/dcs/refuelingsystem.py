from __future__ import annotations

from enum import Enum, unique
from typing import Any, Optional


@unique
class RefuelingSystem(Enum):
    """Air-to-air refueling hardware.

    Receivers carry exactly one system (a boom receptacle or a probe). Tankers can
    support one or more (a KC-135 is boom only, a KC-135MPRS is drogue only, which
    serves probe-equipped receivers).
    """

    BOOM = "boom"
    PROBE = "probe"

    @classmethod
    def from_data(cls, value: Optional[str]) -> Optional[RefuelingSystem]:
        if value is None:
            return None
        return cls(str(value).lower())

    @classmethod
    def set_from_data(cls, value: Any) -> frozenset[RefuelingSystem]:
        if value is None:
            return frozenset()
        if isinstance(value, str):
            value = [value]
        return frozenset(cls(str(v).lower()) for v in value)
