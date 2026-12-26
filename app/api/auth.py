import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.entities import User, Tenant, PasswordResetToken
from app.schemas import (
    LoginIn,
    TokenOut,
    UserOut,
    ForgotPasswordIn,
    ResetPasswordIn,
)
from app.core.security import verify_password, create_access_token, hash_password
from app.core.config import settings
from app.deps import current_user
from app.services.notifications import send_email

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(
        select(User)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            User.email == data.email.lower(),
            Tenant.slug == data.tenant_slug,
            User.is_active.is_(True),
            Tenant.is_active.is_(True),
        )
    )
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return TokenOut(
        access_token=create_access_token(str(user.id), str(user.tenant_id))
    )


@router.get("/me", response_model=UserOut)
async def me(user=Depends(current_user)):
    return user


@router.post("/forgot-password")
async def forgot_password(
    data: ForgotPasswordIn,
    db: AsyncSession = Depends(get_db),
):
    generic_response = {
        "message": "If an account matches these details, a password reset email will be sent."
    }

    # Do not create unusable reset tokens when email is not configured.
    if not settings.SMTP_HOST or not settings.SMTP_FROM:
        return generic_response

    user = await db.scalar(
        select(User)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            User.email == data.email.lower(),
            Tenant.slug == data.tenant_slug.lower(),
            User.is_active.is_(True),
            Tenant.is_active.is_(True),
        )
    )

    if not user:
        return generic_response

    now = datetime.now(timezone.utc)

    previous_tokens = (
        await db.scalars(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
        )
    ).all()

    for previous in previous_tokens:
        previous.used_at = now

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    reset_record = PasswordResetToken(
        tenant_id=user.tenant_id,
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(minutes=30),
    )
    db.add(reset_record)
    await db.commit()

    reset_url = (
        f"{settings.FRONTEND_BASE_URL.rstrip('/')}"
        f"/reset-password?token={raw_token}"
    )

    email_body = (
        f"Hello {user.full_name},\n\n"
        "We received a request to reset your password.\n"
        "Use the link below to choose a new password. "
        "This link expires in 30 minutes and can only be used once.\n\n"
        f"{reset_url}\n\n"
        "If you did not request this change, you can ignore this email."
    )

    email_result = await send_email(
        user.email,
        "Reset your Smart Secretary AI password",
        email_body,
    )

    if not email_result.ok:
        reset_record.used_at = datetime.now(timezone.utc)
        await db.commit()
    return generic_response


@router.post("/reset-password")
async def reset_password(
    data: ResetPasswordIn,
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    token_hash = hashlib.sha256(data.token.encode("utf-8")).hexdigest()

    reset_record = await db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
    )

    if not reset_record:
        raise HTTPException(
            status_code=400,
            detail="This password reset link is invalid or has expired.",
        )

    user = await db.scalar(
        select(User).where(
            User.id == reset_record.user_id,
            User.tenant_id == reset_record.tenant_id,
            User.is_active.is_(True),
        )
    )

    if not user:
        raise HTTPException(
            status_code=400,
            detail="This password reset link is invalid or has expired.",
        )

    user.password_hash = hash_password(data.new_password)

    outstanding_tokens = (
        await db.scalars(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
        )
    ).all()

    for outstanding in outstanding_tokens:
        outstanding.used_at = now

    await db.commit()

    return {"message": "Your password has been reset successfully."}
