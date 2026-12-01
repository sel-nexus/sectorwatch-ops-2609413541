"""Define the public authentication request and response contract."""

import uuid

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """Accept a roster address and password."""

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=72)


class Identity(BaseModel):
    """Expose operator details without credential material."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    name: str
    role: str


class LoginResponse(BaseModel):
    """Return an expiring bearer token and its identity."""

    access_token: str
    token_type: str = "bearer"
    user: Identity
