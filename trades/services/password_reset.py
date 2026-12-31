import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from typing import Optional
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from ..models import PasswordResetToken
from .email import send_password_reset_email

RESET_EXPIRY_MINUTES = 15
RESET_COOLDOWN_SECONDS = 60
MAX_OTP_ATTEMPTS = 5


class PasswordResetError(Exception):
    """Domain error for password reset verification failures."""


def _hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def resolve_frontend_base_url(origin_header: Optional[str] = None) -> str:
    """Resolve safe frontend URL from Origin header (only if in trusted CORS allowlist) or settings.FRONTEND_URL."""
    default_url = getattr(settings, 'FRONTEND_URL', 'https://edgeforge-nu.vercel.app').rstrip('/')
    if not origin_header:
        return default_url

    parsed = urlparse(origin_header.strip())
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return default_url

    candidate = f"{parsed.scheme}://{parsed.netloc}".rstrip('/')
    allowed_origins = {o.rstrip('/') for o in getattr(settings, 'CORS_ALLOWED_ORIGINS', [])}
    if candidate in allowed_origins:
        return candidate

    for pattern in getattr(settings, 'CORS_ALLOWED_ORIGIN_REGEXES', []):
        if re.fullmatch(pattern, candidate):
            return candidate

    return default_url


def request_password_reset(email: str, origin_header: Optional[str] = None) -> bool:
    """
    Create a hashed password-reset token + 6-digit OTP and send via Resend.
    Returns True if an email dispatch was attempted; callers should always
    return a generic 200 response to avoid account enumeration.
    """
    normalized_email = (email or '').strip()
    if not normalized_email:
        return False

    user = User.objects.filter(email__iexact=normalized_email).first()
    if user is None:
        return False

    now = timezone.now()
    cooldown_cutoff = now - timedelta(seconds=RESET_COOLDOWN_SECONDS)
    recent_active = PasswordResetToken.objects.filter(
        user=user,
        used=False,
        created_at__gte=cooldown_cutoff,
    ).exists()
    if recent_active:
        return False

    # Invalidate prior unused tokens before issuing a fresh one
    PasswordResetToken.objects.filter(user=user, used=False).update(used=True)

    raw_token = secrets.token_urlsafe(32)
    otp_code = f"{secrets.randbelow(1_000_000):06d}"

    PasswordResetToken.objects.create(
        user=user,
        token_hash=_hash_secret(raw_token),
        code_hash=_hash_secret(otp_code),
        expires_at=now + timedelta(minutes=RESET_EXPIRY_MINUTES),
    )

    frontend_base = resolve_frontend_base_url(origin_header)
    reset_url = f"{frontend_base}/reset-password?token={raw_token}"

    return send_password_reset_email(
        username=user.username,
        to_email=user.email,
        reset_url=reset_url,
        otp_code=otp_code,
        expires_minutes=RESET_EXPIRY_MINUTES,
    )


def verify_reset_credentials(
    *,
    token: Optional[str] = None,
    email: Optional[str] = None,
    code: Optional[str] = None,
) -> PasswordResetToken:
    """Verify either a URL reset token OR an (email, 6-digit OTP) pair atomically."""
    now = timezone.now()

    if token:
        token_hash = _hash_secret(token.strip())
        with transaction.atomic():
            record = PasswordResetToken.objects.select_for_update().select_related('user').filter(
                token_hash=token_hash,
                used=False,
            ).first()
            if record is None or record.expires_at <= now or record.attempts >= MAX_OTP_ATTEMPTS:
                raise PasswordResetError("This password reset link is invalid or has expired.")
            return record

    normalized_email = (email or '').strip()
    normalized_code = (code or '').strip()
    if not normalized_email or not normalized_code:
        raise PasswordResetError("Email and 6-digit security code are required.")

    user = User.objects.filter(email__iexact=normalized_email).first()
    if user is None:
        raise PasswordResetError("Invalid or expired security code.")

    error_msg: Optional[str] = None
    verified_record: Optional[PasswordResetToken] = None
    with transaction.atomic():
        record = PasswordResetToken.objects.select_for_update().select_related('user').filter(
            user=user,
            used=False,
            expires_at__gt=now,
        ).order_by('-created_at').first()

        if record is None:
            error_msg = "Invalid or expired security code."
        elif record.attempts >= MAX_OTP_ATTEMPTS:
            record.used = True
            record.save(update_fields=['used'])
            error_msg = "Too many failed attempts. Please request a new reset code."
        else:
            expected_hash = record.code_hash
            provided_hash = _hash_secret(normalized_code)
            if not hmac.compare_digest(expected_hash, provided_hash):
                record.attempts += 1
                if record.attempts >= MAX_OTP_ATTEMPTS:
                    record.used = True
                    record.save(update_fields=['attempts', 'used'])
                    error_msg = "Too many failed attempts. Please request a new reset code."
                else:
                    record.save(update_fields=['attempts'])
                    error_msg = "Invalid or expired security code."
            else:
                verified_record = record

    if error_msg is not None:
        raise PasswordResetError(error_msg)
    return verified_record


def confirm_password_reset(
    *,
    new_password: str,
    token: Optional[str] = None,
    email: Optional[str] = None,
    code: Optional[str] = None,
) -> User:
    """Validate new password, update user password, consume token, and revoke old auth tokens."""
    # Verify outside the outer transaction so failed OTP attempts always commit cleanly.
    record = verify_reset_credentials(token=token, email=email, code=code)
    user = record.user

    validate_password(new_password, user=user)

    with transaction.atomic():
        locked = PasswordResetToken.objects.select_for_update().filter(pk=record.pk, used=False).first()
        if locked is None or locked.expires_at <= timezone.now():
            raise PasswordResetError("This password reset link is invalid or has expired.")
        user.set_password(new_password)
        if not user.is_active:
            user.is_active = True
        user.save(update_fields=['password', 'is_active'])

        PasswordResetToken.objects.filter(user=user, used=False).update(used=True)
        # Invalidate all active JWT refresh tokens across all devices after password reset
        for outstanding in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=outstanding)
    return user
