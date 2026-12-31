from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


from typing import Literal
from pydantic import HttpUrl


class NewsDraftCreate(BaseModel):
    slug: str = Field(min_length=3, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=8, max_length=300)
    subtitle: str | None = Field(default=None, max_length=500)
    summary: str = Field(min_length=20, max_length=3000)
    body: str = Field(min_length=50, max_length=100000)
    category_id: str | None = None
    edit_note: str | None = Field(default="Initial draft", max_length=500)


class NewsDraftUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=8, max_length=300)
    subtitle: str | None = Field(default=None, max_length=500)
    summary: str | None = Field(default=None, min_length=20, max_length=3000)
    body: str | None = Field(default=None, min_length=50, max_length=100000)
    category_id: str | None = None
    edit_note: str = Field(default="Content update", max_length=500)


class NewsSourceCreate(BaseModel):
    title: str = Field(min_length=2, max_length=250)
    url: HttpUrl
    source_type: Literal[
        "official", "news_agency", "independent_media", "academic",
        "public_database", "document", "interview", "eyewitness", "other"
    ] = "other"
    note: str | None = Field(default=None, max_length=5000)


class EditorialDecisionRequest(BaseModel):
    decision: Literal["approved", "revision_required", "rejected"]
    note: str | None = Field(default=None, max_length=10000)


class NewsDraftResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    body: str
    status: str
    current_version_number: int
    published_version_number: int | None
    author_user_id: str
    created_at: datetime
    updated_at: datetime


class NewsPublicResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    body: str
    category_id: str | None
    published_at: datetime
    author_user_id: str
    version_number: int


class NewsVersionResponse(BaseModel):
    version_number: int
    title: str
    subtitle: str | None
    summary: str
    body: str
    edit_note: str | None
    created_by_user_id: str
    created_at: datetime



class NewsCategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=500)
    display_order: int = Field(default=0, ge=0, le=10000)


class NewsCategoryResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str | None
    display_order: int
