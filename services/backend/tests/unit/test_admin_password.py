"""Issue #53: no default admin password, and a seed step that installs nothing."""

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import verify_password
from database_pkg.admin_password import required_admin_password
from database_pkg.models.user import User

ROOT = Path(__file__).resolve().parents[4]
BACKEND_SCRIPTS = ROOT / "services" / "backend" / "scripts"
RESET_SCRIPT = ROOT / "scripts" / "reset-password.sh"
PASSWORD = 'it\'s a "quoted" $pass'


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, BACKEND_SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def engine(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/test.db"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    engine = create_engine(url)
    SQLModel.metadata.create_all(engine, tables=[User.__table__])
    return engine


def users(engine):
    with Session(engine) as session:
        return session.exec(select(User)).all()


@pytest.mark.parametrize("value", [None, "", "remitoudic", "x" * 11])
def test_missing_or_short_password_is_rejected(monkeypatch, value):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    if value is not None:
        monkeypatch.setenv("ADMIN_PASSWORD", value)
    with pytest.raises(ValueError, match="ADMIN_PASSWORD"):
        required_admin_password()


def test_seed_without_password_creates_no_user(engine):
    with pytest.raises(SystemExit) as error:
        load_script("seed_user").check_and_create()
    assert error.value.code == 1
    assert users(engine) == []


def test_seed_uses_admin_password(engine, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    load_script("seed_user").check_and_create()
    [user] = users(engine)
    assert user.is_superuser
    assert verify_password(PASSWORD, user.hashed_password)


def test_seed_keeps_existing_admin_without_password(engine):
    with Session(engine) as session:
        session.add(
            User(email="admin@example.com", hashed_password="old", is_superuser=True)
        )
        session.commit()
    load_script("seed_user").check_and_create()
    assert [u.hashed_password for u in users(engine)] == ["old"]


def test_reset_db_deletes_nothing_without_password(monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    module = load_script("reset_db")

    def no_session(*args):
        raise AssertionError("the database must not be touched")

    monkeypatch.setattr(module, "Session", no_session)
    with pytest.raises(SystemExit, match="Nothing was deleted"):
        module.reset_db()


@pytest.fixture
def run_reset(tmp_path):
    """Run reset-password.sh with a fake docker that records how it is called."""
    log = tmp_path / "docker.log"
    docker = tmp_path / "docker"
    docker.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "$1" = ps ]; then echo backend-id; exit 0; fi\n'
        f'printf "%s\\n" "$@" > "{log}"\n'
        f'printf "env:%s" "$NEW_PASSWORD" >> "{log}"\n'
    )
    docker.chmod(0o755)

    def run(*args, password=""):
        result = subprocess.run(
            ["bash", str(RESET_SCRIPT), *args],
            input=password,
            text=True,
            capture_output=True,
            env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        )
        return result, log.read_text() if log.exists() else ""

    return run


@pytest.mark.parametrize(
    "args, password",
    [
        ((), PASSWORD),
        (("a@example.com", "password-as-argument"), PASSWORD),
        (("a@example.com",), ""),
        (("a@example.com",), "too-short"),
    ],
)
def test_reset_password_rejects_bad_input(run_reset, args, password):
    result, log = run_reset(*args, password=password)
    assert result.returncode == 1
    assert log == ""


def test_reset_password_keeps_password_out_of_the_arguments(run_reset):
    result, log = run_reset("a@example.com", password=PASSWORD + "\n")
    assert result.returncode == 0, result.stderr
    arguments, environment = log.split("env:")
    assert PASSWORD not in arguments
    assert environment == PASSWORD


def test_deployment_seeds_without_uv_run():
    script = (ROOT / "scripts" / "deploy_production.sh").read_text()
    commands = [line for line in script.splitlines() if "seed_user.py" in line]
    assert commands
    for line in commands:
        assert "uv run" not in line
        assert "PYTHONPATH=/app" in line


def test_debug_page_is_gone():
    assert not (ROOT / "services/frontend/static/debug.html").exists()
