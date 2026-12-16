import json, os, stat, shutil, subprocess, sys
from pathlib import Path

H = Path(__file__).resolve().parent


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    good = Path(sys.argv[1])
    work = Path(sys.argv[2])

    with open(H / "mutants.json", encoding="utf-8") as fh:
        cases = json.load(fh)

    def _force(func, path, exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    if work.exists():
        shutil.rmtree(work, onexc=_force)
    shutil.copytree(good, work)
    subprocess.run(["git", "init", "-q", str(work)])

    def run(d):
        subprocess.run(["git", "-C", str(d), "add", "-A"], capture_output=True)
        r = subprocess.run(
            [sys.executable, "-X", "utf8", str(H / "scan_dict.py"), str(d)],
            capture_output=True, text=True, encoding="utf-8",
        )
        ids = set()
        for ln in r.stdout.splitlines():
            if ln.startswith("block "):
                parts = ln.split()
                if len(parts) >= 2:
                    ids.add(parts[1])
        return r.returncode, ids

    failures = 0
    M = len(cases) + 1

    # baseline
    rc, ids = run(work)
    if not (rc == 0 and ids == set()):
        failures += 1
    print(f"годный: {rc} {sorted(ids)}")

    # mutations
    for case in cases:
        expect = case["expect"]
        file_rel = case["file"]
        line_content = case["line"]
        encoding = case.get("encoding", "utf-8")

        f = work / file_rel
        old = f.read_bytes() if f.exists() else None

        f.parent.mkdir(parents=True, exist_ok=True)
        base_text = old.decode(encoding) if old is not None else ""
        new_bytes = (base_text + line_content + "\n").encode(encoding)
        f.write_bytes(new_bytes)

        rc, ids = run(work)

        if expect is None:
            ok = rc == 0 and ids == set()
        else:
            ok = rc == 1 and ids == {expect}

        if not ok:
            failures += 1

        label = expect if expect is not None else "none"
        status = "ok  " if ok else "FAIL"
        print(f"{status} {label} {sorted(ids)} {f.name}")

        # restore
        if old is None:
            f.unlink()
            subprocess.run(
                ["git", "-C", str(work), "rm", "-q", "--cached",
                 "--ignore-unmatch", "--", file_rel],
            )
        else:
            f.write_bytes(old)

    print(f"провалов: {failures} из {M}")
    sys.exit(1 if failures else 0)


main()
