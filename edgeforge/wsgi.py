"""WSGI config for edgeforge project."""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edgeforge.settings')

application = get_wsgi_application()

logger = logging.getLogger(__name__)

try:
    from edgeforge.boot_migrations import run_boot_migrations

    result = run_boot_migrations()
    if result.get('errors'):
        logger.error("WSGI boot migrations completed with errors: %s", result)
    else:
        logger.info("WSGI boot migrations completed cleanly: repair=%s", result.get('repair_action'))
except Exception as exc:
    logger.exception("Auto-migration failed during WSGI startup: %s", exc)
