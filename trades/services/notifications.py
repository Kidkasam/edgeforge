import ipaddress
import logging
import socket
from urllib.parse import urlparse

import requests

from ..models import AlertNotification, UserProfile

logger = logging.getLogger(__name__)


def _is_safe_webhook_url(url: str) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.hostname:
        return False
    try:
        resolved = socket.getaddrinfo(parsed.hostname, None)
        for info in resolved:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local or ip.is_multicast:
                return False
    except (socket.gaierror, ValueError):
        return False
    return True


def _dispatch_webhook(user, title: str, message: str, severity: str) -> None:
    profile = UserProfile.objects.filter(user=user).only('alert_webhook_url').first()
    webhook_url = (profile.alert_webhook_url or '').strip() if profile else ''
    if not webhook_url or not _is_safe_webhook_url(webhook_url):
        return
    try:
        requests.post(
            webhook_url,
            json={'text': f'[{severity}] {title}: {message}', 'severity': severity, 'title': title, 'message': message},
            timeout=4,
        )
    except requests.RequestException as exc:
        logger.warning('Alert webhook delivery failed for user=%s: %s', user.id, exc)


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
