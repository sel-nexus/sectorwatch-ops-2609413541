"""Expose sign-in and authenticated identity endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import create_access_token, get_current_user
from app.models.user import User
from app.schemas.auth import Identity, LoginRequest, LoginResponse
from app.services.auth import authenticate

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post("/login", response_model=LoginResponse, summary="Sign in a roster operator")
async def login(body: LoginRequest, db: Annotated[AsyncSession, Depends(get_db)]) -> LoginResponse:
    """Issue a token only after validating the supplied credentials."""
    user = await authenticate(db, body.email, body.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    return LoginResponse(access_token=create_access_token(user.id), user=Identity.model_validate(user))


@router.get("/me", response_model=Identity, summary="Get the authenticated operator")
async def me(user: Annotated[User, Depends(get_current_user)]) -> Identity:
    """Return the identity associated with a valid bearer token."""
    return Identity.model_validate(user)
