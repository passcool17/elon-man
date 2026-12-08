"""Small name corrections applied to the speech-to-text result (e.g. "Helen" -> "Elon").

File format (UTF-8), one rule per line:  wrong1, wrong2 => Right
Lines starting with # and lines without "=>" are ignored. Matching is whole-word and
case-insensitive; accents are kept ("helene" does not match "hélène", list both).

Which file: STT_CORRECTIONS in the environment / .env
  - unset      -> the bundled stt_corrections.txt next to this module
  - a path     -> that file
  - off / 0    -> no corrections
A missing, empty or unreadable file means no correction. This never raises.
"""
import os
import re
import threading

from .. import config

BUNDLED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stt_corrections.txt")
_lock = threading.Lock()
_cache = {}          # path -> (mtime, [(regex, replacement)])


def _path():
    v = config.get("STT_CORRECTIONS", "")
    if v.lower() in ("off", "0", "none"):
        return None
    return os.path.expanduser(v) if v else BUNDLED


def _parse(text):
    rules = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=>" not in line:
            continue
        left, right = line.split("=>", 1)
        right = right.strip()
        words = [w.strip() for w in left.split(",") if w.strip()]
        if not right or not words:
            continue
        alt = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
        rules.append((re.compile(r"(?<!\w)(?:" + alt + r")(?!\w)", re.IGNORECASE), right))
    return rules


def _rules():
    path = _path()
    if not path:
        return []
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return []
    with _lock:
        hit = _cache.get(path)
        if hit and hit[0] == mtime:
            return hit[1]
    try:
        with open(path, encoding="utf-8") as f:
            rules = _parse(f.read())
    except (OSError, UnicodeError):
        rules = []
    with _lock:
        _cache[path] = (mtime, rules)
    return rules


def reload():
    """Forget cached rules (tests, or after editing the file by hand)."""
    with _lock:
        _cache.clear()


def correct(text, path=None):
    """Return text with the name corrections applied. Never raises."""
    if not text:
        return text
    try:
        if path is not None:
            try:
                with open(path, encoding="utf-8") as f:
                    rules = _parse(f.read())
            except (OSError, UnicodeError):
                rules = []
        else:
            rules = _rules()
        for rx, rep in rules:
            text = rx.sub(lambda m, r=rep: r, text)
    except Exception:
        pass
    return text
