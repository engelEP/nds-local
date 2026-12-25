"""The two ways a long list is sent, and the query parameters that ask for them.

A route takes ``PageQuery`` and answers ``paging.page(total, load)``, or takes
``SliceQuery``, reads ``slicing.after(n)`` and answers ``slicing.slice(...)``.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict

from server.db.models import COLUMN_MAX

_MAX_ITEMS = 20
_PAGE_SIZE = 20
_SLICE_SIZE = 5


class Page[T](BaseModel):
    """A numbered page."""

    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    page: int
    page_size: int
    total: int
    pages: int


class Slice[T](BaseModel):
    """A run of items and where the next one starts, for progressive loading."""

    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    next_cursor: str | None
    total: int


@dataclass(frozen=True)
class PageRequest:
    number: int
    size: int

    def page[T](self, total: int, load: Callable[[int, int], Sequence[T]]) -> Page[T]:
        """``load(offset, count)`` is asked for this page only. Past the end it is empty."""
        offset = min((self.number - 1) * self.size, total)
        return Page(
            items=list(load(offset, min(self.size, total - offset))),
            page=self.number,
            page_size=self.size,
            total=total,
            pages=-(-total // self.size),
        )


@dataclass(frozen=True)
class SliceRequest:
    limit: int
    cursor: str | None

    def after(self, numbers: int) -> tuple[int, ...] | None:
        """The position the cursor holds, of that many numbers. None at the start."""
        return None if self.cursor is None else _decode(self.cursor, numbers)

    def slice[T](
        self, items: Sequence[T], total: int, next_position: tuple[int, ...] | None
    ) -> Slice[T]:
        """``next_position`` is that of the last item, or None when nothing follows."""
        cursor = None if next_position is None else _encode(next_position)
        return Slice(items=list(items), next_cursor=cursor, total=total)


def _page_request(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=_MAX_ITEMS)] = _PAGE_SIZE,
) -> PageRequest:
    return PageRequest(page, page_size)


def _slice_request(
    limit: Annotated[int, Query(ge=1, le=_MAX_ITEMS)] = _SLICE_SIZE,
    cursor: str | None = None,
) -> SliceRequest:
    return SliceRequest(limit, cursor)


PageQuery = Annotated[PageRequest, Depends(_page_request)]
SliceQuery = Annotated[SliceRequest, Depends(_slice_request)]


def _encode(position: tuple[int, ...]) -> str:
    text = ".".join(str(number) for number in position)
    return base64.urlsafe_b64encode(text.encode("ascii")).decode("ascii").rstrip("=")


def _decode(cursor: str, numbers: int) -> tuple[int, ...]:
    """Only a text ``_encode`` could have written is taken."""
    # Each number has at most 19 digits and a separator, which bounds the length.
    if len(cursor) <= numbers * 28 and re.fullmatch(r"[A-Za-z0-9_-]+", cursor):
        try:
            text = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode("ascii")
        except ValueError:
            text = ""
        parts = text.split(".")
        if len(parts) == numbers and all(re.fullmatch(r"[0-9]{1,19}", part) for part in parts):
            position = tuple(int(part) for part in parts)
            if max(position) <= COLUMN_MAX and _encode(position) == cursor:
                return position
    raise RequestValidationError(
        [{"type": "value_error", "loc": ("query", "cursor"), "msg": "is not a cursor"}]
    )
