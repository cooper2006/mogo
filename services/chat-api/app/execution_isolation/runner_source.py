"""Python entry point for code execution in an isolated task container."""

from __future__ import annotations

from .runner_bootstrap import runner_bootstrap

RUNNER_SOURCE = runner_bootstrap("network access is disabled for this execution") + r'''
import errno
import inspect

# The container has a read-only root, a private writable task workspace, and
# an optional read-only Skill mount. Filesystem isolation belongs to Docker;
# Python-level open hooks also block legitimate package and tool reads.
os.chdir(context.get("work_dir") or "/job/work")
# Task-local dependencies installed under work_dir/.dependencies/python on an
# earlier call must stay importable on later calls. Running with `python -I`
# ignores PYTHONPATH, so the runner injects the task-owned directory directly.
# The host may pin the environment root explicitly (MOGO_ENV_ROOT) so environment
# preparation and execution resolve the same private packages.
environment_root = os.environ.get("MOGO_ENV_ROOT") or context.get("work_dir") or "/job/work"
if os.environ.get("MOGO_ENV_ROOT"):
    os.makedirs(os.path.join(environment_root, "tmp"), exist_ok=True)
dependency_dir = os.path.join(environment_root, ".dependencies", "python")
if os.path.isdir(dependency_dir):
    sys.path.insert(0, dependency_dir)
spec = importlib.util.spec_from_file_location("mogo_task_plugin", plugin_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
run = getattr(module, "run", None)
if not callable(run):
    raise RuntimeError("code execution must define run(inputs, context)")
inputs = payload.get("inputs") or {}
module.skill_dir = context.get("skill_dir") or ""
signature = inspect.signature(run)
for arguments in ((inputs, context), (inputs,), ()):
    try:
        signature.bind(*arguments)
    except TypeError:
        continue
    result = run(*arguments)
    break
else:
    raise RuntimeError("run() must accept zero, one, or two positional arguments")
if result is None:
    result = {}
if not isinstance(result, dict):
    raise RuntimeError("run(inputs, context) must return a dict")
print(json.dumps(result, ensure_ascii=False))
'''


def runner_source(*, container_isolated: bool = False) -> str:
    if not container_isolated:
        from .runner_source_legacy import RUNNER_SOURCE as LEGACY_RUNNER_SOURCE
        return LEGACY_RUNNER_SOURCE
    return RUNNER_SOURCE
