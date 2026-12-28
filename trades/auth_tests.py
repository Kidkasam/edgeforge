import os
import subprocess
import sys
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import EmailVerification


@override_settings(SECURE_SSL_REDIRECT=False)
class AuthSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@edgeforge.test',
            password='StrongTestPassword!9',
        )

    def test_login_issues_bearer_jwt_and_httponly_refresh_cookie(self):
        resp = self.client.post(
            '/api/v1/auth/login/',
            {'username': 'testuser', 'password': 'StrongTestPassword!9'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)
        self.assertNotIn('refresh', resp.data)
        self.assertNotIn('token', resp.data)

        cookie_name = settings.JWT_REFRESH_COOKIE_NAME
        self.assertIn(cookie_name, resp.cookies)
        self.assertTrue(resp.cookies[cookie_name]['httponly'])

    def test_protected_endpoint_requires_bearer_jwt_and_rejects_static_token(self):
        unauth = self.client.get('/api/v1/trades/')
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        static_token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {static_token.key}')
        rejected = self.client.get('/api/v1/trades/')
        self.assertEqual(rejected.status_code, status.HTTP_401_UNAUTHORIZED)

        login_resp = self.client.post(
            '/api/v1/auth/login/',
            {'username': 'testuser', 'password': 'StrongTestPassword!9'},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_resp.data['access']}")
        ok_resp = self.client.get('/api/v1/trades/')
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)

    def test_refresh_cookie_rotation_and_logout_blacklisting(self):
        login_resp = self.client.post(
            '/api/v1/auth/login/',
            {'username': 'testuser', 'password': 'StrongTestPassword!9'},
            format='json',
        )
        old_refresh = login_resp.cookies[settings.JWT_REFRESH_COOKIE_NAME].value

        refresh_resp = self.client.post('/api/v1/auth/refresh/')
        self.assertEqual(refresh_resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', refresh_resp.data)

        # Replay of rotated refresh token must fail because BLACKLIST_AFTER_ROTATION=True
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = old_refresh
        replay_resp = self.client.post('/api/v1/auth/refresh/')
        self.assertEqual(replay_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        # Valid refresh cookie revoked on logout
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = refresh_resp.cookies[settings.JWT_REFRESH_COOKIE_NAME].value
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh_resp.data['access']}")
        logout_resp = self.client.post('/api/v1/auth/logout/')
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        after_logout = self.client.post('/api/v1/auth/refresh/')
        self.assertEqual(after_logout.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_email_verification_requires_post_and_enforces_24h_ttl(self):
        ev = EmailVerification.objects.create(
            user=self.user,
            token='verify-tok-123',
            expires_at=timezone.now() + timedelta(hours=24),
        )
        get_resp = self.client.get(f'/api/v1/auth/verify-email/{ev.token}/')
        self.assertEqual(get_resp.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        ev.expires_at = timezone.now() - timedelta(minutes=1)
        ev.save(update_fields=['expires_at'])
        expired_resp = self.client.post(f'/api/v1/auth/verify-email/{ev.token}/')
        self.assertEqual(expired_resp.status_code, status.HTTP_400_BAD_REQUEST)

        ev.expires_at = timezone.now() + timedelta(hours=1)
        ev.save(update_fields=['expires_at'])
        ok_resp = self.client.post(f'/api/v1/auth/verify-email/{ev.token}/')
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
        ev.refresh_from_db()
        self.assertTrue(ev.verified)

    @override_settings(
        CORS_ALLOWED_ORIGINS=['https://edgeforge-nu.vercel.app'],
        CORS_ALLOWED_ORIGIN_REGEXES=[r'^https://edgeforge-[a-z0-9-]+-kidkasams-projects\.vercel\.app$'],
    )
    def test_cors_blocks_untrusted_vercel_subdomain_and_allows_scoped_origins(self):
        evil_resp = self.client.get('/api/health/', HTTP_ORIGIN='https://edgeforge-evil.vercel.app')
        self.assertNotIn('Access-Control-Allow-Origin', evil_resp)

        prod_resp = self.client.get('/api/health/', HTTP_ORIGIN='https://edgeforge-nu.vercel.app')
        self.assertEqual(prod_resp.get('Access-Control-Allow-Origin'), 'https://edgeforge-nu.vercel.app')
        self.assertEqual(prod_resp.get('Access-Control-Allow-Credentials'), 'true')

        preview_origin = 'https://edgeforge-pr42-kidkasams-projects.vercel.app'
        preview_resp = self.client.get('/api/health/', HTTP_ORIGIN=preview_origin)
        self.assertEqual(preview_resp.get('Access-Control-Allow-Origin'), preview_origin)

    def test_deprecation_headers_on_legacy_api_routes_only(self):
        legacy_resp = self.client.get('/api/trades/')
        self.assertEqual(legacy_resp.get('Deprecation'), 'true')
        self.assertIn('/api/v1/', legacy_resp.get('Link', ''))

        v1_resp = self.client.get('/api/v1/trades/')
        self.assertIsNone(v1_resp.get('Deprecation'))

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_http_redirects_to_https_when_ssl_redirect_enabled(self):
        resp = self.client.get('/api/health/')
        self.assertEqual(resp.status_code, status.HTTP_301_MOVED_PERMANENTLY)

    def test_production_fails_fast_without_secret_key(self):
        env = dict(os.environ)
        env['DEBUG'] = 'False'
        env['SECRET_KEY'] = ''
        proc = subprocess.run(
            [sys.executable, '-c', 'import edgeforge.settings'],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('SECRET_KEY', proc.stderr)
