"""Provision a SentinelX account on the database configured for the API."""

import argparse
import asyncio
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.models.users import User


async def create_user(email: str, full_name: str, role: str, password: str) -> None:
    """Insert a new account without changing an existing account."""
    async with AsyncSessionLocal.begin() as session:
        session.add(
            User(
                email=email.strip().lower(),
                full_name=full_name.strip(),
                role=role,
                password_hash=hash_password(password),
                is_active=True,
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", choices=("viewer", "analyst", "admin"), default="viewer")
    args = parser.parse_args()
    email = args.email.strip().lower()
    name = args.name.strip()
    if not 3 <= len(email) <= 255 or email.count("@") != 1 or not all(email.split("@")):
        parser.error("Provide a valid email address.")
    if not 1 <= len(name) <= 255:
        parser.error("Provide a nonempty display name up to 255 characters.")

    password = getpass("New password: ")
    if not 12 <= len(password) <= 256:
        parser.error("Password must contain 12 to 256 characters.")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match.")

    async def provision() -> None:
        try:
            await create_user(email, name, args.role, password)
        finally:
            await engine.dispose()

    try:
        asyncio.run(provision())
    except IntegrityError:
        parser.exit(1, "Account could not be created. Check whether that email already exists.\n")
    print(f"Created {args.role} account for {email}.")


if __name__ == "__main__":
    main()
