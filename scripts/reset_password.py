"""List coursedeck accounts or set a new password for one. Owner-run only.

There is no web reset. Run this where the app's `.env` is readable:

    uv run python scripts/reset_password.py --list
    uv run python scripts/reset_password.py --email learner@example.com

The new password is read twice from a hidden prompt and never from arguments, so it
stays out of shell history and process listings.
"""

import argparse
import getpass
import sys
from pathlib import Path

# Allow `uv run python scripts/reset_password.py` from the repository root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from modules import users
from sources.config import db


def print_accounts(db):
    accounts = users.list_accounts(db)
    for account in accounts:
        created = account.get("created_at")
        print(f"{account['email']}\t{created:%Y-%m-%d}" if created else account["email"])
    print(f"{len(accounts)} account(s)")


def reset_password(db, email, prompt=getpass.getpass):
    """Prompt for a new password and save it; returns a process exit code."""
    if users.get_by_email(db, email) is None:
        print(f"No account with email {email.strip().lower()}", file=sys.stderr)
        return 1
    password = prompt("New password: ")
    if len(password) < users.MIN_PASSWORD_LEN:
        print(
            f"Password must be at least {users.MIN_PASSWORD_LEN} characters.",
            file=sys.stderr,
        )
        return 1
    if prompt("Repeat new password: ") != password:
        print("Passwords do not match.", file=sys.stderr)
        return 1
    users.set_password(db, email, password)
    print(f"Password updated for {email.strip().lower()}")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", action="store_true", help="list account emails")
    group.add_argument("--email", help="account to set a new password for")
    args = parser.parse_args()
    if args.list:
        print_accounts(db)
        return 0
    return reset_password(db, args.email)


if __name__ == "__main__":
    sys.exit(main())
