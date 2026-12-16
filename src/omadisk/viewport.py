from dataclasses import dataclass
from enum import Enum


class ViewportSize(Enum):
    COMPACT = "compact"
    REGULAR = "regular"
    WIDE = "wide"


@dataclass(frozen=True)
class Viewport:
    size: ViewportSize
    width: int

    COMPACT_MAX = 899
    WIDE_MIN = 1400

    @classmethod
    def from_width(cls, width: int) -> Viewport:
        if width <= cls.COMPACT_MAX:
            size = ViewportSize.COMPACT
        elif width >= cls.WIDE_MIN:
            size = ViewportSize.WIDE
        else:
            size = ViewportSize.REGULAR
        return cls(size=size, width=width)

    @property
    def show_details(self) -> bool:
        return True

    @property
    def stacked(self) -> bool:
        return self.size is ViewportSize.COMPACT

    @property
    def split(self) -> tuple[int, int]:
        if self.size is ViewportSize.WIDE:
            return (2, 1)
        return (3, 1)
