"""Accounts, passwords and sessions, built on the fastapi-users library.

The library hashes passwords, spends equal time on unknown accounts and reads the cookie.
This module supplies storage, and sessions that can be revoked.
"""

import uuid
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any

from fastapi.security import OAuth2PasswordRequestForm
from fastapi_users import BaseUserManager, InvalidPasswordException, UUIDIDMixin, schemas
from fastapi_users.authentication.strategy.base import Strategy
from fastapi_users.db import BaseUserDatabase
from fastapi_users.exceptions import UserAlreadyExists
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.tokens import hash_token, new_token
from app.models import Membership, Role, User, UserSession, Workspace
from app.services.workspaces import join_by_invitation

MIN_PASSWORD_LENGTH = 10


class UserDatabase(BaseUserDatabase[User, uuid.UUID]):
    """Leaves the commit to the caller, so an account and its workspace are created together."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, id: uuid.UUID) -> User | None:
        return await self._session.get(User, id)

    async def get_by_email(self, email: str) -> User | None:
        found: User | None = await self._session.scalar(
            select(User).where(func.lower(User.email) == email.lower())
        )
        return found

    async def create(self, create_dict: dict[str, Any]) -> User:
        user = User(**create_dict)
        self._session.add(user)
        await self._session.flush()
        return user

    async def update(self, user: User, update_dict: dict[str, Any]) -> User:
        for name, value in update_dict.items():
            setattr(user, name, value)
        await self._session.flush()
        return user


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    async def validate_password(self, password: str, user: Any) -> None:
        if len(password) < MIN_PASSWORD_LENGTH:
            raise InvalidPasswordException(
                f"The password needs at least {MIN_PASSWORD_LENGTH} characters."
            )
        name = user.email.split("@")[0].lower()
        if len(set(password)) < 5 or password.lower() in (user.email.lower(), name):
            raise InvalidPasswordException("This password is too easy to guess.")


class SessionStrategy(Strategy[User, uuid.UUID]):
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._lifetime = timedelta(days=settings.session_days)

    async def read_token(
        self, token: str | None, user_manager: BaseUserManager[User, uuid.UUID]
    ) -> User | None:
        if not token:
            return None
        found: User | None = await self._session.scalar(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_hash == hash_token(token),
                UserSession.expires_at > func.clock_timestamp(),
            )
        )
        return found

    async def write_token(self, user: User) -> str:
        token = new_token()
        self._session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=datetime.now(UTC) + self._lifetime,
            )
        )
        await self._session.commit()
        return token

    async def destroy_token(self, token: str, user: User) -> None:
        await self._session.execute(
            delete(UserSession).where(UserSession.token_hash == hash_token(token))
        )
        await self._session.commit()


async def register(
    session: AsyncSession,
    manager: UserManager,
    settings: Settings,
    *,
    email: str,
    password: str,
    workspace_name: str,
    invitation_token: str | None,
) -> User:
    """Create an account with its own workspace, or join the workspace of an invitation."""
    if not settings.signup_enabled and not invitation_token:
        raise AppError("signup_disabled", "New accounts need an invitation.", HTTPStatus.FORBIDDEN)
    try:
        user = await manager.create(
            schemas.BaseUserCreate(email=email.lower(), password=password), safe=True
        )
    except InvalidPasswordException as exc:
        raise AppError("weak_password", str(exc.reason), HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    except (UserAlreadyExists, IntegrityError) as exc:
        raise AppError(
            "email_taken", "An account with this email already exists.", HTTPStatus.CONFLICT
        ) from exc
    if invitation_token:
        await join_by_invitation(session, user.id, invitation_token)
    else:
        workspace = Workspace(name=workspace_name)
        session.add(workspace)
        await session.flush()
        session.add(Membership(user_id=user.id, workspace_id=workspace.id, role=Role.OWNER))
    await session.commit()
    return user


async def check_credentials(manager: UserManager, email: str, password: str) -> User:
    user = await manager.authenticate(OAuth2PasswordRequestForm(username=email, password=password))
    if user is None or not user.is_active:
        # The same answer in every case, so that it does not reveal which accounts exist.
        raise AppError(
            "invalid_credentials", "The email or password is wrong.", HTTPStatus.UNAUTHORIZED
        )
    return user


async def set_password(
    session: AsyncSession, manager: UserManager, user: User, password: str
) -> None:
    """Change the password and sign out everywhere. The caller commits."""
    try:
        await manager.validate_password(password, user)
    except InvalidPasswordException as exc:
        raise AppError("weak_password", str(exc.reason), HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    user.hashed_password = manager.password_helper.hash(password)
    await session.execute(delete(UserSession).where(UserSession.user_id == user.id))
