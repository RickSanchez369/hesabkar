import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse

ROOT = Path(__file__).resolve().parents[2]


def run_settings(env_overrides, expr="print(settings.SECRET_KEY, settings.DEBUG)"):
    """Import workshop.settings in a clean subprocess so env handling is really exercised."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"SECRET_KEY", "DEBUG", "HTTPS", "ALLOWED_HOSTS", "DJANGO_SETTINGS_MODULE"}
    }
    env.update(env_overrides)
    code = f"import workshop.settings as settings\n{expr}"
    return subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True
    )


class TestSettings:
    def test_missing_secret_key_fails_when_debug_off(self):
        r = run_settings({"SECRET_KEY": "", "DEBUG": "False"})
        assert r.returncode != 0
        assert "SECRET_KEY" in r.stderr

    def test_missing_secret_key_allowed_in_debug(self):
        r = run_settings({"SECRET_KEY": "", "DEBUG": "True"})
        assert r.returncode == 0

    def test_debug_defaults_to_off(self):
        r = run_settings({"SECRET_KEY": "abc"}, "print(settings.DEBUG)")
        assert r.stdout.strip() == "False"

    def test_https_flag_enables_secure_cookies(self):
        r = run_settings(
            {"SECRET_KEY": "abc", "HTTPS": "True"},
            "print(settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, "
            "settings.SECURE_SSL_REDIRECT, settings.SECURE_HSTS_SECONDS > 0)",
        )
        assert r.stdout.split() == ["True"] * 4

    def test_http_by_default_keeps_cookies_usable(self):
        r = run_settings(
            {"SECRET_KEY": "abc"}, "print(getattr(settings, 'SESSION_COOKIE_SECURE', False))"
        )
        assert r.stdout.strip() == "False"

    def test_allowed_hosts_default_and_override(self):
        r = run_settings({"SECRET_KEY": "abc"}, "print(settings.ALLOWED_HOSTS)")
        assert "hesab-kargah.ir" in r.stdout
        r = run_settings(
            {"SECRET_KEY": "abc", "ALLOWED_HOSTS": "a.com, b.com"}, "print(settings.ALLOWED_HOSTS)"
        )
        assert "['a.com', 'b.com']" in r.stdout

    def test_no_secret_or_fallback_key_in_source(self):
        src = (ROOT / "workshop" / "settings.py").read_text(encoding="utf-8")
        assert "django-insecure-fallback-key-for-dev" not in src
        assert "your_db_password" not in src


@pytest.mark.django_db
class TestCsrf:
    def test_post_without_token_is_rejected(self, user):
        c = Client(enforce_csrf_checks=True)
        c.force_login(user)
        assert c.post(reverse("customers"), {"add_customer": "1", "name": "x"}).status_code == 403

    def test_login_post_without_token_is_rejected(self, user):
        c = Client(enforce_csrf_checks=True)
        assert c.post(reverse("login"), {"username": "ali", "password": "x"}).status_code == 403

    def test_logout_post_without_token_is_rejected(self, user):
        c = Client(enforce_csrf_checks=True)
        c.force_login(user)
        assert c.post(reverse("logout")).status_code == 403


@pytest.mark.django_db
class TestBackup:
    def test_downloads_consistent_sqlite_file(self, auth_client, customer):
        resp = auth_client.get(reverse("download_backup"))
        assert resp.status_code == 200
        cd = resp["Content-Disposition"]
        assert cd.startswith("attachment;") and ".sqlite3" in cd
        data = b"".join(resp.streaming_content) if resp.streaming else resp.content
        assert data.startswith(b"SQLite format 3\x00")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "b.sqlite3"
            path.write_bytes(data)
            con = sqlite3.connect(path)
            try:
                assert con.execute("select count(*) from core_customer").fetchone()[0] == 1
                assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
            finally:
                con.close()

    def test_filename_contains_date_and_is_ascii(self, auth_client):
        cd = auth_client.get(reverse("download_backup"))["Content-Disposition"]
        cd.encode("ascii")
        assert "backup-" in cd

    def test_anonymous_cannot_download(self, client):
        assert client.get(reverse("download_backup")).status_code == 302


@pytest.mark.django_db
class TestMisc:
    def test_ajax_customer_search(self, auth_client, customer):
        r = auth_client.get(reverse("ajax_customer_search"), {"term": "نمونه"})
        assert r.json() == {
            "results": [
                {"id": customer.id, "text": "مشتری نمونه", "phone": "09120000000", "debt": 0}
            ]
        }

    def test_ajax_customer_search_limits_results(self, auth_client):
        from core.models import Customer

        Customer.objects.bulk_create([Customer(name=f"c{i}", phone="1") for i in range(40)])
        assert (
            len(auth_client.get(reverse("ajax_customer_search"), {"term": "c"}).json()["results"])
            == 15
        )

    def test_security_headers(self, auth_client):
        r = auth_client.get(reverse("home"))
        assert r["X-Frame-Options"] == "DENY"
        assert r["X-Content-Type-Options"] == "nosniff"
