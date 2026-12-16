"""Sayfalı liste yanıtları için ortak sözleşme."""

from pydantic import BaseModel, Field


class Page[T](BaseModel):
    """İmleçli sayfa: `next_cursor` doluysa aynı isteğe `cursor=<next_cursor>` eklenerek
    sonraki sayfa alınır. `total` yalnızca toplamın anlamlı olduğu listelerde ve ilk
    sayfada (imleçsiz istek) döner."""

    items: list[T] = Field(default_factory=list)
    next_cursor: str | None = None
    total: int | None = None
