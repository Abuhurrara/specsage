"""Workspaces, members, invitations and API keys."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.tokens import API_KEY_PREFIX, hash_token, new_api_key, new_token
from app.models import ApiKey, Invitation, Membership, Role, User, Workspace

_MAX_ACTIVE_KEYS = 20
_MAX_OPEN_INVITATIONS = 50


async def list_memberships(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Workspace, Role]]:
    rows = await session.execute(
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user_id)
        .order_by(Membership.created_at, Workspace.id)
    )
    return [(workspace, Role(role)) for workspace, role in rows]


async def rename(session: AsyncSession, workspace_id: uuid.UUID, name: str) -> None:
    await session.execute(update(Workspace).where(Workspace.id == workspace_id).values(name=name))
    await session.commit()


# Members


async def list_members(
    session: AsyncSession, workspace_id: uuid.UUID
) -> list[tuple[User, Membership]]:
    rows = await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.workspace_id == workspace_id)
        .order_by(Membership.created_at, User.id)
    )
    return [(user, membership) for user, membership in rows]


async def _lock_member(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> Membership:
    # The lock makes two owners who remove each other at the same time take turns.
    await session.execute(
        select(Workspace.id).where(Workspace.id == workspace_id).with_for_update()
    )
    membership = await session.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace_id, Membership.user_id == user_id
        )
    )
    if membership is None:
        raise AppError("member_not_found", "The member does not exist.", HTTPStatus.NOT_FOUND)
    return membership


async def _keep_one_owner(session: AsyncSession, membership: Membership) -> None:
    owners = await session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.workspace_id == membership.workspace_id, Membership.role == Role.OWNER)
    )
    if membership.role == Role.OWNER and owners == 1:
        raise AppError("last_owner", "A workspace needs at least one owner.", HTTPStatus.CONFLICT)


async def change_role(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, role: Role
) -> None:
    membership = await _lock_member(session, workspace_id, user_id)
    if role != Role.OWNER:
        await _keep_one_owner(session, membership)
    membership.role = role
    await session.commit()


async def remove_member(session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
    membership = await _lock_member(session, workspace_id, user_id)
    await _keep_one_owner(session, membership)
    await session.delete(membership)
    await session.commit()


# Invitations


async def create_invitation(
    session: AsyncSession, workspace_id: uuid.UUID, role: Role, days: int
) -> tuple[Invitation, str]:
    """The token is returned once and cannot be shown again."""
    if len(await list_invitations(session, workspace_id)) >= _MAX_OPEN_INVITATIONS:
        raise AppError(
            "too_many_invitations", "Delete unused invitations first.", HTTPStatus.CONFLICT
        )
    token = new_token()
    invitation = Invitation(
        workspace_id=workspace_id,
        token_hash=hash_token(token),
        role=role,
        expires_at=datetime.now(UTC) + timedelta(days=days),
    )
    session.add(invitation)
    await session.commit()
    await session.refresh(invitation)
    return invitation, token


async def list_invitations(session: AsyncSession, workspace_id: uuid.UUID) -> Sequence[Invitation]:
    rows = await session.scalars(
        select(Invitation)
        .where(
            Invitation.workspace_id == workspace_id,
            Invitation.expires_at > func.clock_timestamp(),
        )
        .order_by(Invitation.created_at.desc())
    )
    return rows.all()


async def delete_invitation(
    session: AsyncSession, workspace_id: uuid.UUID, invitation_id: uuid.UUID
) -> None:
    invitation = await session.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id, Invitation.workspace_id == workspace_id
        )
    )
    if invitation is None:
        raise AppError(
            "invitation_not_found", "The invitation does not exist.", HTTPStatus.NOT_FOUND
        )
    await session.delete(invitation)
    await session.commit()


async def join_by_invitation(session: AsyncSession, user_id: uuid.UUID, token: str) -> uuid.UUID:
    """Use an invitation once. The caller commits."""
    invitation = await session.scalar(
        select(Invitation)
        .where(
            Invitation.token_hash == hash_token(token),
            Invitation.expires_at > func.clock_timestamp(),
        )
        .with_for_update()
    )
    if invitation is None:
        raise AppError(
            "invalid_invitation",
            "This invitation has expired or was already used.",
            HTTPStatus.NOT_FOUND,
        )
    if await session.get(Membership, (user_id, invitation.workspace_id)):
        raise AppError(
            "already_member", "You already belong to this workspace.", HTTPStatus.CONFLICT
        )
    session.add(
        Membership(user_id=user_id, workspace_id=invitation.workspace_id, role=invitation.role)
    )
    await session.delete(invitation)
    await session.flush()
    return invitation.workspace_id


# API keys


async def create_api_key(
    session: AsyncSession, workspace_id: uuid.UUID, name: str
) -> tuple[ApiKey, str]:
    """The key is returned once and cannot be shown again."""
    active = [key for key in await list_api_keys(session, workspace_id) if not key.revoked_at]
    if len(active) >= _MAX_ACTIVE_KEYS:
        raise AppError("too_many_api_keys", "Revoke unused keys first.", HTTPStatus.CONFLICT)
    secret = new_api_key()
    key = ApiKey(
        workspace_id=workspace_id,
        name=name,
        key_hash=hash_token(secret),
        prefix=secret[: len(API_KEY_PREFIX) + 4],
    )
    session.add(key)
    await session.commit()
    await session.refresh(key)
    return key, secret


async def list_api_keys(session: AsyncSession, workspace_id: uuid.UUID) -> Sequence[ApiKey]:
    rows = await session.scalars(
        select(ApiKey).where(ApiKey.workspace_id == workspace_id).order_by(ApiKey.created_at.desc())
    )
    return rows.all()


async def revoke_api_key(session: AsyncSession, workspace_id: uuid.UUID, key_id: uuid.UUID) -> None:
    key = await session.scalar(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.workspace_id == workspace_id)
    )
    if key is None:
        raise AppError("api_key_not_found", "The API key does not exist.", HTTPStatus.NOT_FOUND)
    if key.revoked_at is None:
        key.revoked_at = datetime.now(UTC)
        await session.commit()


async def find_api_key(session: AsyncSession, secret: str) -> ApiKey | None:
    """Look up a working key and note when it was used, at most once a minute."""
    key = await session.scalar(
        select(ApiKey).where(ApiKey.key_hash == hash_token(secret), ApiKey.revoked_at.is_(None))
    )
    if key is None:
        return None
    now = datetime.now(UTC)
    if key.last_used_at is None or now - key.last_used_at > timedelta(minutes=1):
        key.last_used_at = now
    return key
