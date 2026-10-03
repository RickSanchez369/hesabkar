import pytest
from django.urls import reverse

from .conftest import PASSWORD

PROTECTED = [
    "home",
    "customers",
    "invoices",
    "inventory",
    "expenses",
    "financial",
    "financial_export",
    "user_report",
    "download_backup",
    "ajax_customer_search",
]


@pytest.mark.django_db
@pytest.mark.parametrize("name", PROTECTED)
def test_anonymous_is_redirected_to_login(client, name):
    url = reverse(name)
    resp = client.get(url)
    assert resp.status_code == 302
    assert resp.url.startswith(reverse("login"))
    assert "next=" in resp.url


@pytest.mark.django_db
def test_login_page_renders_for_anonymous(client):
    assert client.get(reverse("login")).status_code == 200


@pytest.mark.django_db
def test_login_success_redirects_home(client, user):
    resp = client.post(reverse("login"), {"username": "ali", "password": PASSWORD})
    assert resp.status_code == 302
    assert resp.url == reverse("home")


@pytest.mark.django_db
def test_login_wrong_password_shows_error_and_stays(client, user):
    resp = client.post(reverse("login"), {"username": "ali", "password": "bad"})
    assert resp.status_code == 200
    assert "نام کاربری یا رمز عبور اشتباه است" in resp.content.decode()


@pytest.mark.django_db
def test_login_missing_fields_does_not_crash(client):
    assert client.post(reverse("login"), {}).status_code == 200


@pytest.mark.django_db
def test_login_honours_safe_next(client, user):
    resp = client.post(
        reverse("login") + "?next=/customers/", {"username": "ali", "password": PASSWORD}
    )
    assert resp.url == "/customers/"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "evil", ["https://evil.example/", "//evil.example/x", "javascript:alert(1)"]
)
def test_login_rejects_open_redirect(client, user, evil):
    resp = client.post(
        reverse("login") + f"?next={evil}", {"username": "ali", "password": PASSWORD}
    )
    assert resp.status_code == 302
    assert resp.url == reverse("home")


@pytest.mark.django_db
def test_authenticated_user_skips_login_page(auth_client):
    resp = auth_client.get(reverse("login"))
    assert resp.status_code == 302 and resp.url == reverse("home")


@pytest.mark.django_db
def test_logout_requires_post(auth_client):
    # GET must not log the user out (cross-site forced logout).
    resp = auth_client.get(reverse("logout"))
    assert resp.status_code in (302, 405)
    assert auth_client.get(reverse("home")).status_code == 200


@pytest.mark.django_db
def test_logout_post_logs_out(auth_client):
    resp = auth_client.post(reverse("logout"))
    assert resp.status_code == 302 and resp.url == reverse("login")
    assert auth_client.get(reverse("home")).status_code == 302


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name", ["home", "customers", "invoices", "inventory", "expenses", "financial", "user_report"]
)
def test_pages_render_for_logged_in_user(auth_client, name):
    assert auth_client.get(reverse(name)).status_code == 200


@pytest.mark.django_db
def test_pages_render_with_data(auth_client, invoice):
    for name in ("home", "customers", "invoices", "inventory", "expenses", "user_report"):
        assert auth_client.get(reverse(name)).status_code == 200, name


@pytest.mark.django_db
def test_all_users_may_use_every_page(auth_client):
    """Product decision: few users, everyone sees everything (incl. backup)."""
    assert auth_client.get(reverse("download_backup")).status_code in (200, 404)
    assert auth_client.get(reverse("financial")).status_code == 200
