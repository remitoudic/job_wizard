# Issue #53: Hardcoded default admin password, and a seed step that breaks the backend

### 1. Problem

Three Python scripts, `reset-password.sh` and a debug page contained the same default admin password. The repository is public, so the password was known to everybody.

The deployment ran the seed script with `uv run`, which upgrades packages inside the running backend. AI endpoints then answered 502 until the next restart.

### 2. Solution proposed

- No script or page contains a default password.
- Creating an admin needs `ADMIN_PASSWORD` with at least 12 characters. Without it, the scripts stop with an error. `reset_db.py` checks this before it deletes anything.
- Seeding still works without `ADMIN_PASSWORD` when the admin already exists.
- `reset-password.sh` needs an email, asks for the password without showing it, and fails for an unknown user. The password does not appear in the process list.
- `static/debug.html` is removed.
- The seed step runs the Python of the image and installs nothing.

**Pass:** the checks below. **Fail:** an admin can be created without choosing a password, or the seed step changes installed packages.

### 3. Implementation plan

1. `database_pkg/admin_password.py`: one check, used by `seed_user.py`, `reset_db.py` and `database_pkg/main.py`.
2. `reset-password.sh`: password from a prompt or stdin, passed on as an environment variable.
3. `deploy_production.sh`: `python` with `PYTHONPATH=/app` instead of `uv run python`.
4. Remove `debug.html`, update the docs.

Passwords already stored in a database are not changed. An installation that was set up with the old default needs a new password through `reset-password.sh`.

### 4. Testing strategy

#### Manual testing

1. Run the seed command of the deployment in a container built from the image, with an empty database and no `ADMIN_PASSWORD`. Pass: an error and no user. Fail: a user is created.
2. Repeat it with `ADMIN_PASSWORD`. Pass: the admin is created and the installed packages are the same as before. Fail: packages changed.
3. Run `reset-password.sh` for this user with a password that contains quotes. Pass: only the new password is accepted. Fail: a Python error, or the old password still works.

#### Unit tests

`tests/unit/test_admin_password.py`: the password check, seeding, reset without deletion, the shell script and the deployment command.

#### Integration tests

Not applicable: no API change.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite.
