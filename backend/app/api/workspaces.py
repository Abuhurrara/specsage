import uuid
from http import HTTPStatus

from fastapi import APIRouter
from sqlalchemy import select, update

from app.api.deps import (
    MemberDep,
    OwnerDep,
    RateLimiterDep,
    SessionDep,
    SettingsDep,
    SignedInDep,
)
from app.core.errors import AppError
from app.core.tokens import csrf_token, hash_token
from app.models import UserSession
from app.providers.factory import is_configured
from app.schemas.accounts import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyOut,
    InvitationAccept,
    InvitationCreate,
    InvitationCreated,
    InvitationOut,
    MemberOut,
    MeOut,
    RoleUpdate,
    WorkspaceChoice,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services import workspaces
from app.services.limits import HOUR

me = APIRouter(tags=["account"])
router = APIRouter(prefix="/workspace", tags=["workspace"])


@me.get("/me")
async def get_me(caller: SignedInDep, session: SessionDep, settings: SettingsDep) -> MeOut:
    """The signed-in person, their workspaces, and the CSRF token for this session."""
    memberships = await workspaces.list_memberships(session, caller.user.id)
    chosen = await session.scalar(
        select(UserSession.workspace_id).where(UserSession.token_hash == hash_token(caller.token))
    )
    ids = [workspace.id for workspace, _ in memberships]
    return MeOut(
        id=caller.user.id,
        email=caller.user.email,
        csrf_token=csrf_token(caller.token),
        active_workspace_id=chosen if chosen in ids else next(iter(ids), None),
        workspaces=[
            WorkspaceOut(id=workspace.id, name=workspace.name, role=role)
            for workspace, role in memberships
        ],
        max_upload_mb=settings.max_upload_mb,
        ai_configured=is_configured(settings),
    )


async def _activate(session: SessionDep, caller: SignedInDep, workspace_id: uuid.UUID) -> None:
    await session.execute(
        update(UserSession)
        .where(UserSession.token_hash == hash_token(caller.token))
        .values(workspace_id=workspace_id)
    )
    await session.commit()


@me.put("/me/workspace", status_code=HTTPStatus.NO_CONTENT)
async def choose_workspace(body: WorkspaceChoice, caller: SignedInDep, session: SessionDep) -> None:
    """Switch this session to another workspace of the signed-in person."""
    memberships = await workspaces.list_memberships(session, caller.user.id)
    if body.workspace_id not in [workspace.id for workspace, _ in memberships]:
        raise AppError("workspace_not_found", "The workspace does not exist.", HTTPStatus.NOT_FOUND)
    await _activate(session, caller, body.workspace_id)


@me.post("/invitations/accept", status_code=HTTPStatus.NO_CONTENT)
async def accept_invitation(
    body: InvitationAccept, caller: SignedInDep, session: SessionDep, limiter: RateLimiterDep
) -> None:
    """Join a workspace and switch to it."""
    await limiter.check((f"invitation:{caller.user.id}", 20, HOUR))
    workspace_id = await workspaces.join_by_invitation(session, caller.user.id, body.token)
    await _activate(session, caller, workspace_id)


@router.patch("", status_code=HTTPStatus.NO_CONTENT)
async def rename_workspace(body: WorkspaceUpdate, owner: OwnerDep, session: SessionDep) -> None:
    await workspaces.rename(session, owner.workspace_id, body.name)


@router.get("/members")
async def list_members(member: MemberDep, session: SessionDep) -> list[MemberOut]:
    return [
        MemberOut(
            user_id=user.id, email=user.email, role=membership.role, joined_at=membership.created_at
        )
        for user, membership in await workspaces.list_members(session, member.workspace_id)
    ]


@router.patch("/members/{user_id}", status_code=HTTPStatus.NO_CONTENT)
async def change_role(
    user_id: uuid.UUID, body: RoleUpdate, owner: OwnerDep, session: SessionDep
) -> None:
    await workspaces.change_role(session, owner.workspace_id, user_id, body.role)


@router.delete("/members/{user_id}", status_code=HTTPStatus.NO_CONTENT)
async def remove_member(user_id: uuid.UUID, member: MemberDep, session: SessionDep) -> None:
    """Owners can remove anyone. Members can only leave."""
    if not member.is_owner and user_id != member.user_id:
        raise AppError("not_allowed", "Only an owner can do this.", HTTPStatus.FORBIDDEN)
    await workspaces.remove_member(session, member.workspace_id, user_id)


@router.get("/invitations")
async def list_invitations(owner: OwnerDep, session: SessionDep) -> list[InvitationOut]:
    rows = await workspaces.list_invitations(session, owner.workspace_id)
    return [InvitationOut.model_validate(row) for row in rows]


@router.post("/invitations", status_code=HTTPStatus.CREATED)
async def create_invitation(
    body: InvitationCreate, owner: OwnerDep, session: SessionDep, settings: SettingsDep
) -> InvitationCreated:
    invitation, token = await workspaces.create_invitation(
        session, owner.workspace_id, body.role, settings.invitation_days
    )
    return InvitationCreated(**InvitationOut.model_validate(invitation).model_dump(), token=token)


@router.delete("/invitations/{invitation_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_invitation(invitation_id: uuid.UUID, owner: OwnerDep, session: SessionDep) -> None:
    await workspaces.delete_invitation(session, owner.workspace_id, invitation_id)


@router.get("/api-keys")
async def list_api_keys(owner: OwnerDep, session: SessionDep) -> list[ApiKeyOut]:
    rows = await workspaces.list_api_keys(session, owner.workspace_id)
    return [ApiKeyOut.model_validate(row) for row in rows]


@router.post("/api-keys", status_code=HTTPStatus.CREATED)
async def create_api_key(body: ApiKeyCreate, owner: OwnerDep, session: SessionDep) -> ApiKeyCreated:
    """Create a key for an integration. It can read documents and ask questions."""
    key, secret = await workspaces.create_api_key(session, owner.workspace_id, body.name)
    return ApiKeyCreated(**ApiKeyOut.model_validate(key).model_dump(), key=secret)


@router.delete("/api-keys/{key_id}", status_code=HTTPStatus.NO_CONTENT)
async def revoke_api_key(key_id: uuid.UUID, owner: OwnerDep, session: SessionDep) -> None:
    """Stop a key from working. This takes effect at once and cannot be undone."""
    await workspaces.revoke_api_key(session, owner.workspace_id, key_id)
