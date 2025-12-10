from typing import Annotated

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import User, FavoriteMovie
from .schemas import (
    UserCreate,
    Token,
    UserMe,
    FavoriteIn,
    FavoriteOut,
    SyncRequest,
    SyncResponse,
)
from .auth import (
    hash_password,
    authenticate_user,
    create_access_token,
    get_user_by_email,
    get_current_user,
)

app = FastAPI(title="Movies Favorites Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/register", response_model=UserMe, status_code=201)
def register(payload: UserCreate, db: Annotated[Session, Depends(get_db)]):
    if get_user_by_email(db, payload.email):
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return UserMe(id=user.id, email=user.email, created_at=user.created_at)


@app.post("/auth/token", response_model=Token)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
):
    user = authenticate_user(db, form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token(user.id)
    return Token(access_token=token)


@app.get("/users/me", response_model=UserMe)
def me(current_user: Annotated[User, Depends(get_current_user)]):
    return UserMe(id=current_user.id, email=current_user.email, created_at=current_user.created_at)


@app.get("/favorites", response_model=list[FavoriteOut])
def list_favorites(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    rows = (
        db.query(FavoriteMovie)
        .filter(FavoriteMovie.user_id == current_user.id)
        .order_by(FavoriteMovie.added_at.desc())
        .all()
    )
    return [
        FavoriteOut(
            tmdb_id=r.tmdb_id,
            title=r.title,
            poster_path=r.poster_path,
            release_date=r.release_date,
            vote_average=r.vote_average,
            overview=r.overview,
            added_at=r.added_at,
        )
        for r in rows
    ]


@app.post("/favorites", response_model=FavoriteOut, status_code=201)
def add_favorite(
    item: FavoriteIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    exists = (
        db.query(FavoriteMovie)
        .filter(FavoriteMovie.user_id == current_user.id, FavoriteMovie.tmdb_id == item.tmdb_id)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Already in favorites")

    row = FavoriteMovie(
        user_id=current_user.id,
        tmdb_id=item.tmdb_id,
        title=item.title,
        poster_path=item.poster_path,
        release_date=item.release_date,
        vote_average=item.vote_average,
        overview=item.overview,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    return FavoriteOut(
        tmdb_id=row.tmdb_id,
        title=row.title,
        poster_path=row.poster_path,
        release_date=row.release_date,
        vote_average=row.vote_average,
        overview=row.overview,
        added_at=row.added_at,
    )


@app.delete("/favorites/{tmdb_id}", status_code=204)
def remove_favorite(
    tmdb_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    row = (
        db.query(FavoriteMovie)
        .filter(FavoriteMovie.user_id == current_user.id, FavoriteMovie.tmdb_id == tmdb_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Not found")

    db.delete(row)
    db.commit()
    return None


@app.post("/favorites/sync", response_model=SyncResponse)
def sync_favorites(
    payload: SyncRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    incoming = {i.tmdb_id: i for i in payload.items}

    existing_rows = (
        db.query(FavoriteMovie)
        .filter(FavoriteMovie.user_id == current_user.id)
        .all()
    )
    existing_ids = {r.tmdb_id for r in existing_rows}

    for tmdb_id, item in incoming.items():
        if tmdb_id in existing_ids:
            continue
        db.add(
            FavoriteMovie(
                user_id=current_user.id,
                tmdb_id=item.tmdb_id,
                title=item.title,
                poster_path=item.poster_path,
                release_date=item.release_date,
                vote_average=item.vote_average,
                overview=item.overview,
            )
        )

    db.commit()

    rows = (
        db.query(FavoriteMovie)
        .filter(FavoriteMovie.user_id == current_user.id)
        .order_by(FavoriteMovie.added_at.desc())
        .all()
    )
    return SyncResponse(
        items=[
            FavoriteOut(
                tmdb_id=r.tmdb_id,
                title=r.title,
                poster_path=r.poster_path,
                release_date=r.release_date,
                vote_average=r.vote_average,
                overview=r.overview,
                added_at=r.added_at,
            )
            for r in rows
        ]
    )

