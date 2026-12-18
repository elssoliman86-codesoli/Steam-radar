"""Telegram delivery (stdlib only)."""
import json
import urllib.error
import urllib.parse
import urllib.request

from .steam import SourceError, _ssl_context


def send_telegram(token, chat_id, text):
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendMessage" % token,
        data=urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode())
    try:
        with urllib.request.urlopen(req, timeout=20, context=_ssl_context()) as r:
            if not json.loads(r.read()).get("ok"):
                raise SourceError("Telegram rejected the message")
    except urllib.error.HTTPError as e:
        try:
            desc = json.loads(e.read()).get("description")
        except ValueError:
            desc = None
        raise SourceError("Telegram: %s" % (desc or "HTTP %s" % e.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        # never include the URL here: it contains the bot token
        raise SourceError("cannot reach Telegram (%s)" % getattr(e, "reason", type(e).__name__)) from None
