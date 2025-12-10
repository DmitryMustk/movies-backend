from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=64)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserMe(BaseModel):
    id: int
    email: EmailStr
    created_at: datetime


class FavoriteIn(BaseModel):
    tmdb_id: int
    title: str
    poster_path: str | None = None
    release_date: str | None = None
    vote_average: float | None = None
    overview: str | None = None


class FavoriteOut(FavoriteIn):
    added_at: datetime


class SyncRequest(BaseModel):
    items: list[FavoriteIn]


class SyncResponse(BaseModel):
    items: list[FavoriteOut]
