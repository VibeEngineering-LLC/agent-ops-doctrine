"""Reusable Ollama codegen driver (workflow skill, IRON-MODE harness).
Claude authors the spec (.md); a local model generates the code (default qwen3.8:27b per #LOC-5,
override with the 5th argument); this helper saves it.
Imports guarded_generate from the sibling vram_guard_reference.py (self-contained).
Usage: python gen_code.py <spec.md> <out.py> [num_predict=16000] [num_ctx=auto by input size, v1.13.0]

v1.1 (2026-08-23, P-002): defaults raised (6000 tokens truncated 400-line files
mid-function) and truncated output now FAILS loudly instead of being saved silently.
v1.2 (2026-09-14, надзорный 30.08 + моделирование:W-100): empty `response` -> exit 3 (names the
`thinking` field if present); for a `.py` target a non-Python answer (prose, markdown
report) -> ast.parse fails -> exit 4. In every failure case nothing is written.
v1.3 (2026-09-14, моделирование:W-105): on exit 2/3/4 the rejected answer is kept as
`<target>.rejected.txt` (path printed) so the cause can be read without re-generating;
ast.parse SyntaxWarnings (invalid escapes — errors in future Python) printed per line."""
import ast, sys, pathlib, warnings

def _reject(code: int, msg: str, body: str) -> None:
    import subprocess
    attempt = int(os.environ.get("GEN_CODE_ATTEMPT", "0"))
    new_npred = npred
    retry = False
    if code == 2 and npred < 64000:
        new_npred = min(npred * 2, 64000)
        retry = True
    elif code in (3, 4) and attempt == 0:
        retry = True
    if retry:
        print(f"[gen] RETRY: {msg} num_predict={new_npred}", file=sys.stderr)
        argv = sys.argv[:]
        while len(argv) < 4:
            argv.append(str(npred))
        argv[3] = str(new_npred)
        env = dict(os.environ, GEN_CODE_ATTEMPT=str(attempt + 1 if code in (3, 4) else attempt))
        sys.exit(subprocess.run([sys.executable] + argv, env=env).returncode)
    rej = out.with_name(out.name + ".rejected.txt")
    rej.write_text(body, encoding="utf-8", newline="\n")
    print(f"[gen] ABORT: {msg} Target not written; rejected answer: {rej}", file=sys.stderr)
    sys.exit(code)
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    from vram_guard_reference import guarded_generate  # type: ignore
except ImportError as e:
    print(f"[gen] ABORT: {e}. Запускать python без флага -I.", file=sys.stderr)
    sys.exit(5)
if sys.argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    sys.exit(0)
spec = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
out = pathlib.Path(sys.argv[2])
npred = int(sys.argv[3]) if len(sys.argv) > 3 else 16000
nctx = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else None # None -> auto by input; слово auto тоже
model = sys.argv[5] if len(sys.argv) > 5 else "qwen3.8:27b"  # #LOC-5 (2026-09-24), default switched to q3.8 by operator 2026-10-03
import project_name, os  # учёт по контуру — GEN_CODE_PROJECT, иначе из cwd
_proj = project_name.canon(os.environ.get("GEN_CODE_PROJECT")) or project_name.from_cwd() or "unknown"
resp = guarded_generate(model=model, prompt=spec, fmt=None, want_gpu=True, project=_proj, agent="gen_code",
    priority=50, max_wait_s=900, think=True, num_ctx=nctx, extra_options={"num_predict": npred})  # v1.12.0: карточка + рассуждение
text = resp.get("response", "") if isinstance(resp, dict) else str(resp)
reason = resp.get("done_reason") if isinstance(resp, dict) else None
if reason and reason != "stop":
    _reject(2, f"truncated (done_reason={reason!r}, eval_count={resp.get('eval_count')}, "
               f"npred={npred}). Raise num_predict or split the spec.", text)
import re
FENCE = "`" * 3
_keep_indent = out.suffix != ".py" # не-.py фрагменты сохраняют отступ; .py — как до W-155 (надзорный:W-155)
if _keep_indent:
    t = text.rstrip()
    t = re.sub(r"\A(?:[^\S\r\n]*\r?\n)+", "", t)
    if t.lstrip().startswith(FENCE):
        t = t.lstrip()
        if "\n" in t:
            t = t.split("\n", 1)[1]
        else:
            t = ""
        t = t.rstrip()
        if t.endswith(FENCE):
            t = t[:-3].rstrip()
        t = re.sub(r"\A(?:[^\S\r\n]*\r?\n)+", "", t)
else:
    t = text.strip()
    if t.startswith(FENCE):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith(FENCE):
            t = t.rstrip()[:-3]
if not t.strip():
    hint = " Output went to `thinking` — use think=False or a non-thinking model." if isinstance(resp, dict) and resp.get("thinking") else ""
    _reject(3, f"empty response (keys={sorted(resp) if isinstance(resp, dict) else type(resp).__name__}).{hint}",
            (resp.get("thinking") or "") if isinstance(resp, dict) else str(resp))
if out.suffix == ".py":
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            ast.parse(t)
        except SyntaxError as e:
            head = "\n".join(t.strip().splitlines()[:3])
            _reject(4, f"not valid Python ({e.msg}, line {e.lineno}). Head:\n{head}\n", t)
    for w in caught:
        print(f"[gen] WARNING: {w.category.__name__} line {w.lineno}: {w.message}", file=sys.stderr)
out.write_text((t.rstrip() if _keep_indent else t.strip()) + "\n", encoding="utf-8", newline="\n")
try:  # W-058 (надзорный 2026-11-15): журнал происхождения для hooks/code_origin_gate.py, формат как audit/splice_journal.jsonl
    import hashlib, json, time
    _jdir = pathlib.Path(__file__).parent / "audit"
    _body = out.read_bytes()
    _sha = hashlib.sha256(_body).hexdigest()
    (_jdir / "gen_code_store").mkdir(parents=True, exist_ok=True)
    (_jdir / "gen_code_store" / (_sha + ".txt")).write_bytes(_body)  # копия: выход могут потом перезаписать
    _entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "out": str(out.resolve()), "sha256": _sha,
              "spec": str(pathlib.Path(sys.argv[1]).resolve()), "model": model, "cwd": os.getcwd(),
              "session_id": os.environ.get("CLAUDE_CODE_SESSION_ID", "")}
    with open(_jdir / "gen_code_journal.jsonl", "a", encoding="utf-8") as _f:
        _f.write(json.dumps(_entry, ensure_ascii=False) + "\n")
except Exception as _e:
    print(f"[gen] WARNING: journal not written: {_e}", file=sys.stderr)
print(f"[gen] {len(t)} chars -> {out} | {model} npred={npred}", file=sys.stderr)
