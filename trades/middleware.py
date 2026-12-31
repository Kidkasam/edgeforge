import json
import logging
import re
import threading
import time
import uuid

_request_ctx = threading.local()
_REQUEST_ID_RE = re.compile(r'^[A-Za-z0-9._-]{1,64}$')


def get_current_request_id() -> str:
    return getattr(_request_ctx, 'request_id', '-')


class RequestIdMiddleware:
    """Attach a correlation X-Request-ID header and expose it to structured loggers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = (request.META.get('HTTP_X_REQUEST_ID') or '').strip()
        request_id = incoming if _REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex
        request.request_id = request_id
        _request_ctx.request_id = request_id
        start = time.monotonic()
        try:
            response = self.get_response(request)
            response['X-Request-ID'] = request_id
            duration_ms = round((time.monotonic() - start) * 1000, 1)
            logging.getLogger('edgeforge.access').info(
                'request_completed',
                extra={
                    'request_id': request_id,
                    'method': request.method,
                    'path': request.path_info,
                    'status': response.status_code,
                    'duration_ms': duration_ms,
                },
            )
            return response
        finally:
            _request_ctx.request_id = '-'


class JsonLogFormatter(logging.Formatter):
    """Lightweight structured JSON log formatter for production observability."""

    def format(self, record):
        payload = {
            'timestamp': self.formatTime(record, '%Y-%m-%dT%H:%M:%S%z'),
            'level': record.levelname,
            'logger': record.name,
            'request_id': getattr(record, 'request_id', get_current_request_id()),
            'message': record.getMessage(),
        }
        for key in ('method', 'path', 'status', 'duration_ms'):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload['exception'] = self.formatException(record.exc_info)
        return json.dumps(payload)


class ApiDeprecationMiddleware:
    """Attach Deprecation and successor-version Link headers to unversioned /api/ endpoints."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path_info or ''
        if path.startswith('/api/') and not path.startswith('/api/v1/') and path != '/api/health/':
            response['Deprecation'] = 'true'
            response['Link'] = '</api/v1/>; rel="successor-version"'
        return response
