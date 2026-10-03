from django.contrib import messages


def flash_form_errors(request, form):
    messages.error(request, form.error_text() or "اطلاعات واردشده معتبر نیست.")


def flash_rule_error(request, exc):
    """Show a BusinessRuleError / ValidationError raised by a service or model as a message."""
    texts = getattr(exc, "messages", None) or [str(exc)]
    messages.error(request, "؛ ".join(texts))
