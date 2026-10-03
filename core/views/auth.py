from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 15 * 60


def _throttle_key(request, username):
    ip = request.META.get("REMOTE_ADDR", "")
    return f"login-fail:{ip}:{username.strip().lower()}"


def _safe_next(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    allowed = url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    return target if target and allowed else None


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        username = request.POST.get("username", "")
        password = request.POST.get("password", "")
        key = _throttle_key(request, username)

        if cache.get(key, 0) >= MAX_FAILED_LOGINS:
            messages.error(
                request, "تلاش‌های ناموفق بیش از حد مجاز بود؛ ۱۵ دقیقه بعد دوباره امتحان کنید."
            )
        else:
            user = authenticate(request, username=username, password=password)
            if user is not None:
                cache.delete(key)
                login(request, user)
                return redirect(_safe_next(request) or "home")
            cache.set(key, cache.get(key, 0) + 1, LOCKOUT_SECONDS)
            messages.error(request, "نام کاربری یا رمز عبور اشتباه است.")

    return render(request, "login.html", {"next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")
