"""call_log.py — учёт механических сбоев локальных моделей."""

import json
import os
import sys
import time

CALL_LOG = os.environ.get(
    "GUARD_CALL_LOG",
    os.path.join(os.path.expanduser("~"), ".claude", "state", "model-calls.jsonl"),
)


def classify(out, exc):
    """Классифицирует результат вызова модели."""
    if exc is not None:
        if type(exc).__name__ == "VramGuardFailure":
            return "guard_refused"
        return type(exc).__name__

    # out — ответ Ollama (dict) или tuple (dict, ...)
    r = out[0] if isinstance(out, tuple) else out

    # Извлекаем response и thinking
    response = r.get("response") if isinstance(r, dict) else None
    thinking = r.get("thinking") if isinstance(r, dict) else None

    # Приводим к строкам, None -> ""
    if response is None:
        response = ""
    if thinking is None:
        thinking = ""

    response_stripped = response.strip()
    thinking_stripped = thinking.strip()

    if not response_stripped and thinking_stripped:
        return "thinking_leak"
    if not response_stripped:
        return "empty"

    done_reason = r.get("done_reason") if isinstance(r, dict) else None
    if done_reason == "length":
        return "truncated"

    return "ok"


def log_call(model, project, agent, t0, out, exc):
    """Дописывает одну JSON-строку в CALL_LOG."""
    try:
        outcome = classify(out, exc)
        wall_s = round(time.time() - t0, 2)
        ts = time.strftime("%Y-%m-%dT%H:%M:%S")

        record = {
            "ts": ts,
            "model": model,
            "project": project,
            "agent": agent,
            "outcome": outcome,
            "wall_s": wall_s,
        }

        # Создаём родительскую папку, если её нет
        log_dir = os.path.dirname(CALL_LOG)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

        with open(CALL_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def summary(path=CALL_LOG):
    """Печатает таблицу статистики по логам вызовов."""
    if not os.path.exists(path):
        print("лога нет")
        return 0

    # Собираем статистику
    model_stats = {}  # model -> {"total": int, "ok": int, "outcomes": {outcome: count}}
    bad_lines = 0

    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    bad_lines += 1
                    continue

                model = record.get("model", "unknown")
                outcome = record.get("outcome", "unknown")

                if model not in model_stats:
                    model_stats[model] = {"total": 0, "ok": 0, "outcomes": {}}

                model_stats[model]["total"] += 1
                if outcome == "ok":
                    model_stats[model]["ok"] += 1
                else:
                    model_stats[model]["outcomes"][outcome] = (
                        model_stats[model]["outcomes"].get(outcome, 0) + 1
                    )
    except Exception:
        pass

    # Печатаем таблицу
    if not model_stats:
        print("нет данных")
        if bad_lines > 0:
            print(f"битых строк: {bad_lines}")
        return 0

    # Заголовки
    print(f"{'Модель':<30} {'Вызовов':>8} {'OK':>6} {'Сбои%':>8}  Детали")
    print("-" * 80)

    for model in sorted(model_stats.keys()):
        stats = model_stats[model]
        total = stats["total"]
        ok = stats["ok"]
        fail_pct = 100.0 * (total - ok) / total if total > 0 else 0.0

        # Детали по не-ok исходам
        details = []
        for outcome in sorted(stats["outcomes"].keys()):
            details.append(f"{outcome}={stats['outcomes'][outcome]}")
        details_str = " ".join(details) if details else "-"

        print(f"{model:<30} {total:>8} {ok:>6} {fail_pct:>7.1f}%  {details_str}")

    if bad_lines > 0:
        print(f"битых строк: {bad_lines}")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else CALL_LOG
    summary(path)
