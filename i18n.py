import gettext
import os
from pathlib import Path

_LOCALE_DIR = Path(__file__).parent / "locale"
_DOMAIN = "atvfront"

try:
    lang = os.environ.get("LANG", "").split(".")[0]
    if lang:
        _translation = gettext.translation(
            _DOMAIN, localedir=str(_LOCALE_DIR),
            languages=[lang], fallback=True,
        )
    else:
        _translation = gettext.translation(
            _DOMAIN, localedir=str(_LOCALE_DIR), fallback=True,
        )
    _ = _translation.gettext
except Exception:
    _ = lambda s: s


def __(text, *args):
    t = _(text)
    if args:
        return t % args
    return t
