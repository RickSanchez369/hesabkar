from django.contrib.messages import get_messages


def msgs(resp):
    """(level_tag, text) for every message queued during the request."""
    return [(m.level_tag, str(m)) for m in get_messages(resp.wsgi_request)]


def has_msg(resp, tag=None, contains=""):
    return any((tag is None or t == tag) and contains in text for t, text in msgs(resp))


def errors(resp):
    return [text for tag, text in msgs(resp) if tag == "error"]
