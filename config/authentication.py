"""
Custom authentication classes.

This API is authenticated with bearer tokens (Authorization: Token <key>).
DRF's built-in SessionAuthentication also enforces CSRF on every request —
which breaks non-browser / token-based clients and raises spurious
"CSRF token missing" errors whenever the browser also holds an admin session.

For a token-first API this is the standard trade-off: the API never relies on
session cookies for its own auth, so session CSRF enforcement only ever causes
false positives here. Django admin (/admin/) keeps full CSRF protection.
"""
from rest_framework.authentication import SessionAuthentication


class CsrfExemptSessionAuthentication(SessionAuthentication):
    """SessionAuthentication that skips the CSRF enforcement step."""

    def enforce_csrf(self, request):
        return
