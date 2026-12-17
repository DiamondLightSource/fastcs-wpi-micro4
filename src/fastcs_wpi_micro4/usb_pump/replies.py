"""Turning the newer pump's text replies into values.

Replies give the answer and end with ``OK``. Text replies have a ``>``
prompt before the ``OK``, and the pump sends another ``>`` after it, which
the driver (reading only up to ``OK\\n\\r``) sees at the start of the next
reply. Some recordings also echo the query first. E.g. (more in
``expected_replies.py``)::

    >Target Volume = 2000.0nL \\n\\rOK\\n\\r
    Direction: Withdraw\\n\\r>OK\\n\\r
    ?S>Type A, 10.0uL, 60.0\\n\\r>OK\\n\\r

so the parsing must not depend on where, or whether, a ``>`` appears.
"""

import re

_NUMBER = re.compile(r"[-+]?\d*\.?\d+")
_ECHO = re.compile(r"^\?[A-Z]")  # an echoed query, e.g. ``?V``


def reply_text(response: str) -> str:
    """The answer in a reply: ``Target Volume = 200.6nL``, ``Direction: Withdraw``."""
    text = response.rsplit("OK", 1)[0].replace(">", "").strip()
    return _ECHO.sub("", text).strip()


def reply_value(response: str) -> str:
    """The value part of a reply: ``200.6nL``, ``Withdraw``, ``Smooth Drive``."""
    text = reply_text(response)
    for separator in ("=", ":"):
        if separator in text:
            return text.split(separator, 1)[1].strip()
    return text


def reply_number(response: str) -> float:
    """The number in a reply, without its units: ``200.6nL`` -> 200.6."""
    value = reply_value(response)
    match = _NUMBER.search(value)
    if match is None:
        raise ValueError(f"no number in reply {response!r}")
    return float(match.group())


def reply_syringe(response: str) -> tuple[str, str, str]:
    """``Type A, 10.0uL, 60.0`` -> (``Type A``, ``10.0uL``, ``60.0``)."""
    parts = [part.strip() for part in reply_value(response).split(",")]
    if len(parts) != 3:
        raise ValueError(f"unexpected syringe reply {response!r}")
    return parts[0], parts[1], parts[2]
