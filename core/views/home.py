from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from core.models import Stone
from core.services.dashboard import build_dashboard


@login_required
def home_view(request):
    dashboard = build_dashboard()
    return render(
        request,
        "home.html",
        {
            "dashboard": dashboard,
            "latest_invoices": dashboard["recent_invoices"],
            "stones": Stone.objects.all(),
        },
    )
