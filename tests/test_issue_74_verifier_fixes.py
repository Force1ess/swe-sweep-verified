"""Regression tests for Issue #74 verifier pipeline fixes."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace


REPO_ROOT = Path(__file__).resolve().parent.parent
SHARED_DIR = REPO_ROOT / "tasks" / "swe-sweep__agda" / "tests" / "shared"


def _load_shared():
    shared_str = str(SHARED_DIR)
    if shared_str not in sys.path:
        sys.path.insert(0, shared_str)
    spec = importlib.util.spec_from_file_location("swesweep_grade_74", SHARED_DIR / "swesweep_grade.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from swesweep_eval.eval.suites.utils.evaluation import touched_files

    return mod, touched_files


def test_build_failure_preserves_n_subtasks():
    grade, _ = _load_shared()
    subtasks = [
        {"id": "demo-1", "f2p": ["test_a"], "target_files": ["a.c"]},
        {"id": "demo-2", "f2p": ["test_b"], "target_files": ["b.c"]},
    ]
    verdict = {
        "visible_ok": False,
        "detail": {"agent_patch_applied": True, "agent_build_ok": False, "build_error": "compile err"},
        "subtasks": {},
    }
    res = grade.verdict_to_result(verdict, subtasks, "1.0", "")
    assert res["n_subtasks"] == 2
    assert res["n_resolved"] == 0
    assert res["score"] == 0.0
    rewards = grade.rewards_from_result(res)
    assert rewards["n_subtasks"] == 2.0
    assert rewards["reward"] == 0.0


def test_hidden_test_patch_applied_before_targets_and_skips_restore_on_failure(tmp_path):
    grade, _ = _load_shared()
    tests_dir = tmp_path / "tests"
    st_dir = tests_dir / "subtasks" / "demo-1"
    st_dir.mkdir(parents=True)
    (st_dir / "test.patch").write_text(
        "diff --git a/tests/test_new.py b/tests/test_new.py\n"
        "--- /dev/null\n"
        "+++ b/tests/test_new.py\n"
        "@@ -0,0 +1 @@\n"
        "+def test_new(): pass\n"
    )

    events: list[str] = []

    class FakeRepo:
        def __init__(self, succeed: bool):
            self.succeed = succeed
            self.restored: list[list[str]] = []

        def apply_patch(self, path: str):
            events.append("apply_patch")
            return (True, "") if self.succeed else (False, "conflict")

        def restore_files(self, paths):
            events.append("restore_files")
            self.restored.append(list(paths))

    class FakeSuite:
        no_targets = "no targets"

        def targets(self, diff: str, env=None):
            events.append("targets")
            return ["tests/test_new.py"], ["test_new"]

        def run_selected(self, env, repo, files, names, timeout, capture, jobs):
            events.append("run_selected")
            return {"tests/test_new.py::test_new": "passed"}, False, {"command": "", "returncode": 0, "text": "", "truncated": False}

    cfg = SimpleNamespace(repo="/repo", needs_build=False, test_timeout=60)
    env = SimpleNamespace(execute=lambda *a, **kw: SimpleNamespace(returncode=0, stdout=""))

    # Case 1: patch applies -> apply_patch MUST precede targets, then restore_files runs
    repo_ok = FakeRepo(succeed=True)
    res_ok, _ = grade._run_hidden_tests(env, repo_ok, FakeSuite(), cfg, tests_dir, "demo-1", None, "1")
    assert events == ["apply_patch", "targets", "run_selected", "restore_files"]
    assert res_ok["resolved"] is True
    assert repo_ok.restored == [["tests/test_new.py"]]

    # Case 2: patch fails to apply -> neither targets nor restore_files runs
    events.clear()
    repo_bad = FakeRepo(succeed=False)
    res_bad, _ = grade._run_hidden_tests(env, repo_bad, FakeSuite(), cfg, tests_dir, "demo-1", None, "1")
    assert events == ["apply_patch"]
    assert res_bad["test_applied"] is False
    assert repo_bad.restored == []


def test_touched_files_handles_headerless_binary_rename_empty_and_mode_diffs():
    _, touched_files = _load_shared()
    diff = (
        "diff --git a/tests/old_name.py b/tests/new_name.py\n"
        "similarity index 100%\n"
        "rename from tests/old_name.py\n"
        "rename to tests/new_name.py\n"
        "diff --git a/tests/fixture.bin b/tests/fixture.bin\n"
        "new file mode 100644\n"
        "index 0000000..1111111\n"
        "GIT binary patch\n"
        "literal 0\n"
        "HcmV?d00001\n"
        "diff --git a/tests/empty.txt b/tests/empty.txt\n"
        "new file mode 100644\n"
        "index 0000000..e69de29\n"
        r'diff --git "a/tests/caf\303\251.py" "b/tests/caf\303\251.py"' + "\n"
        "old mode 100644\n"
        "new mode 100755\n"
    )
    got = touched_files(diff)
    assert got == [
        "tests/caf\u00e9.py",
        "tests/empty.txt",
        "tests/fixture.bin",
        "tests/new_name.py",
        "tests/old_name.py",
    ]
