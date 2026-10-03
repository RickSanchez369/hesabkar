"""Tiny helpers for HTMX requests (no dependency; htmx only sends plain headers)."""

from django.http import HttpResponse


def is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def htmx_target(request):
    return request.headers.get("HX-Target", "")


def hx_redirect(url):
    """Tell htmx to navigate the whole page (a full load shows the flash message)."""
    response = HttpResponse(status=204)
    response["HX-Redirect"] = url
    return response
