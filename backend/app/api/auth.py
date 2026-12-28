import logging
from http import HTTPStatus

from fastapi import APIRouter, Response

from app.api.deps import (
    ClientAddressDep,
    RateLimiterDep,
    SessionDep,
    SettingsDep,
    SignedInDep,
    StrategyDep,
    UserManagerDep,
    auth_backend,
)
from app.core.tokens import hash_token
from app.schemas.accounts import LoginRequest, PasswordChange, RegisterRequest
from app.services import accounts
from app.services.limits import HOUR, MINUTE

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


@router.post("/register", status_code=HTTPStatus.NO_CONTENT)
async def register(
    body: RegisterRequest,
    session: SessionDep,
    settings: SettingsDep,
    manager: UserManagerDep,
    strategy: StrategyDep,
    limiter: RateLimiterDep,
    address: ClientAddressDep,
) -> Response:
    """Create an account and sign in. The session is set as an httpOnly cookie."""
    await limiter.check((f"register:{address}", settings.signups_per_hour, HOUR))
    user = await accounts.register(
        session,
        manager,
        settings,
        email=body.email,
        password=body.password,
        workspace_name=body.workspace_name,
        invitation_token=body.invitation_token,
    )
    logger.info("account_created", extra={"user_id": str(user.id)})
    return await auth_backend.login(strategy, user)


@router.post("/login", status_code=HTTPStatus.NO_CONTENT)
async def login(
    body: LoginRequest,
    manager: UserManagerDep,
    strategy: StrategyDep,
    limiter: RateLimiterDep,
    address: ClientAddressDep,
) -> Response:
    """Sign in. Then call `GET /me` for the CSRF token."""
    account = hash_token(body.email.strip().lower())  # keeps email addresses out of the counters
    await limiter.check(
        # The strict limit includes the address, so a stranger cannot lock someone out easily.
        (f"login:{address}:{account}", 5, 5 * MINUTE),
        (f"login:{address}", 30, 5 * MINUTE),
        (f"login-account:{account}", 50, HOUR),
    )
    user = await accounts.check_credentials(manager, body.email.strip(), body.password)
    logger.info("signed_in", extra={"user_id": str(user.id)})
    return await auth_backend.login(strategy, user)


@router.post("/logout", status_code=HTTPStatus.NO_CONTENT)
async def logout(caller: SignedInDep, strategy: StrategyDep) -> Response:
    return await auth_backend.logout(strategy, caller.user, caller.token)


@router.post("/password", status_code=HTTPStatus.NO_CONTENT)
async def change_password(
    body: PasswordChange,
    caller: SignedInDep,
    session: SessionDep,
    manager: UserManagerDep,
    strategy: StrategyDep,
    limiter: RateLimiterDep,
) -> Response:
    """Change the password. Every other session is signed out."""
    await limiter.check((f"password:{caller.user.id}", 5, 5 * MINUTE))
    user = await accounts.check_credentials(manager, caller.user.email, body.current_password)
    await accounts.set_password(session, manager, user, body.new_password)
    logger.info("password_changed", extra={"user_id": str(user.id)})
    return await auth_backend.login(strategy, user)
