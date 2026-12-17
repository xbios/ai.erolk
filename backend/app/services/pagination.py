"""İmleçli (keyset) sayfalama.

Offset yerine son öğenin sıralama değerleri imlece yazılır; sonraki sayfa
`(a, b) > (son_a, son_b)` koşuluyla alınır. Böylece derin sayfalar da hızlı kalır ve
araya kayıt eklenince öğeler kaymaz. İmleç istemci için opaktır (base64 JSON).
"""

import base64
import binascii
import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import DateTime, Integer, and_, func, or_
from sqlalchemy.orm import InstrumentedAttribute
from sqlmodel import Session, select
from sqlmodel.sql.expression import SelectOfScalar

INVALID_CURSOR = "Geçersiz sayfa imleci"


def _encode(values: Sequence[Any]) -> str:
    payload = [value.isoformat() if isinstance(value, datetime) else value for value in values]
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str, columns: Sequence[InstrumentedAttribute]) -> list[Any]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, INVALID_CURSOR) from exc
    if not isinstance(payload, list) or len(payload) != len(columns):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, INVALID_CURSOR)

    values: list[Any] = []
    for column, value in zip(columns, payload, strict=True):
        # TypeDecorator'lar (ör. SQLModel UTCDateTime) python_type vermez; asıl tipe bakılır.
        column_type = getattr(column.type, "impl", column.type)
        try:
            if isinstance(column_type, DateTime):
                values.append(datetime.fromisoformat(value))
            elif (
                isinstance(column_type, Integer)
                and isinstance(value, int)
                and not isinstance(value, bool)
            ):
                values.append(value)
            else:
                raise TypeError
        except (TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, INVALID_CURSOR) from exc
    return values


def _after(columns: Sequence[InstrumentedAttribute], values: Sequence[Any], descending: bool):
    """Sözlük sırasında `columns > values` (azalan sırada `<`) koşulu."""
    conditions = []
    for index, column in enumerate(columns):
        equal_prefix = [columns[i] == values[i] for i in range(index)]
        beyond = column < values[index] if descending else column > values[index]
        conditions.append(and_(*equal_prefix, beyond))
    return or_(*conditions)


def count_rows(session: Session, statement: SelectOfScalar) -> int:
    return session.exec(select(func.count()).select_from(statement.subquery())).one()


def paginate[M](
    session: Session,
    statement: SelectOfScalar[M],
    columns: Sequence[InstrumentedAttribute],
    *,
    cursor: str | None,
    limit: int,
    descending: bool = False,
) -> tuple[list[M], str | None]:
    """`statement`'ı `columns` sırasına göre sayfalar; (öğeler, sonraki imleç) döner.

    Son sütun benzersiz olmalı (genellikle `id`), aksi halde sayfa sınırında kayıt atlanabilir.
    """
    if cursor:
        statement = statement.where(_after(columns, _decode(cursor, columns), descending))
    order = [column.desc() if descending else column.asc() for column in columns]
    rows = list(session.exec(statement.order_by(*order).limit(limit + 1)).all())

    if len(rows) <= limit:
        return rows, None
    rows = rows[:limit]
    last = rows[-1]
    return rows, _encode([getattr(last, column.key) for column in columns])
