"""Turning the newer pump's text replies into values.

Replies echo the query, then give the answer after a ``>`` and end with
``OK``, e.g. (more in ``expected_replies.py``)::

    ?V>Target Volume = 200.6nL \\n\\rOK\\n\\r
    ?D>Direction: Withdraw\\n\\r>OK\\n\\r
    ?S>Type A, 10.0uL, 60.0\\n\\r>OK\\n\\r
"""

import re

_NUMBER = re.compile(r"[-+]?\d*\.?\d+")


def reply_text(response: str) -> str:
    """The answer in a reply: ``Target Volume = 200.6nL``, ``Direction: Withdraw``."""
    text = response.split(">", 1)[1] if ">" in response else response
    text = text.rsplit("OK", 1)[0]
    return text.replace(">", "").strip()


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
