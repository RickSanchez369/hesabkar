import jdatetime
import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_nav_marks_current_page(auth_client):
    ctx = auth_client.get(reverse("invoices")).context
    active = [item["key"] for item in ctx["nav_items"] if item["active"]]
    assert active == ["invoices"] and ctx["current_nav"] == "invoices"


@pytest.mark.django_db
def test_export_page_highlights_financial(auth_client):
    from core.context_processors import NAV_ALIASES

    assert NAV_ALIASES["financial_export"] == "financial"


@pytest.mark.django_db
def test_every_nav_url_resolves_and_renders(auth_client):
    ctx = auth_client.get(reverse("home")).context
    assert len(ctx["nav_items"]) == 7
    for item in ctx["nav_items"]:
        assert auth_client.get(item["url"]).status_code == 200


@pytest.mark.django_db
def test_shared_context_values(auth_client):
    ctx = auth_client.get(reverse("home")).context
    assert ctx["app_name"] == "حساب کارگاه"
    assert isinstance(ctx["jalali_today"], jdatetime.date)
