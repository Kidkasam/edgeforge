import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    """Idempotently provision the initial superuser from environment variables."""

    help = "Create an initial superuser from BOOTSTRAP_ADMIN_USER and BOOTSTRAP_ADMIN_PASSWORD."

    def add_arguments(self, parser):
        parser.add_argument(
            '--rotate-password',
            action='store_true',
            help='Update the superuser password when the account already exists.',
        )

    def handle(self, *args, **options):
        username = (os.environ.get('BOOTSTRAP_ADMIN_USER') or '').strip()
        password = os.environ.get('BOOTSTRAP_ADMIN_PASSWORD') or ''
        email = (os.environ.get('BOOTSTRAP_ADMIN_EMAIL') or '').strip()

        if not username or not password:
            raise CommandError(
                'BOOTSTRAP_ADMIN_USER and BOOTSTRAP_ADMIN_PASSWORD environment variables are required.'
            )

        User = get_user_model()
        existing = User.objects.filter(username=username).first()
        if existing is not None:
            if not options['rotate_password']:
                self.stdout.write(
                    self.style.NOTICE(f'Superuser "{username}" already exists; skipping.')
                )
                return
            try:
                validate_password(password, user=existing)
            except ValidationError as exc:
                raise CommandError(' '.join(exc.messages)) from exc
            existing.set_password(password)
            existing.is_superuser = True
            existing.is_staff = True
            existing.is_active = True
            existing.save(update_fields=['password', 'is_superuser', 'is_staff', 'is_active'])
            self.stdout.write(self.style.SUCCESS(f'Rotated password for superuser "{username}".'))
            return

        candidate = User(username=username, email=email)
        try:
            validate_password(password, user=candidate)
        except ValidationError as exc:
            raise CommandError(' '.join(exc.messages)) from exc

        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f'Created superuser "{username}".'))
