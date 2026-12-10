import html
import logging
import requests
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


def send_transactional_email(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> bool:
    """
    Send a transactional email via Resend REST API when configured,
    falling back to Django's configured EMAIL_BACKEND (e.g., locmem in tests).
    """
    if not to_email:
        return False

    is_test_backend = getattr(settings, "EMAIL_BACKEND", "").endswith("locmem.EmailBackend")
    resend_key = getattr(settings, "RESEND_API_KEY", "") or ""
    from_email = getattr(settings, "RESEND_FROM_EMAIL", "EdgeForge <onboarding@resend.dev>")

    if resend_key and not is_test_backend:
        try:
            response = requests.post(
                RESEND_API_URL,
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": from_email,
                    "to": [to_email],
                    "subject": subject,
                    "html": html_body,
                    "text": text_body,
                },
                timeout=10,
            )
            if 200 <= response.status_code < 300:
                return True
            logger.warning(
                "Resend API returned non-2xx (%s): %s",
                response.status_code,
                response.text,
            )
            return False
        except Exception as exc:
            logger.exception("Resend delivery failed: %s", exc)
            return False

    try:
        send_mail(
            subject=subject,
            message=text_body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@edgeforge.com"),
            recipient_list=[to_email],
            html_message=html_body,
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning("Fallback email delivery failed: %s", exc)
        return False


def send_password_reset_email(
    *,
    username: str,
    to_email: str,
    reset_url: str,
    otp_code: str,
    expires_minutes: int = 15,
) -> bool:
    safe_user = html.escape(username or "Trader")
    safe_url = html.escape(reset_url, quote=True)
    safe_code = html.escape(otp_code)

    subject = "Reset your EdgeForge password"
    text_body = (
        f"Hello {username or 'Trader'},\n\n"
        f"We received a request to reset your EdgeForge password.\n\n"
        f"Your 6-digit security code: {otp_code}\n"
        f"Or reset directly via link: {reset_url}\n\n"
        f"This code and link expire in {expires_minutes} minutes.\n"
        f"If you did not request this, you can safely ignore this email."
    )

    html_body = f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background-color:#090a0f;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#e2e8f0;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:540px;background-color:#11131d;border:1px solid #26293d;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="padding:28px 32px 20px;border-bottom:1px solid #1e2235;">
              <div style="font-size:12px;font-weight:800;letter-spacing:0.12em;text-transform:uppercase;color:#818cf8;margin-bottom:6px;">EdgeForge Security</div>
              <h1 style="margin:0;font-size:22px;font-weight:800;color:#ffffff;letter-spacing:-0.02em;">Password Reset Request</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:28px 32px;">
              <p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:#cbd5e1;">
                Hello <strong>{safe_user}</strong>,
              </p>
              <p style="margin:0 0 22px;font-size:14px;line-height:1.6;color:#94a3b8;">
                Use the 6-digit verification code below or click the button to set a new password for your EdgeForge account. Both expire in <strong>{expires_minutes} minutes</strong>.
              </p>
              <div style="background:#090a0f;border:1px solid #2e334d;border-radius:12px;padding:18px;text-align:center;margin-bottom:24px;">
                <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;color:#64748b;margin-bottom:8px;">Security Code</div>
                <div style="font-family:'JetBrains Mono',monospace;font-size:30px;font-weight:800;letter-spacing:0.28em;color:#ffffff;">{safe_code}</div>
              </div>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td align="center">
                    <a href="{safe_url}" style="display:inline-block;padding:13px 28px;background:#6366f1;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;border-radius:10px;">
                      Reset Password
                    </a>
                  </td>
                </tr>
              </table>
              <p style="margin:24px 0 0;font-size:12px;line-height:1.5;color:#64748b;">
                If the button doesn't work, copy and paste this URL into your browser:<br />
                <a href="{safe_url}" style="color:#818cf8;word-break:break-all;">{safe_url}</a>
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:18px 32px;background:#0d0f17;border-top:1px solid #1e2235;font-size:12px;color:#64748b;">
              If you did not request a password reset, you can safely ignore this message. Your account remains secure.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    return send_transactional_email(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )


def send_welcome_email(*, username: str, to_email: str, verify_url: str) -> bool:
    safe_user = html.escape(username or "Trader")
    safe_url = html.escape(verify_url, quote=True)
    subject = "Welcome to EdgeForge"
    text_body = f"Welcome to EdgeForge, {username}! Verify your email here: {verify_url}"
    html_body = (
        f"<p>Welcome to EdgeForge, <strong>{safe_user}</strong>!</p>"
        f"<p>Your trading analytics account is ready. "
        f"<a href=\"{safe_url}\">Verify your email address</a>.</p>"
    )
    return send_transactional_email(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
