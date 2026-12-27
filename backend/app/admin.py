"""Administrator commands.

python -m app.admin reset-password sara@example.com
"""

import argparse
import asyncio
import getpass
import sys

from app.core.db import get_engine, get_sessionmaker
from app.core.errors import AppError
from app.services.accounts import UserDatabase, UserManager, set_password


async def reset_password(email: str, password: str) -> None:
    """Set a new password and sign the person out everywhere."""
    async with get_sessionmaker()() as session:
        database = UserDatabase(session)
        user = await database.get_by_email(email)
        if user is None:
            raise AppError("user_not_found", "No account has this email address.")
        await set_password(session, UserManager(database), user, password)
        await session.commit()
    await get_engine().dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("reset-password").add_argument("email")
    arguments = parser.parse_args()

    # Prompted for, so that the password never ends up in the shell history.
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Repeat it: "):
        sys.exit("The passwords do not match.")
    try:
        asyncio.run(reset_password(arguments.email, password))
    except AppError as exc:
        sys.exit(exc.message)
    print("Password changed. All sessions of this account were signed out.")


if __name__ == "__main__":
    main()
