from datetime import timedelta
import importlib.util
import os
from pathlib import Path
import sys
from csp.constants import SELF
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables (do not clobber explicit process env vars in CI/prod)
load_dotenv(dotenv_path=BASE_DIR / '.env', override=False)


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv('DEBUG', 'False').lower() in ('true', '1', 'yes')

# SECURITY WARNING: keep the secret key used in production secret!
_raw_secret = os.getenv('SECRET_KEY', '').strip()
if not DEBUG:
    if (
        not _raw_secret
        or len(_raw_secret) < 32
        or _raw_secret.startswith('django-insecure-')
        or _raw_secret == 'replace-with-50-plus-char-random-secret-key'
    ):
        raise ImproperlyConfigured(
            'SECRET_KEY environment variable must be set to a strong non-insecure value of at least 32 characters when DEBUG=False.'
        )
    SECRET_KEY = _raw_secret
else:
    SECRET_KEY = _raw_secret or 'local-dev-ephemeral-signing-key-not-for-prod'

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv('ALLOWED_HOSTS', 'edgeforge-ct0r.onrender.com,localhost,127.0.0.1').split(',')
    if h.strip()
]
if (DEBUG or 'test' in sys.argv) and 'testserver' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('testserver')


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'cloudinary_storage',
    'django.contrib.staticfiles',
    'cloudinary',
    'trades',
    'rest_framework',
    'rest_framework.authtoken',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'django_filters',
    'corsheaders',
    'csp',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',  # MUST be first
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # serve static files in production
    'csp.middleware.CSPMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'trades.middleware.RequestIdMiddleware',
    'trades.middleware.ApiDeprecationMiddleware',
]


REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.getenv('THROTTLE_ANON_RATE', '30/minute'),
        'user': os.getenv('THROTTLE_USER_RATE', '180/minute'),
        'auth_burst': '20/minute',
        'password_reset_request': '5/minute',
        'password_reset_confirm': '20/minute',
        'archive_sync': os.getenv('THROTTLE_ARCHIVE_SYNC_RATE', '5/minute'),
        'broker_webhook': os.getenv('THROTTLE_BROKER_WEBHOOK_RATE', '60/minute'),
        'stripe_webhook': os.getenv('THROTTLE_STRIPE_WEBHOOK_RATE', '60/minute'),
    },
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'COERCE_DECIMAL_TO_STRING': False,
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.getenv('JWT_ACCESS_MINUTES', '15'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.getenv('JWT_REFRESH_DAYS', '7'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

JWT_REFRESH_COOKIE_NAME = os.getenv('JWT_REFRESH_COOKIE_NAME', 'edgeforge_refresh')
JWT_REFRESH_COOKIE_HTTPONLY = True
JWT_REFRESH_COOKIE_SECURE = not DEBUG
JWT_REFRESH_COOKIE_SAMESITE = 'None' if not DEBUG else 'Lax'
JWT_REFRESH_COOKIE_PATH = '/api/v1/auth/'

SPECTACULAR_SETTINGS = {
    'TITLE': 'EdgeForge API',
    'DESCRIPTION': 'Institutional Trading Journal, Prop-Firm Risk Engine & Execution Analytics API.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'ENUM_NAME_OVERRIDES': {
        'SessionEnum': 'trades.models.Trade.SESSION_CHOICES',
        'LevelEnum': 'trades.models.EconomicEvent.IMPACT_CHOICES',
        'AlertSeverityEnum': 'trades.models.AlertNotification.SEVERITY_CHOICES',
    },
}


ROOT_URLCONF = 'edgeforge.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'edgeforge.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

_LOCAL_HOSTS = ('127.0.0.1', 'localhost', '::1')

def _is_local_host(url):
    """Return True if the URL's host is a localhost address."""
    if not url:
        return True
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.hostname in _LOCAL_HOSTS
    except Exception:
        return True

use_mysql = os.getenv('USE_MYSQL', 'False').lower() in ('true', '1', 'yes')
database_url = os.getenv('DATABASE_URL')

if database_url:
    # Honor explicitly configured DATABASE_URL (local or remote); apply SSL only for non-local hosts.
    is_tidb = 'tidbcloud' in database_url
    is_local_url = _is_local_host(database_url)
    DATABASES = {
        'default': dj_database_url.config(
            default=database_url,
            conn_max_age=int(os.getenv('CONN_MAX_AGE', 0)),
            ssl_require=False
        )
    }
    if is_local_url and 'OPTIONS' in DATABASES['default']:
        DATABASES['default']['OPTIONS'].pop('sslmode', None)

    if is_tidb:
        DATABASES['default'].setdefault('OPTIONS', {})
        DATABASES['default']['OPTIONS'].setdefault('init_command', "SET sql_mode='STRICT_TRANS_TABLES'")
        if os.path.exists('/etc/ssl/certs/ca-certificates.crt'):
            DATABASES['default']['OPTIONS']['ssl'] = {'ca': '/etc/ssl/certs/ca-certificates.crt'}
        else:
            DATABASES['default']['OPTIONS']['ssl'] = {}
elif use_mysql or (os.getenv('MYSQL_HOST') and not _is_local_host(os.getenv('MYSQL_HOST'))):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.getenv('MYSQL_DATABASE', 'edgeforge'),
            'USER': os.getenv('MYSQL_USER', 'root'),
            'PASSWORD': os.getenv('MYSQL_PASSWORD', ''),
            'HOST': os.getenv('MYSQL_HOST', '127.0.0.1'),
            'PORT': os.getenv('MYSQL_PORT', '3306'),
            'OPTIONS': {
                'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
else:
    # Fall back to SQLite
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

DATABASES['default']['CONN_HEALTH_CHECKS'] = False

if DEBUG and 'test' not in sys.argv and ('runserver' not in sys.argv or os.environ.get('RUN_MAIN') == 'true'):
    _active_db = DATABASES['default']
    sys.stderr.write(
        f"[EdgeForge DB] engine={_active_db.get('ENGINE')} "
        f"name={_active_db.get('NAME')} host={_active_db.get('HOST') or 'local'}\n"
    )


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# CORS & Origin Security Settings
_default_cors_origins = (
    'https://edgeforge-nu.vercel.app,http://localhost:5173,http://127.0.0.1:5173'
    if DEBUG
    else 'https://edgeforge-nu.vercel.app'
)
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv('CORS_ALLOWED_ORIGINS', _default_cors_origins).split(',')
    if origin.strip()
]
_default_cors_regexes = [
    r'^https://edgeforge-[a-z0-9-]+-kidkasams-projects\.vercel\.app$',
]
if DEBUG:
    _default_cors_regexes.extend([r'^http://localhost:\d+$', r'^http://127\.0\.0\.1:\d+$'])

_env_cors_regexes = [
    r.strip()
    for r in os.getenv('CORS_ALLOWED_ORIGIN_REGEXES', '').split(',')
    if r.strip()
]
CORS_ALLOWED_ORIGIN_REGEXES = _env_cors_regexes or _default_cors_regexes
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = list(CORS_ALLOWED_ORIGINS)
CORS_ALLOW_HEADERS = [
    'accept',
    'accept-encoding',
    'authorization',
    'content-type',
    'dnt',
    'origin',
    'user-agent',
    'x-csrftoken',
    'x-requested-with',
]

# Transport, Cookie & Content-Security-Policy Hardening
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1', 'yes')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

CONTENT_SECURITY_POLICY = {
    'DIRECTIVES': {
        'default-src': [SELF],
        'script-src': [SELF],
        'style-src': [SELF, "'unsafe-inline'"],
        'img-src': [SELF, 'data:', 'https://res.cloudinary.com'],
        'connect-src': [SELF, *CORS_ALLOWED_ORIGINS],
        'frame-ancestors': ["'none'"],
        'object-src': ["'none'"],
        'base-uri': [SELF],
    }
}

# Cloudinary credentials
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.getenv('CLOUDINARY_CLOUD_NAME'),
    'API_KEY': os.getenv('CLOUDINARY_API_KEY'),
    'API_SECRET': os.getenv('CLOUDINARY_API_SECRET'),
}

MEDIA_URL = '/media/'

EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True') == 'True'
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'EdgeForge <noreply@edgeforge.app>')
EMAIL_REPLY_TO = os.getenv('EMAIL_REPLY_TO', '').strip()
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', 10))

# Resend Transactional Email & Frontend URL
RESEND_API_KEY = os.getenv('RESEND_API_KEY', '')
RESEND_FROM_EMAIL = os.getenv('RESEND_FROM_EMAIL', 'EdgeForge <onboarding@resend.dev>')
FRONTEND_URL = os.getenv(
    'FRONTEND_URL',
    'http://localhost:5173' if DEBUG else 'https://edgeforge-nu.vercel.app',
).rstrip('/')

STORAGES = {
    "default": {
        "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Shared Redis cache when REDIS_URL is configured; safe LocMemCache fallback for local dev
_redis_url = os.getenv('REDIS_URL', '').strip()
if _redis_url:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': _redis_url,
            'TIMEOUT': int(os.getenv('CACHE_DEFAULT_TIMEOUT', '300')),
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'edgeforge-local-cache',
        }
    }

# Optional Structured JSON Logging
_log_format = os.getenv('LOG_FORMAT', 'text').lower()
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'trades.middleware.JsonLogFormatter',
        },
        'standard': {
            'format': '%(asctime)s %(levelname)s %(name)s %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json' if _log_format == 'json' else 'standard',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': os.getenv('LOG_LEVEL', 'INFO'),
    },
    'loggers': {
        'edgeforge.access': {
            'handlers': ['console'],
            'level': os.getenv('ACCESS_LOG_LEVEL', 'WARNING' if DEBUG else 'INFO'),
            'propagate': False,
        },
    },
}

# Env-gated Billing & Optional Sentry Observability
BILLING_ENABLED = os.getenv('BILLING_ENABLED', 'False').lower() in ('true', '1', 'yes')
STRIPE_WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')

# Market Data Providers & Local Parquet Archive for FX Replay Backtesting (strictly server-side)
TWELVE_DATA_API_KEY = os.getenv('TWELVE_DATA_API_KEY', '').strip()
TWELVE_DATA_BASE_URL = os.getenv('TWELVE_DATA_BASE_URL', 'https://api.twelvedata.com').rstrip('/')
BINANCE_BASE_URL = os.getenv('BINANCE_BASE_URL', 'https://api.binance.com').rstrip('/')
BINANCE_VISION_BASE_URL = os.getenv('BINANCE_VISION_BASE_URL', 'https://data.binance.vision').rstrip('/')
EXNESS_TICKS_BASE_URL = os.getenv('EXNESS_TICKS_BASE_URL', 'https://ticks.ex2archive.com').rstrip('/')
DUKASCOPY_DATAFEED_URL = os.getenv('DUKASCOPY_DATAFEED_URL', 'https://datafeed.dukascopy.com/datafeed').rstrip('/')
MARKET_ARCHIVE_DIR = os.getenv('MARKET_ARCHIVE_DIR', str(BASE_DIR / 'market_archive')).strip()
_sentry_dsn = os.getenv('SENTRY_DSN', '').strip()
if _sentry_dsn and importlib.util.find_spec('sentry_sdk') is not None:
    import sentry_sdk
    sentry_sdk.init(dsn=_sentry_dsn, traces_sample_rate=float(os.getenv('SENTRY_TRACES_RATE', '0.1')))
