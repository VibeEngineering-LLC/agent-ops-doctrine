# Итоговый ответ субагента из транскрипта харнесса -> stdout (UTF-8), байт в байт:
# message последнего вызова SubagentHandback, иначе последний непустой текст assistant.
# Транскрипт: C:\Users\<you>\.claude\projects\<проект>\<сессия>\subagents\agent-<id>.jsonl
# Использование: subagent_last_answer.py <agent-<id>.jsonl>. Коды: 0 ок, 2 аргументы/нет файла, 3 нет ответа.
import json, pathlib, sys

def text_of(rec: dict) -> str:
    m = rec.get("message")
    if not isinstance(m, dict):
        m = {}
    c = m.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(b.get("text") or "" for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""

def handback_of(rec: dict) -> str:
    m = rec.get("message")
    if not isinstance(m, dict):
        m = {}
    c = m.get("content")
    if not isinstance(c, list):
        return ""
    out = ""
    for b in c:
        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "SubagentHandback":
            mm = (b.get("input") or {}).get("message")
            if isinstance(mm, str) and mm.strip():
                out = mm
    return out

def main(argv: list) -> int:
    if len(argv) != 2 or not pathlib.Path(argv[1]).is_file():
        sys.stderr.write("использование: subagent_last_answer.py <agent-<id>.jsonl>\n")
        return 2
    last = None
    handback = None
    for line in pathlib.Path(argv[1]).read_bytes().split(b"\n"):
        try:
            rec = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        if not isinstance(rec, dict) or rec.get("type") != "assistant":
            continue
        txt = text_of(rec)
        if txt.strip():
            last = txt
        hb = handback_of(rec)
        if hb:
            handback = hb
    if handback is not None:
        last = handback
    if last is None:
        sys.stderr.write("в транскрипте нет текстового ответа assistant\n")
        return 3
    sys.stdout.buffer.write(last.encode("utf-8"))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
