from django.conf import settings
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .cache import bump_user_analytics_cache
from .models import Strategy, Trade, TradeImage, TradingAccount
from .services.trade_service import ensure_user_defaults


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def provision_defaults_for_new_user(sender, instance, created, **kwargs):
    if created:
        ensure_user_defaults(instance)


@receiver(pre_save, sender=Trade)
def cleanup_replaced_trade_screenshot(sender, instance, **kwargs):
    if not instance.pk:
        return
    old = Trade.objects.filter(pk=instance.pk).only('screenshot').first()
    if old and old.screenshot and old.screenshot.name != getattr(instance.screenshot, 'name', None):
        old.screenshot.delete(save=False)


@receiver(post_delete, sender=Trade)
def cleanup_deleted_trade_screenshot(sender, instance, **kwargs):
    if instance.screenshot:
        instance.screenshot.delete(save=False)
    bump_user_analytics_cache(instance.user_id)


@receiver(post_delete, sender=TradeImage)
def cleanup_deleted_trade_gallery_image(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)


@receiver(pre_save, sender=Strategy)
def cleanup_replaced_strategy_ref(sender, instance, **kwargs):
    if not instance.pk:
        return
    old = Strategy.objects.filter(pk=instance.pk).only('reference_image').first()
    if old and old.reference_image and old.reference_image.name != getattr(instance.reference_image, 'name', None):
        old.reference_image.delete(save=False)


@receiver(post_delete, sender=Strategy)
def cleanup_deleted_strategy_ref(sender, instance, **kwargs):
    if instance.reference_image:
        instance.reference_image.delete(save=False)


@receiver(post_save, sender=Trade)
def invalidate_analytics_on_trade_save(sender, instance, **kwargs):
    bump_user_analytics_cache(instance.user_id)


@receiver(post_save, sender=TradingAccount)
def invalidate_analytics_on_account_save(sender, instance, **kwargs):
    bump_user_analytics_cache(instance.user_id)


@receiver(post_delete, sender=TradingAccount)
def invalidate_analytics_on_account_delete(sender, instance, **kwargs):
    bump_user_analytics_cache(instance.user_id)
