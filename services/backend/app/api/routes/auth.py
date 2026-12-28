from datetime import timedelta
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordRequestForm
from app.api.deps import SessionDep
from app.core.security import create_access_token, ACCESS_TOKEN_EXPIRE_MINUTES
from app.core.config import settings
from app.api.validation.schemas import Token
from database_pkg.models.user import UserCreate, UserRead
from app.services.platform.user import user_service

router = APIRouter()


@router.post("/login", response_model=Token)
def login_for_access_token(
    session: SessionDep,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
) -> Token:
    user = user_service.authenticate(session, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect email or password",
        )

    # Update last login
    user_service.update_last_login(session, user)

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        subject=user.email, expires_delta=access_token_expires
    )

    # Set HttpOnly cookie for web clients
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        expires=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        samesite="lax",
        secure=settings.SECURE_COOKIES,
    )

    return Token(access_token=access_token, token_type="bearer")


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(
        "access_token", secure=settings.SECURE_COOKIES, httponly=True, samesite="lax"
    )
    return {"message": "Successfully logged out"}


@router.post("/register", response_model=UserRead)
def register_user(session: SessionDep, user_in: UserCreate):
    # Everyone can call this endpoint, so the role is never taken from the request
    user_in.is_superuser = False
    user = user_service.get_by_email(session, email=user_in.email)
    if user:
        raise HTTPException(
            status_code=400,
            detail="User with this email already exists",
        )
    user = user_service.create(session, user_in)
    return user
