"""
Failed sign-in limiting.

After LOGIN_MAX_FAILURES_PER_EMAIL failed attempts for one account, or
LOGIN_MAX_FAILURES_PER_IP from one client address, further attempts are
refused for LOGIN_LOCKOUT_SECONDS (counted from the first failure in the
window). A successful sign-in clears both counters.

Counters live in Django's cache. The default local-memory cache is per
process: when the backend runs several worker processes, configure a shared
cache (e.g. Redis) so the limit holds across workers.
"""

from django.conf import settings
from django.core.cache import cache


def _limits():
    return (
        getattr(settings, "LOGIN_MAX_FAILURES_PER_EMAIL", 5),
        getattr(settings, "LOGIN_MAX_FAILURES_PER_IP", 20),
        getattr(settings, "LOGIN_LOCKOUT_SECONDS", 900),
    )


def _keys(email, ip):
    return f"login-fail:email:{(email or '').strip().lower()}", f"login-fail:ip:{ip or '-'}"


def is_locked(email, ip):
    per_email, per_ip, _ = _limits()
    email_key, ip_key = _keys(email, ip)
    return (bool(email) and cache.get(email_key, 0) >= per_email) or cache.get(ip_key, 0) >= per_ip


def record_failure(email, ip):
    _, _, window = _limits()
    for key in _keys(email, ip) if email else _keys(email, ip)[1:]:
        if not cache.add(key, 1, timeout=window):
            try:
                cache.incr(key)
            except ValueError:  # expired between add and incr
                cache.add(key, 1, timeout=window)


def clear(email, ip):
    cache.delete_many(list(_keys(email, ip)))


def lockout_minutes():
    return max(1, round(_limits()[2] / 60))


def is_account_locked(email):
    per_email, _per_ip, _window = _limits()
    return bool(email) and cache.get(_keys(email, None)[0], 0) >= per_email


def unlock_account(email):
    """Admin: let the account try again now (address locks expire on their own)."""
    cache.delete(_keys(email, None)[0])
