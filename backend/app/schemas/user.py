"""Kullanıcı ve kimlik doğrulama şemaları."""

from datetime import datetime

from pydantic import EmailStr, Field, field_validator
from sqlmodel import SQLModel


class UserBrief(SQLModel):
    id: int
    full_name: str
    email: EmailStr


class UserRead(UserBrief):
    is_active: bool
    created_at: datetime


class RegisterRequest(SQLModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class LoginRequest(SQLModel):
    email: EmailStr
    password: str


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead
