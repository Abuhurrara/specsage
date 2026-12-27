"""Request dependencies. This is the only place that decides who a caller is."""

import ipaddress
import uuid
from collections.abc import AsyncIterator
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import HTTPBearer
from fastapi_users import FastAPIUsers
from fastapi_users.authentication import AuthenticationBackend, CookieTransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_sessionmaker
from app.core.errors import AppError
from app.core.tokens import csrf_matches, hash_token
from app.models import Role, User, UserSession
from app.providers.base import Embedder, Generator, ProviderError
from app.providers.factory import get_embedder, get_generator
from app.services import workspaces
from app.services.access import Principal
from app.services.accounts import SessionStrategy, UserDatabase, UserManager
from app.services.answering import Answering, provider_app_error
from app.services.limits import RateLimiter

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# Signing in


async def get_user_manager(session: SessionDep) -> UserManager:
    return UserManager(UserDatabase(session))


def get_strategy(session: SessionDep, settings: SettingsDep) -> SessionStrategy:
    return SessionStrategy(session, settings)


def _cookie_transport(settings: Settings) -> CookieTransport:
    return CookieTransport(
        # The __Host- prefix makes browsers refuse the cookie unless it is secure and was set
        # by this exact host. It needs HTTPS, so local development uses a plain name.
        cookie_name="__Host-specsage_session" if settings.secure_cookies else "specsage_session",
        cookie_max_age=settings.session_days * 86400,
        cookie_secure=settings.secure_cookies,
        cookie_httponly=True,
        cookie_samesite="lax",
    )


auth_backend = AuthenticationBackend[User, uuid.UUID](
    name="session", transport=_cookie_transport(get_settings()), get_strategy=get_strategy
)
_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])
_user_and_token = _users.authenticator.current_user_token(optional=True, active=True)

UserManagerDep = Annotated[UserManager, Depends(get_user_manager)]
StrategyDep = Annotated[SessionStrategy, Depends(get_strategy)]
CookieDep = Annotated[tuple[User | None, str | None], Depends(_user_and_token)]


class SignedIn:
    def __init__(self, user: User, token: str) -> None:
        self.user = user
        self.token = token


def _signed_in(request: Request, cookie: tuple[User | None, str | None]) -> SignedIn:
    user, token = cookie
    if user is None or token is None:
        raise AppError("not_signed_in", "Please sign in.", HTTPStatus.UNAUTHORIZED)
    if request.method not in SAFE_METHODS and not csrf_matches(
        token, request.headers.get("x-csrf-token", "")
    ):
        raise AppError(
            "csrf_failed",
            "This request could not be verified. Reload the page and try again.",
            HTTPStatus.FORBIDDEN,
        )
    return SignedIn(user, token)


async def get_signed_in(request: Request, cookie: CookieDep) -> SignedIn:
    """A person with a valid session, whether or not they belong to a workspace."""
    return _signed_in(request, cookie)


SignedInDep = Annotated[SignedIn, Depends(get_signed_in)]


# Workspace access


async def get_principal(request: Request, session: SessionDep, cookie: CookieDep) -> Principal:
    authorization = request.headers.get("authorization")
    if authorization is not None:
        # An API key is never combined with a cookie, so it needs no CSRF check.
        scheme, _, secret = authorization.partition(" ")
        key = (
            await workspaces.find_api_key(session, secret.strip())
            if scheme.lower() == "bearer"
            else None
        )
        if key is None:
            raise AppError("invalid_api_key", "The API key is not valid.", HTTPStatus.UNAUTHORIZED)
        principal = Principal(workspace_id=key.workspace_id, api_key_id=key.id)
    else:
        caller = _signed_in(request, cookie)
        chosen = await session.scalar(
            select(UserSession.workspace_id).where(
                UserSession.token_hash == hash_token(caller.token)
            )
        )
        # Read memberships on every request, so that removing a member takes effect at once.
        memberships = await workspaces.list_memberships(session, caller.user.id)
        if not memberships:
            raise AppError(
                "no_workspace", "You do not belong to a workspace.", HTTPStatus.FORBIDDEN
            )
        workspace, role = next((m for m in memberships if m[0].id == chosen), memberships[0])
        principal = Principal(workspace_id=workspace.id, user_id=caller.user.id, role=role)
    # Give the connection back now: streaming an answer can take a while.
    await session.commit()
    return principal


async def get_member(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if principal.user_id is None:
        raise AppError("not_allowed", "API keys have read-only access.", HTTPStatus.FORBIDDEN)
    return principal


async def get_owner(principal: Annotated[Principal, Depends(get_member)]) -> Principal:
    if principal.role != Role.OWNER:
        raise AppError("not_allowed", "Only an owner can do this.", HTTPStatus.FORBIDDEN)
    return principal


# Describes API keys in the API documentation. get_principal does the checking.
_api_key = HTTPBearer(
    scheme_name="API key", description="Owners create keys under Settings.", auto_error=False
)


async def get_reader(
    principal: Annotated[Principal, Depends(get_principal)],
    _: Annotated[object, Security(_api_key)],
) -> Principal:
    return principal


ReaderDep = Annotated[Principal, Depends(get_reader)]  # members and API keys
MemberDep = Annotated[Principal, Depends(get_member)]  # signed-in members only
OwnerDep = Annotated[Principal, Depends(get_owner)]


# Limits


def get_rate_limiter() -> RateLimiter:
    return RateLimiter(get_sessionmaker())


def get_client_address(request: Request, settings: SettingsDep) -> str:
    """The caller's address for rate limits. X-Forwarded-For counts only behind known proxies."""
    address = request.client.host if request.client else "unknown"
    if settings.trusted_proxy_count:
        header = ",".join(request.headers.getlist("x-forwarded-for"))
        hops = [hop.strip() for hop in header.split(",") if hop.strip()]
        if len(hops) >= settings.trusted_proxy_count:
            # Entries further left were sent by the caller and can be made up.
            address = hops[-settings.trusted_proxy_count]
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return "unknown"
    # One IPv6 customer usually controls a whole /64 network.
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]
ClientAddressDep = Annotated[str, Depends(get_client_address)]


# AI


def embedder() -> Embedder:
    try:
        return get_embedder()
    except ProviderError as exc:
        raise provider_app_error(exc) from exc


def generator() -> Generator:
    try:
        return get_generator()
    except ProviderError as exc:
        raise provider_app_error(exc) from exc


def get_answering(
    settings: SettingsDep,
    embedder: Annotated[Embedder, Depends(embedder)],
    generator: Annotated[Generator, Depends(generator)],
) -> Answering:
    return Answering(get_sessionmaker(), embedder, generator, settings)


AnsweringDep = Annotated[Answering, Depends(get_answering)]
