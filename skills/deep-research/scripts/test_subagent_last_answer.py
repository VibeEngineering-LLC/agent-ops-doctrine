import json
import os
import pathlib
import subprocess
import sys
import tempfile

SCRIPT = pathlib.Path(__file__).with_name("subagent_last_answer.py")
if len(sys.argv) > 1:
    SCRIPT = pathlib.Path(sys.argv[1])


def A(text):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def U(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def H(message):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "h1", "name": "SubagentHandback", "input": {"message": message}}]}}


def run_script(path):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, env=env)


def run_no_args():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, env=env)


def write_transcript(tmpdir, records):
    p = pathlib.Path(tmpdir) / "agent-a1b2c3.jsonl"
    lines = [json.dumps(r, ensure_ascii=False) for r in records]
    p.write_bytes(("\n".join(lines)).encode("utf-8"))
    return p


def t_last_of_three():
    text = "## Итог\nТретий ответ — кириллица, «кавычки»."
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [U("бриф"), A("первый"), A("второй"), A(text)])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_skip_tool_only():
    text = "отчёт"
    rec = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "x", "name": "Bash", "input": {}}]}}
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text), rec])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_skip_whitespace():
    text = "настоящий"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text), A("   \n  ")])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_concat_blocks():
    text = "часть1 часть2"
    rec = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "часть1 "}, {"type": "thinking", "thinking": "скрыто"}, {"type": "text", "text": "часть2"}]}}
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [rec])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_string_content():
    text = "строкой"
    rec = {"type": "assistant", "message": {"content": text}}
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [rec])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_user_not_counted():
    text = "ответ"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text), U("позднее сообщение пользователя")])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_u2028_inside():
    text = "до\u2028после"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text)])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_garbage_lines():
    text = "годный"
    tmpdir = tempfile.mkdtemp()
    p = pathlib.Path(tmpdir) / "agent-a1b2c3.jsonl"
    content = b"not json\n" + json.dumps(A(text), ensure_ascii=False).encode("utf-8") + b"\n\xff\xfe broken\n"
    p.write_bytes(content)
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_no_answer():
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [U("бриф")])
    r = run_script(p)
    if r.returncode != 3:
        return False, f"exit {r.returncode}"
    if r.stdout != b"":
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_missing_file():
    tmpdir = tempfile.mkdtemp()
    p = pathlib.Path(tmpdir) / "does-not-exist.jsonl"
    r = run_script(p)
    if r.returncode != 2:
        return False, f"exit {r.returncode}"
    return True, ""


def t_no_args():
    r = run_no_args()
    if r.returncode != 2:
        return False, f"exit {r.returncode}"
    return True, ""


def t_no_trailing_newline():
    text = "ровно"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text)])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    if r.stdout.endswith(b"\n"):
        return False, "stdout ends with newline"
    return True, ""


def t_handback_beats_interim():
    text = "## Отчёт\nИтог с кириллицей."
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A("Скачиваю документы…"), H(text)])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_handback_only():
    text = "только отчёт"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [H(text)])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_handback_beats_later_text():
    text = "отчёт через handback"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [H(text), A("последняя реплика")])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_last_handback_wins():
    text = "второй отчёт"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [H("первый отчёт"), H(text)])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_empty_handback_ignored():
    text = "текст"
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text), H("  \n ")])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


def t_other_tool_message_ignored():
    text = "текст"
    rec = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "y", "name": "SendMessage", "input": {"message": "не отчёт"}}]}}
    tmpdir = tempfile.mkdtemp()
    p = write_transcript(tmpdir, [A(text), rec])
    r = run_script(p)
    if r.returncode != 0:
        return False, f"exit {r.returncode}"
    if r.stdout != text.encode("utf-8"):
        return False, f"stdout {r.stdout!r}"
    return True, ""


CASES = [
    ("t_last_of_three", t_last_of_three),
    ("t_skip_tool_only", t_skip_tool_only),
    ("t_skip_whitespace", t_skip_whitespace),
    ("t_concat_blocks", t_concat_blocks),
    ("t_string_content", t_string_content),
    ("t_user_not_counted", t_user_not_counted),
    ("t_u2028_inside", t_u2028_inside),
    ("t_garbage_lines", t_garbage_lines),
    ("t_no_answer", t_no_answer),
    ("t_missing_file", t_missing_file),
    ("t_no_args", t_no_args),
    ("t_no_trailing_newline", t_no_trailing_newline),
    ("t_handback_beats_interim", t_handback_beats_interim),
    ("t_handback_only", t_handback_only),
    ("t_handback_beats_later_text", t_handback_beats_later_text),
    ("t_last_handback_wins", t_last_handback_wins),
    ("t_empty_handback_ignored", t_empty_handback_ignored),
    ("t_other_tool_message_ignored", t_other_tool_message_ignored),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    passed = 0
    for i, (name, fn) in enumerate(CASES, start=1):
        try:
            ok, details = fn()
        except Exception as e:
            ok, details = False, f"exception: {e!r}"
        if ok:
            passed += 1
            print(f"CASE {i}: PASS {name}")
        else:
            print(f"CASE {i}: FAIL {name}: {details}")
    print(f"итог: {passed}/18")
    if passed == 18:
        print("SELFTEST OK")
        sys.exit(0)
    sys.exit(1)


if __name__ == "__main__":
    main()
