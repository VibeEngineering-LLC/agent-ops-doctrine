Write a single Python 3 file `subagent_last_answer.py`. Output ONLY the Python code, no markdown fences, no prose.

Purpose: extract the FINAL answer of a Claude Code subagent transcript (JSONL file) and write it to stdout as UTF-8 bytes, byte for byte. The final answer is the `input.message` of the LAST `SubagentHandback` tool call (the harness hands the report back this way, the transcript then has no closing text block); if the transcript has no such call, it is the LAST non-empty text answer of an assistant.

Top comment (4 lines, Russian, exactly):
# Итоговый ответ субагента из транскрипта харнесса -> stdout (UTF-8), байт в байт:
# message последнего вызова SubagentHandback, иначе последний непустой текст assistant.
# Транскрипт: C:\Users\<you>\.claude\projects\<проект>\<сессия>\subagents\agent-<id>.jsonl
# Использование: subagent_last_answer.py <agent-<id>.jsonl>. Коды: 0 ок, 2 аргументы/нет файла, 3 нет ответа.

Requirements:
1. Imports: only `json`, `pathlib`, `sys`. No other modules.
2. Function `text_of(rec: dict) -> str`: take `rec.get("message")` (treat None/non-dict as {}), then its "content".
   - if content is a str -> return it;
   - if content is a list -> return concatenation of `b.get("text") or ""` for every element b that is a dict with b.get("type") == "text"; other elements (tool_use, thinking, strings) are ignored;
   - anything else -> return "".
3. Function `handback_of(rec: dict) -> str`: take `rec.get("message")` (None/non-dict -> {}), then its "content"; if content is not a list return "". Otherwise iterate the elements b; for every element that is a dict with `b.get("type") == "tool_use"` and `b.get("name") == "SubagentHandback"` take `m = (b.get("input") or {}).get("message")`; if `isinstance(m, str) and m.strip()` remember m (the later element wins). Return the remembered string, or "" if none.
4. Function `main(argv: list) -> int`:
   - if len(argv) != 2 or argv[1] is not an existing regular file: print "использование: subagent_last_answer.py <agent-<id>.jsonl>" to stderr, return 2.
   - read the file as BYTES; split ONLY on b"\n" (do NOT use splitlines: U+2028 may appear inside text).
   - for each line: try json.loads(line.decode("utf-8")); on ValueError (this includes UnicodeDecodeError and JSONDecodeError) skip the line. The except clause must read exactly `except (ValueError, UnicodeDecodeError):`.
   - only records that are a dict with `rec.get("type") == "assistant"` are examined. For such a record: `txt = text_of(rec)`; `if txt.strip():` then `last = txt` (unstripped, exactly as text_of returned it). Then `hb = handback_of(rec)`; `if hb:` then `handback = hb`. Variables `last` and `handback` start as None.
   - after the loop: `if handback is not None:` then `last = handback`  (a handback beats any text, even a later one).
   - if `last is None`: print "в транскрипте нет текстового ответа assistant" to stderr, return 3.
   - else write `last.encode("utf-8")` to sys.stdout.buffer (no trailing newline added), return 0.
5. At module bottom: `if __name__ == "__main__": sys.exit(main(sys.argv))`.
6. Keep it short: at most 50 lines total. No classes, no argparse, no logging.
