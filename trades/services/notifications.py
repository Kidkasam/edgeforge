import http.client
import ipaddress
import json
import logging
import socket
import ssl
from urllib.parse import urlparse

from ..models import AlertNotification, UserProfile

logger = logging.getLogger(__name__)


def _is_public_ip(raw_ip: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw_ip)
    except ValueError:
        return False
    # Reject IPv6-mapped IPv4 addresses outright (e.g. ::ffff:127.0.0.1)
    if getattr(ip, 'ipv4_mapped', None) is not None:
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def resolve_and_validate_webhook_url(url: str) -> tuple[str, int, str, str] | None:
    """Validate an outbound webhook URL and return `(hostname, port, path_and_query, pinned_ip)`."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    if parsed.scheme != 'https' or not parsed.hostname:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port not in (None, 443):
        return None

    try:
        resolved = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return None
    if not resolved:
        return None

    validated_ips: list[str] = []
    for info in resolved:
        raw_ip = info[4][0]
        if not _is_public_ip(raw_ip):
            return None
        validated_ips.append(raw_ip)

    target_path = parsed.path or '/'
    if parsed.query:
        target_path = f'{target_path}?{parsed.query}'
    return parsed.hostname, 443, target_path, validated_ips[0]


def _is_safe_webhook_url(url: str) -> bool:
    return resolve_and_validate_webhook_url(url) is not None


class _PinnedIPHTTPSConnection(http.client.HTTPSConnection):
    """Connect directly to a pre-validated IP while verifying TLS SNI/certificate against `server_hostname`."""

    def __init__(self, pinned_ip: str, server_hostname: str, port: int = 443, timeout: float = 4.0):
        super().__init__(host=server_hostname, port=port, timeout=timeout, context=ssl.create_default_context())
        self._pinned_ip = pinned_ip
        self._server_hostname = server_hostname

    def connect(self):
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout, self.source_address)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self._server_hostname)
        except Exception:
            sock.close()
            raise


def _dispatch_webhook(user, title: str, message: str, severity: str) -> None:
    profile = UserProfile.objects.filter(user=user).only('alert_webhook_url').first()
    webhook_url = (profile.alert_webhook_url or '').strip() if profile else ''
    target = resolve_and_validate_webhook_url(webhook_url)
    if target is None:
        return
    hostname, port, path, pinned_ip = target
    body = json.dumps({
        'text': f'[{severity}] {title}: {message}',
        'severity': severity,
        'title': title,
        'message': message,
    }).encode('utf-8')
    conn = _PinnedIPHTTPSConnection(pinned_ip=pinned_ip, server_hostname=hostname, port=port, timeout=4.0)
    try:
        conn.request(
            'POST',
            path,
            body=body,
            headers={
                'Host': hostname,
                'Content-Type': 'application/json',
                'Content-Length': str(len(body)),
            },
        )
        # Never follow redirects (http.client does not auto-redirect)
        resp = conn.getresponse()
        resp.read(1024)
        if 300 <= resp.status < 400:
            logger.warning('Alert webhook redirect rejected for user=%s status=%s', user.id, resp.status)
    except (OSError, http.client.HTTPException, ssl.SSLError, TimeoutError) as exc:
        logger.warning('Alert webhook delivery failed for user=%s: %s', user.id, exc)
    finally:
        conn.close()


def _create_once(user, severity: str, title: str, message: str, dedupe_key: str) -> None:
    if dedupe_key and AlertNotification.objects.filter(user=user, dedupe_key=dedupe_key).exists():
        return
    AlertNotification.objects.create(
        user=user,
        severity=severity,
        title=title,
        message=message,
        dedupe_key=dedupe_key,
    )
    _dispatch_webhook(user, title, message, severity)


def evaluate_and_emit_risk_alerts(user, risk_status: dict) -> None:
    acct_name = risk_status.get('account_name') or 'Account'
    ref_date = risk_status.get('reference_date') or ''

    if risk_status.get('is_daily_limit_breached'):
        _create_once(
            user,
            'CRITICAL',
            f'Daily loss limit breached ({acct_name})',
            f"Daily drawdown reached {risk_status.get('daily_loss_percent')}% on {ref_date}.",
            f'daily_breach:{acct_name}:{ref_date}',
        )
    elif (risk_status.get('daily_loss_percent') or 0) >= 70:
        _create_once(
            user,
            'CAUTION',
            f'Daily loss caution ({acct_name})',
            f"Daily loss buffer is {risk_status.get('daily_loss_percent')}% consumed on {ref_date}.",
            f'daily_caution:{acct_name}:{ref_date}',
        )

    if risk_status.get('is_max_drawdown_breached'):
        _create_once(
            user,
            'CRITICAL',
            f'Max drawdown breached ({acct_name})',
            f"Overall drawdown reached ${risk_status.get('max_drawdown')} against limit ${risk_status.get('max_drawdown_limit')}.",
            f'max_dd_breach:{acct_name}:{ref_date}',
        )
    elif (risk_status.get('max_drawdown_percent') or 0) >= 70:
        _create_once(
            user,
            'CAUTION',
            f'Max drawdown caution ({acct_name})',
            f"Overall drawdown buffer is {risk_status.get('max_drawdown_percent')}% consumed.",
            f'max_dd_caution:{acct_name}:{ref_date}',
        )

    if risk_status.get('is_consistency_breached'):
        _create_once(
            user,
            'CAUTION',
            f'Consistency rule alert ({acct_name})',
            f"Best day represents {risk_status.get('best_day_pct_of_profit')}% of total profit (limit {risk_status.get('consistency_target_pct')}%).",
            f'consistency:{acct_name}:{ref_date}',
        )

    if risk_status.get('is_lot_limit_breached'):
        _create_once(
            user,
            'CAUTION',
            f'Lot exposure limit exceeded ({acct_name})',
            f"Recorded lot size {risk_status.get('max_lot_used')} exceeds configured limit {risk_status.get('max_lot_size')}.",
            f'lot_limit:{acct_name}:{ref_date}',
        )

    if (risk_status.get('min_trading_days') or 0) > 0 and risk_status.get('min_trading_days_met'):
        _create_once(
            user,
            'INFO',
            f'Minimum trading days met ({acct_name})',
            f"Completed {risk_status.get('trading_days_count')} of {risk_status.get('min_trading_days')} required trading days.",
            f'min_days_met:{acct_name}',
        )

    if (risk_status.get('profit_target_progress') or 0) >= 100 and (risk_status.get('profit_target') or 0) > 0:
        _create_once(
            user,
            'INFO',
            f'Profit target achieved ({acct_name})',
            f"Equity reached ${risk_status.get('current_equity')} against target ${risk_status.get('profit_target')}.",
            f'target_hit:{acct_name}',
        )
