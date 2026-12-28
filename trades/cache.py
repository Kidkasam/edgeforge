from django.core.cache import cache


def get_user_analytics_cache_version(user_id: int) -> int:
    key = f"edgeforge:analytics_ver:{user_id}"
    version = cache.get(key)
    if version is None:
        cache.set(key, 1, timeout=None)
        return 1
    return int(version)


def bump_user_analytics_cache(user_id: int) -> int:
    key = f"edgeforge:analytics_ver:{user_id}"
    try:
        return int(cache.incr(key))
    except ValueError:
        current = int(cache.get(key) or 1) + 1
        cache.set(key, current, timeout=None)
        return current
