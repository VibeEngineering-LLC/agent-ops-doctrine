#!/usr/bin/env python3
import json
import re
import sys
import subprocess
from pathlib import Path

_INVISIBLE = "\u200b\u200c\u200d\u2060\ufeff\u00ad"


def _clean(text: str) -> str:
    for ch in _INVISIBLE:
        text = text.replace(ch, "")
    return text


def decode(data: bytes) -> str | None:
    if len(data) > 5_000_000:
        return None
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return _clean(data.decode("utf-16", errors="replace"))
    if b"\x00" in data:
        odd = sum(1 for i in range(1, len(data), 2) if data[i] == 0)
        even = sum(1 for i in range(0, len(data), 2) if data[i] == 0)
        thr = 0.3 * len(data) / 2
        if odd > thr:
            return _clean(data.decode("utf-16-le", errors="replace"))
        if even > thr:
            return _clean(data.decode("utf-16-be", errors="replace"))
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1251", errors="replace")
    if text.startswith("\ufeff"):
        text = text[1:]
    return _clean(text)


def suppressed(entry: dict, line: str, m: re.Match) -> bool:
    ure = entry.get("_unless_re")
    if ure is None:
        return False
    mode = entry.get("unless_mode", "before")
    if mode == "match":
        return ure.search(m.group(0)) is not None
    if mode == "before":
        return ure.search(line[max(0, m.start() - 40):m.start()]) is not None
    if mode == "line":
        return ure.search(line) is not None
    return False


_DOWN: list = []


def final_sev(entry: dict, path: str) -> str:
    sev = entry["severity"]
    if sev != "block":
        return sev
    up = entry.get("_unless_path_re")
    if up is not None and up.fullmatch(path):
        return "review"
    if any(p.fullmatch(path) for p in _DOWN):
        return "review"
    return sev


def load_downgrades(payload: dict) -> None:
    for rx in payload.get("downgrade_paths", []):
        try:
            _DOWN.append(re.compile(rx, re.IGNORECASE))
        except re.error as ex:
            print(f"error: bad downgrade_paths: {ex}", file=sys.stderr)
            sys.exit(2)
def list_files(repo: str) -> list[str]:
    r = subprocess.run(
        ["git", "-C", repo, "-c", "core.quotePath=false",
         "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
    )
    seen: set[str] = set()
    out: list[str] = []
    for chunk in r.stdout.split(b"\0"):
        if not chunk:
            continue
        name = chunk.decode("utf-8")
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _compile_entries(entries: list[dict]) -> None:
    for e in entries:
        try:
            e["_re"] = re.compile(e["re"], re.IGNORECASE)
        except re.error as ex:
            print(f"error: bad regex {e.get('id', '?')}: {ex}", file=sys.stderr)
            sys.exit(2)
        if "unless" in e:
            try:
                e["_unless_re"] = re.compile(e["unless"], re.IGNORECASE)
            except re.error as ex:
                print(f"error: bad unless for {e.get('id', '?')}: {ex}", file=sys.stderr)
                sys.exit(2)
        if "unless_path" in e:
            try:
                e["_unless_path_re"] = re.compile(e["unless_path"], re.IGNORECASE)
            except re.error as ex:
                print(f"error: bad unless_path for {e.get('id', '?')}: {ex}", file=sys.stderr)
                sys.exit(2)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    repo = sys.argv[1] if len(sys.argv) > 1 else "."

    dict_path = Path(__file__).resolve().parents[1] / "references" / "stopwords.json"
    try:
        payload = json.loads(dict_path.read_text(encoding="utf-8"))
        entries: list[dict] = payload["entries"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as ex:
        print(f"error: cannot read dictionary: {ex}", file=sys.stderr)
        sys.exit(2)

    _compile_entries(entries)

    load_downgrades(payload)
    files = list_files(repo)
    if not files:
        # нет .git или пустой репозиторий: «блок: 0» здесь был бы ложным «чисто»
        print("ОШИБКА: 0 файлов, проверка не выполнена", file=sys.stderr)
        sys.exit(2)
    path_entries = [e for e in entries if "paths" in e["where"]]
    file_entries = [e for e in entries if "files" in e["where"]]

    findings: list[tuple[str, str, str, int, str]] = []
    skipped = 0
    base = Path(repo)

    for path in files:
        for entry in path_entries:
            sev = final_sev(entry, path)
            for m in entry["_re"].finditer(path):
                if not suppressed(entry, path, m):
                    findings.append((sev, entry["id"], path, 0, m.group(0)))

        if not file_entries:
            continue
        try:
            raw = (base / path).read_bytes()
        except OSError:
            skipped += 1
            continue
        text = decode(raw)
        if text is None:
            skipped += 1
            continue
        for k, line in enumerate(text.splitlines(), 1):
            for entry in file_entries:
                sev = final_sev(entry, path)
                for m in entry["_re"].finditer(line):
                    if not suppressed(entry, line, m):
                        findings.append((sev, entry["id"], path, k, m.group(0)))

    block = 0
    review = 0
    for sev, eid, path, k, matched in findings:
        print(f"{sev} {eid} {path}:{k} \u201c{matched[:60]}\u201d")
        if sev == "block":
            block += 1
        else:
            review += 1

    print(
        f"\u0431\u043b\u043e\u043a: {block}, \u0440\u0430\u0437\u0431\u043e\u0440: {review}, "
        f"\u043f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0444\u0430\u0439\u043b\u043e\u0432: {skipped}"
        f"  (\u0440\u0430\u0431\u043e\u0447\u0435\u0435 \u0434\u0435\u0440\u0435\u0432\u043e; "
        f"\u0438\u0441\u0442\u043e\u0440\u0438\u044f \u0438 \u0442\u0435\u043a\u0441\u0442\u044b \u043a\u043e\u043c\u043c\u0438\u0442\u043e\u0432 \u2014 pub_check.py)"
    )
    sys.exit(1 if block > 0 else 0)


if __name__ == "__main__":
    main()
