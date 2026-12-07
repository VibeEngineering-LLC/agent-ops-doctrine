"""Приведение имени контура к каноническому виду для учёта вызовов Ollama."""
import os

INBOX = os.environ.get("AGENT_BUS_INBOX", "")  # folder with one subfolder per agent; empty = no check
ALIASES = {
    # "short-alias": "inbox folder name",
}

def known():
    try:
        return {name for name in os.listdir(INBOX) if os.path.isdir(os.path.join(INBOX, name))}
    except OSError:
        return set()

def canon(name):
    if name is None:
        return None
    name = name.strip()
    if not name:
        return None
    lower = name.lower()
    if lower in ALIASES:
        name = ALIASES[lower]
    if not known():
        return name  # no registry configured: accept any non-empty name
    for k in known():
        if k.lower() == name.lower():
            return k
    return None

def from_cwd(cwd=None):
    if not known():
        return None
    path = os.path.normpath(cwd or os.getcwd())
    parts = path.split(os.sep)
    for part in parts:
        if part:
            result = canon(part)
            if result is not None:
                return result
    return None
