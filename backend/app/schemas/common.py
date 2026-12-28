from typing import Annotated, Any

from fastapi import Depends, Query
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, EmailStr, Field


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class Message(BaseModel):
    message: str


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class Paging(BaseModel):
    limit: int
    offset: int


def paging(limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0)] = 0) -> Paging:
    return Paging(limit=limit, offset=offset)


PageParams = Annotated[Paging, Depends(paging)]


def _password(value: str) -> str:
    if len(set(value)) < 5:
        raise ValueError("Use a less repetitive password.")
    return value


def blank_to_none(value: Any) -> Any:
    return None if isinstance(value, str) and not value.strip() else value


Email = Annotated[EmailStr, Field(max_length=320), AfterValidator(str.lower)]
# Length over composition rules, per NIST SP 800-63B. The cap bounds hashing cost.
Password = Annotated[str, Field(min_length=12, max_length=200), AfterValidator(_password)]
Name = Annotated[str, Field(min_length=1, max_length=200)]
# The length limit sits on the inner str: a blank becomes None before it is checked.
OptionalText = Annotated[Annotated[str, Field(max_length=300)] | None, BeforeValidator(blank_to_none)]
