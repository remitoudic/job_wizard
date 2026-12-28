"""Public registration must not set the role or return the password hash."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from app.api.deps import get_current_superuser, get_session
from app.core.security import verify_password
from app.main import app
from database_pkg.models.user import User


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine, tables=[User.__table__])
    with Session(engine) as session:
        app.dependency_overrides[get_session] = lambda: session
        yield session
        app.dependency_overrides.clear()


NEW_USER = {
    "email": "new@example.com",
    "password": "a-long-password",
    "first_name": "New",
}


@pytest.mark.parametrize("role", [{}, {"is_superuser": True}, {"is_superuser": False}])
def test_registration_never_creates_an_admin(session, role):
    response = TestClient(app).post("/api/auth/register", json={**NEW_USER, **role})
    assert response.status_code == 200
    assert response.json()["email"] == "new@example.com"
    assert response.json()["is_superuser"] is False
    user = session.exec(select(User)).one()
    assert user.is_superuser is False
    assert user.first_name == "New"
    assert verify_password("a-long-password", user.hashed_password)


def test_registration_does_not_return_the_password(session):
    response = TestClient(app).post("/api/auth/register", json=NEW_USER)
    assert not [key for key in response.json() if "password" in key]


def test_admin_can_still_create_an_admin(session):
    app.dependency_overrides[get_current_superuser] = lambda: User(is_superuser=True)
    response = TestClient(app).post(
        "/api/users/", json={**NEW_USER, "is_superuser": True}
    )
    assert response.status_code == 201
    assert session.exec(select(User)).one().is_superuser is True
