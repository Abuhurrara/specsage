import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.models import Role
from app.rag.text import clean_text


def _one_line(value: str) -> str:
    value = " ".join(clean_text(value).split())
    if not value:
        raise ValueError("The name is empty")
    return value


def _storable(value: str) -> str:
    value.encode()  # lone surrogates raise UnicodeEncodeError, which is a ValueError
    return value


# The upper limit keeps password hashing from being used to overload the server.
Password = Annotated[str, StringConstraints(max_length=128), AfterValidator(_storable)]
Token = Annotated[str, StringConstraints(max_length=200), AfterValidator(_storable)]
Name = Annotated[str, StringConstraints(max_length=120), AfterValidator(_one_line)]
KeyName = Annotated[str, StringConstraints(max_length=80), AfterValidator(_one_line)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Password
    workspace_name: Name = "My workspace"
    invitation_token: Token | None = None


class LoginRequest(BaseModel):
    email: Annotated[str, StringConstraints(max_length=320), AfterValidator(_storable)]
    password: Password


class PasswordChange(BaseModel):
    current_password: Password
    new_password: Password


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    role: Role


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    # Send this back as the X-CSRF-Token header on every request that changes something.
    csrf_token: str
    active_workspace_id: uuid.UUID | None
    workspaces: list[WorkspaceOut]
    max_upload_mb: int
    ai_configured: bool  # without it, documents wait and questions are refused


class WorkspaceChoice(BaseModel):
    workspace_id: uuid.UUID


class WorkspaceUpdate(BaseModel):
    name: Name


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: Role
    joined_at: datetime


class RoleUpdate(BaseModel):
    role: Role


class InvitationCreate(BaseModel):
    role: Role = Role.MEMBER


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Role
    created_at: datetime
    expires_at: datetime


class InvitationCreated(InvitationOut):
    token: str = Field(description="Shown once. Anyone who has it can join.")


class InvitationAccept(BaseModel):
    token: Token


class ApiKeyCreate(BaseModel):
    name: KeyName


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiKeyCreated(ApiKeyOut):
    key: str = Field(description="Shown once. Store it somewhere safe.")
