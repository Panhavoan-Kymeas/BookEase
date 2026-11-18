"""Limit/offset pagination and whitelisted sorting shared by list endpoints."""

from dataclasses import dataclass
from typing import Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import AppError

MAX_LIMIT = 100


@dataclass(frozen=True)
class PageParams:
    limit: int
    offset: int


def page_params(
    limit: int = Query(20, ge=1, le=MAX_LIMIT, description="Page size"),
    offset: int = Query(0, ge=0, le=100_000, description="Number of items to skip"),
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


def paginate(db: Session, stmt: Select[Any], params: PageParams) -> tuple[list[Any], int]:
    """Runs a COUNT over the filtered query plus the page query (2 queries, no N+1)."""
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = list(db.scalars(stmt.limit(params.limit).offset(params.offset)).unique())
    return items, total


class InvalidSortError(AppError):
    status_code = 422
    code = "INVALID_SORT"


def order_by_param(
    sort: str | None, allowed: dict[str, ColumnElement[Any]], default: str
) -> list[ColumnElement[Any]]:
    """`sort=field` ascending, `sort=-field` descending; only whitelisted fields are accepted."""
    raw = sort or default
    descending = raw.startswith("-")
    field = raw.removeprefix("-")
    if field not in allowed:
        raise InvalidSortError(f"Cannot sort by '{field}'.", details={"allowed": sorted(allowed)})
    column = allowed[field]
    return [column.desc() if descending else column.asc()]
