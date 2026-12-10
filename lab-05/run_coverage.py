import dis
import sys
import threading
import trace
import unittest
from pathlib import Path
from types import CodeType


def executable_lines(code):
    lines = {line for _, _, line in code.co_lines() if line}
    for instruction in dis.get_instructions(code):
        if instruction.opname == "RESUME":
            lines.discard(instruction.positions.lineno)
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            lines.update(executable_lines(constant))
    return lines


def run():
    return unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(
        unittest.defaultTestLoader.discover(".")
    )


if __name__ == "__main__":
    tracer = trace.Trace(count=True, trace=False, ignoredirs=[sys.base_prefix])
    threading.settrace(tracer.globaltrace)
    try:
        result = tracer.runfunc(run)
    finally:
        threading.settrace(None)
    counts = tracer.results().counts
    hit_total = line_total = 0
    print("\nLine coverage (handler, service and repository)")
    for name in ("handler.py", "service.py", "repository.py"):
        path = Path(name).resolve()
        code = compile(path.read_bytes(), str(path), "exec")
        lines = executable_lines(code)
        hit = {line for (filename, line) in counts if filename == str(path)}
        hit_total += len(lines & hit)
        line_total += len(lines)
        print(f"{name}: {len(lines & hit)}/{len(lines)} ({len(lines & hit) / len(lines):.1%})")
    print(f"Total: {hit_total}/{line_total} ({hit_total / line_total:.1%})")
    sys.exit(0 if result.wasSuccessful() else 1)
