import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Workspace

LOCAL_WORKSPACE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")


async def ensure_local_workspace(session: AsyncSession) -> None:
    await session.execute(
        insert(Workspace)
        .values(id=LOCAL_WORKSPACE_ID, name="Local workspace")
        .on_conflict_do_nothing()
    )
    await session.commit()
