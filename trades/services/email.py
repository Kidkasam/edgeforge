import html
import logging
import requests
from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


def _render_edgeforge_email(
    *,
    kicker: str,
    title: str,
    username: str,
    intro_html: str,
    cta_label: str,
    cta_url: str,
    footer_text: str,
    code_label: str = "",
    code_value: str = "",
) -> str:
    safe_kicker = html.escape(kicker)
    safe_title = html.escape(title)
    safe_user = html.escape(username or "Trader")
    safe_cta_label = html.escape(cta_label)
    safe_url = html.escape(cta_url, quote=True)
    safe_footer = html.escape(footer_text)

    code_block = ""
    if code_value:
        safe_code_label = html.escape(code_label or "Security Code")
        safe_code = html.escape(code_value)
        code_block = f"""
              <div style="background:#090a0f;border:1px solid #2e334d;border-radius:12px;padding:18px;text-align:center;margin-bottom:24px;">
                <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;color:#64748b;margin-bottom:8px;">{safe_code_label}</div>
                <div style="font-family:'JetBrains Mono',monospace;font-size:30px;font-weight:800;letter-spacing:0.28em;color:#ffffff;">{safe_code}</div>
              </div>"""

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background-color:#090a0f;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#e2e8f0;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:540px;background-color:#11131d;border:1px solid #26293d;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="padding:28px 32px 20px;border-bottom:1px solid #1e2235;">
              <div style="font-size:12px;font-weight:800;letter-spacing:0.12em;text-transform:uppercase;color:#818cf8;margin-bottom:6px;">{safe_kicker}</div>
              <h1 style="margin:0;font-size:22px;font-weight:800;color:#ffffff;letter-spacing:-0.02em;">{safe_title}</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:28px 32px;">
              <p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:#cbd5e1;">
                Hello <strong>{safe_user}</strong>,
              </p>
              <p style="margin:0 0 22px;font-size:14px;line-height:1.6;color:#94a3b8;">
                {intro_html}
              </p>{code_block}
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td align="center">
                    <a href="{safe_url}" style="display:inline-block;padding:13px 28px;background:#6366f1;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;border-radius:10px;">
                      {safe_cta_label}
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
              {safe_footer}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _send_via_resend(
    *,
    resend_key: str,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    reply_to: str = "",
) -> bool:
    payload = {
        "from": from_email,
        "to": [to_email],
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }
    if reply_to:
        payload["reply_to"] = reply_to

    try:
        response = requests.post(
            RESEND_API_URL,
            headers={
                "Authorization": f"Bearer {resend_key}",
                "Content-Type": "application/json",
            },
            json=payload,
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


def _send_via_django_backend(
    *,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    reply_to: str = "",
) -> bool:
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=from_email,
            to=[to_email],
            reply_to=[reply_to] if reply_to else None,
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        return True
    except Exception as exc:
        logger.warning("SMTP/backend email delivery failed: %s", exc)
        return False


def send_transactional_email(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> bool:
    """
    Send a transactional email via Resend HTTPS API (port 443, Render Free compatible)
    when configured, automatically falling back to Django's EMAIL_BACKEND (SMTP / locmem)
    if Resend fails or is unset.
    """
    if not to_email:
        return False

    backend = getattr(settings, "EMAIL_BACKEND", "") or ""
    is_test_backend = backend.endswith("locmem.EmailBackend")
    resend_key = (getattr(settings, "RESEND_API_KEY", "") or "").strip()
    resend_from = getattr(settings, "RESEND_FROM_EMAIL", "EdgeForge <onboarding@resend.dev>")
    smtp_from = getattr(settings, "DEFAULT_FROM_EMAIL", "EdgeForge <noreply@edgeforge.app>")
    reply_to = (getattr(settings, "EMAIL_REPLY_TO", "") or "").strip()
    has_smtp_creds = bool(getattr(settings, "EMAIL_HOST_USER", "") and getattr(settings, "EMAIL_HOST_PASSWORD", ""))

    if resend_key and not is_test_backend:
        if _send_via_resend(
            resend_key=resend_key,
            from_email=resend_from,
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            reply_to=reply_to,
        ):
            return True
        if not has_smtp_creds and backend.endswith("smtp.EmailBackend"):
            return False
        logger.info("Falling back to Django EMAIL_BACKEND after Resend delivery failure.")

    return _send_via_django_backend(
        from_email=smtp_from,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        reply_to=reply_to,
    )


def send_password_reset_email(
    *,
    username: str,
    to_email: str,
    reset_url: str,
    otp_code: str,
    expires_minutes: int = 15,
) -> bool:
    subject = "Reset your EdgeForge password"
    text_body = (
        f"Hello {username or 'Trader'},\n\n"
        f"We received a request to reset your EdgeForge password.\n\n"
        f"Your 6-digit security code: {otp_code}\n"
        f"Or reset directly via link: {reset_url}\n\n"
        f"This code and link expire in {expires_minutes} minutes.\n"
        f"If you did not request this, you can safely ignore this email."
    )
    html_body = _render_edgeforge_email(
        kicker="EdgeForge Security",
        title="Password Reset Request",
        username=username,
        intro_html=(
            "Use the 6-digit verification code below or click the button to set a new password "
            f"for your EdgeForge account. Both expire in <strong>{expires_minutes} minutes</strong>."
        ),
        code_label="Security Code",
        code_value=otp_code,
        cta_label="Reset Password",
        cta_url=reset_url,
        footer_text="If you did not request a password reset, you can safely ignore this message. Your account remains secure.",
    )
    return send_transactional_email(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )


def send_welcome_email(*, username: str, to_email: str, verify_url: str) -> bool:
    subject = "Verify your EdgeForge account"
    text_body = (
        f"Hello {username or 'Trader'},\n\n"
        f"Welcome to EdgeForge. Your trading journal and risk analytics workspace is ready.\n\n"
        f"Verify your email address: {verify_url}\n\n"
        f"If you did not create this account, you can safely ignore this email."
    )
    html_body = _render_edgeforge_email(
        kicker="EdgeForge",
        title="Verify Your Email",
        username=username,
        intro_html=(
            "Welcome to EdgeForge. Confirm your email address below to finish activating your "
            "trading journal and risk analytics account."
        ),
        cta_label="Verify Email",
        cta_url=verify_url,
        footer_text="If you did not create an EdgeForge account, you can safely ignore this message.",
    )
    return send_transactional_email(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
