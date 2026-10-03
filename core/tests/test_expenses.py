import pytest
from django.urls import reverse

from core.models import Expense

from .conftest import jdate
from .helpers import errors, has_msg


def url():
    return reverse("expenses")


def add(client, acting_user, **over):
    data = {
        "add_expense": "1",
        "date": "1404/07/11",
        "user": acting_user.id,
        "amount": "150,000",
        "note": "خرید",
    }
    data.update(over)
    return client.post(url(), data)


@pytest.mark.django_db
class TestAddExpense:
    def test_add(self, auth_client, user):
        resp = add(auth_client, user)
        assert resp.status_code == 302 and has_msg(resp, "success")
        e = Expense.objects.get()
        assert (e.amount, e.user, e.note) == (150000, user, "خرید")
        assert str(e.date) == str(jdate(1404, 7, 11))

    def test_persian_digits(self, auth_client, user):
        add(auth_client, user, date="۱۴۰۴/۰۷/۱۱", amount="۱۵۰,۰۰۰")
        assert Expense.objects.get().amount == 150000

    def test_user_defaults_to_current(self, auth_client, user):
        data = {"add_expense": "1", "date": "1404/07/11", "amount": "5"}
        auth_client.post(url(), data)
        assert Expense.objects.get().user == user

    @pytest.mark.parametrize(
        "over",
        [
            {"amount": "0"},
            {"amount": "-1"},
            {"amount": "abc"},
            {"amount": ""},
            {"amount": "1.5"},
            {"date": ""},
            {"date": "x"},
            {"date": "1404/13/01"},
            {"user": "9999"},
            {"note": "x" * 201},
        ],
    )
    def test_invalid_rejected_cleanly(self, auth_client, user, over):
        resp = add(auth_client, user, **over)
        assert resp.status_code == 302 and errors(resp)
        assert Expense.objects.count() == 0

    def test_note_optional(self, auth_client, user):
        add(auth_client, user, note="")
        assert Expense.objects.get().note in ("", None)

    def test_missing_keys(self, auth_client):
        resp = auth_client.post(url(), {"add_expense": "1"})
        assert resp.status_code == 302 and errors(resp)


@pytest.mark.django_db
class TestExpenseFilter:
    @pytest.fixture(autouse=True)
    def rows(self, user):
        for d, amt in [((1404, 1, 1), 1), ((1404, 6, 15), 2), ((1404, 12, 29), 3)]:
            Expense.objects.create(date=jdate(*d), user=user, amount=amt)

    def amounts(self, client, **params):
        return sorted(e.amount for e in client.get(url(), params).context["expenses"])

    def test_no_filter(self, auth_client):
        assert self.amounts(auth_client) == [1, 2, 3]

    def test_range_inclusive(self, auth_client):
        assert self.amounts(auth_client, start_date="1404/06/15", end_date="1404/12/29") == [2, 3]

    def test_start_only(self, auth_client):
        assert self.amounts(auth_client, start_date="1404/06/01") == [2, 3]

    def test_end_only(self, auth_client):
        assert self.amounts(auth_client, end_date="1404/06/20") == [1, 2]

    def test_persian_digits(self, auth_client):
        assert self.amounts(auth_client, start_date="۱۴۰۴/۰۶/۰۱", end_date="۱۴۰۴/۰۶/۳۰") == [2]

    def test_invalid_filter_is_ignored_not_500(self, auth_client):
        assert self.amounts(auth_client, start_date="zzz", end_date="1404/01/01") in (
            [1, 2, 3],
            [1],
        )

    def test_swapped_range_is_corrected(self, auth_client):
        assert self.amounts(auth_client, start_date="1404/12/29", end_date="1404/06/15") == [2, 3]
