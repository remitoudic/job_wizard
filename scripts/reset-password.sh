#!/usr/bin/env bash
# Reset the password of a Job Wizard user.
#   ./scripts/reset-password.sh EMAIL
# The new password is asked for, or read from stdin when there is no terminal.

set -euo pipefail

EMAIL="${1:-}"
if [ -z "$EMAIL" ] || [ $# -gt 1 ]; then
    echo "Usage: $0 EMAIL   (the script asks for the new password)" >&2
    exit 1
fi

if [ -t 0 ]; then
    read -r -s -p "New password for $EMAIL: " NEW_PASSWORD; echo
    read -r -s -p "Repeat the password: " REPEATED; echo
    if [ "$NEW_PASSWORD" != "$REPEATED" ]; then
        echo "❌ Error: The passwords are different." >&2
        exit 1
    fi
else
    IFS= read -r NEW_PASSWORD || true
fi

if [ "${#NEW_PASSWORD}" -lt 12 ]; then
    echo "❌ Error: The password needs at least 12 characters." >&2
    exit 1
fi

BACKEND_CONTAINER=$(docker ps -q -f name=jobwizard_backend | head -n 1)

if [ -z "$BACKEND_CONTAINER" ]; then
    BACKEND_CONTAINER=$(docker ps -q -f name=jobwizard-backend | head -n 1)
fi

if [ -z "$BACKEND_CONTAINER" ]; then
    echo "❌ Error: Backend container is not running!" >&2
    exit 1
fi

echo "🔐 Resetting password for $EMAIL..."

# Only the variable names are passed, so the password is not in the process list.
export EMAIL NEW_PASSWORD
docker exec -e EMAIL -e NEW_PASSWORD "$BACKEND_CONTAINER" python -c "
import os
import sys
from sqlmodel import Session, select
from database_pkg import engine
from database_pkg.models.user import User
from app.core.security import get_password_hash

email = os.environ['EMAIL']
with Session(engine) as session:
    user = session.exec(select(User).where(User.email == email)).first()
    if not user:
        sys.exit(f'❌ User {email} not found')
    user.hashed_password = get_password_hash(os.environ['NEW_PASSWORD'])
    session.add(user)
    session.commit()
    print(f'✅ Password successfully updated for {email}')
"
