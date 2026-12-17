#!/usr/bin/env python3
"""Shared visible-suite policy, pytest execution, and output capture."""
import codecs
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr
from io import StringIO

from swesweep_eval.eval.suites.utils.logging import log
from swesweep_eval.eval.suites.utils.pytest import keyword_expression, target_tests

ANYFILE_RE = re.compile(r"^(?:\+\+\+ |--- )(.+)$", re.M)

OVER_BUDGET_TAIL = 2000
_INVALID_XML_CHARS_RE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")



def is_test_file(path, test_dirs=(), source_files=()):
    """Whether the agent's edit to ``path`` is an edit to a *test*, which eval reverts
    before scoring (an agent must not be allowed to grade itself).

    The directory check is on path **segments**, not on ``"/tests/" in path``: a repo
    whose suite is a top-level tree, like igraph's ``tests/unit/…``, has no leading slash
    to match, and a substring test would leave those edits in place. ``test_dirs`` adds
    the repos whose test tree is not called ``test``/``tests`` at all (gdal: ``autotest``)
    — the same names its crawler's ``test_globs`` claim.

    The suffix list is per *framework convention*, which is why V and Elixir are in it:
    both keep their test files inline beside the code (``strings/builder_test.v``), so no
    directory rule can reach them. ``.vv`` is there for the same reason — it is V's
    extension for a program that exists only as test data.

    ``source_files`` are source files the name rules mistake for tests (rails' ``test_case.rb``); they are never reverted.
    An entry ending in ``/`` is a source root: nothing under it is a test (rails' ``activesupport/lib/``, duckdb's ``src/``)
    unless a ``test_dirs`` path names it (rails' harness ``active_support/test_case.rb``).
    A ``test_dirs`` entry containing ``/`` is an exact path or prefix (ruff's per-rule ``mod.rs``, v's ``vtest-self.v``).
    """
    if path in source_files:
        return False
    if any("/" in d and (path == d or path.startswith(d.rstrip("/") + "/")) for d in test_dirs):
        return True
    if any(s.endswith("/") and path.startswith(s) for s in source_files):
        return False
    parts = path.split("/")
    base = parts[-1]
    dirs = set(parts[:-1])
    return (bool(dirs & (set(test_dirs) | {"test", "tests", "__tests__"}))
            or base.startswith("test_")
            or base.endswith(("_test.py", "_test.go", "_test.c", "_test.cc", "_test.cpp", "Test.java",
                              "_test.v", "_test.exs", ".vv"))
            or re.search(r"\.(?:test|spec|tests)\.[cm]?[jt]sx?$", base) is not None
            or base == "conftest.py")


_DIFF_GIT_HEADER_RE = re.compile(r"^diff --git (.+)$", re.M)
_RENAME_COPY_RE = re.compile(r"^(?:rename|copy) (?:from|to) (.+)$", re.M)


def _unquote_git_path(token):
    """Decode Git's C-quoted path token or return the plain path token."""
    if token.startswith('"'):
        end = token.rfind('"')
        if end <= 0:
            return None
        try:
            raw = token[1:end].encode("utf-8", errors="surrogateescape")
            return codecs.escape_decode(raw)[0].decode("utf-8", errors="surrogateescape")
        except ValueError:
            return None
    return token.split("\t", 1)[0]


def _diff_file_path(header):
    """Decode Git's C-quoted header bytes, then strip its a/ or b/ prefix."""
    path = _unquote_git_path(header)
    if path is None:
        return None
    return path[2:] if path.startswith(("a/", "b/")) else None


def _parse_diff_git_pair(rest):
    """Extract repo-relative (a_path, b_path) from the payload after `diff --git `."""
    tokens = []
    i = 0
    n = len(rest)
    if rest.startswith('"') or ' "b/' in rest:
        while i < n and len(tokens) < 2:
            while i < n and rest[i] == " ":
                i += 1
            if i >= n:
                break
            if rest[i] == '"':
                j = i + 1
                while j < n:
                    if rest[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if rest[j] == '"':
                        j += 1
                        break
                    j += 1
                tokens.append(rest[i:j])
                i = j
            else:
                j = rest.find(" ", i)
                if j == -1:
                    j = n
                tokens.append(rest[i:j])
                i = j
    else:
        sep = rest.find(" b/")
        if sep != -1:
            tokens = [rest[:sep], rest[sep + 1 :]]
    paths = []
    for tok in tokens:
        p = _diff_file_path(tok)
        if p is not None:
            paths.append(p)
    return paths


def touched_files(diff):
    files = {_diff_file_path(match.group(1)) for match in ANYFILE_RE.finditer(diff)}
    for match in _DIFF_GIT_HEADER_RE.finditer(diff):
        files.update(_parse_diff_git_pair(match.group(1)))
    for match in _RENAME_COPY_RE.finditer(diff):
        p = _unquote_git_path(match.group(1))
        if p:
            files.add(p)
    return sorted(path for path in files if path is not None)



def parse_xml(text):
    """Parse a report after removing characters XML 1.0 cannot represent."""
    try:
        return ET.fromstring(text)
    except ET.ParseError:
        cleaned = _INVALID_XML_CHARS_RE.sub("", text)
        if cleaned == text:
            raise
        return ET.fromstring(cleaned)


def junit_outcome(testcase):
    """Classify one JUnit case, including GoogleTest's non-executed records."""
    tags = {child.tag for child in testcase}
    if "error" in tags:
        return "error"
    if "failure" in tags:
        return "failed"
    if ("skipped" in tags or testcase.get("status") == "notrun"
            or testcase.get("result") in ("suppressed", "skipped")):
        return "skipped"
    return "passed"


def record_outcome(outcomes, key, outcome):
    """Combine ordinary observations of one identity without hiding a non-pass."""
    priority = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}
    previous = outcomes.get(key)
    if previous is None or priority[outcome] > priority[previous]:
        outcomes[key] = outcome


def parse_junit(env, xml):
    outcomes = {}
    if not env.exists(xml):
        return outcomes
    root = parse_xml(env.read_text(xml))
    suites = root.iter("testsuite")
    for suite in suites:
        for tc in suite.findall("testcase"):
            key = (tc.get("classname", "") + "::" + tc.get("name", "")).strip(":")
            outcome = junit_outcome(tc)
            record_outcome(outcomes, key, outcome)
    return outcomes


def passed_set(outcomes):
    return set(k for k, v in outcomes.items() if v == "passed")



class OutputCapture:
    """Budgeted capture of every pytest invocation's console output.

    We keep the console text because it is often the only diagnostic, but a broken build
    or a mass regression can make the suite dump without limit — and the verdict travels
    as one JSON. So each invocation is capped (head + tail, the informative ends) and the
    whole eval has a budget; past it, later invocations keep only a short tail. Anything
    capped is flagged ``truncated``, so a cut log can never be mistaken for the whole."""

    def __init__(self, limit, budget):
        self.limit = limit
        self.budget = budget
        self.spent = 0

    def clip(self, text):
        text = text or ""
        if self.spent >= self.budget:
            # A spent total budget must not enlarge a positive per-invocation cap.
            tail_limit = min(self.limit, OVER_BUDGET_TAIL) if self.limit > 0 else OVER_BUDGET_TAIL
            if len(text) <= tail_limit:
                return text, False
            return ("[... output budget for this eval is spent; last %d chars ...]\n" % tail_limit
                    + text[-tail_limit:], True)
        if len(text) > self.limit:
            head, tail = self.limit // 2, self.limit - self.limit // 2
            cut = len(text) - self.limit
            text = text[:head] + "\n\n[... %d chars cut ...]\n\n" % cut + text[-tail:]
            truncated = True
        else:
            truncated = False
        self.spent += len(text)
        return text, truncated


def run_pytest(env, repo, paths, names, timeout, cap, extra_args=()):
    """Run pytest on ``paths`` (narrowed by ``-k`` to ``names``). Returns
    ``(outcomes|None, timed_out, captured)``. ``None`` outcomes means no report was
    produced; ``captured`` is kept even for a timeout or crash, since that is exactly when
    the console output is the only diagnostic.

    ``extra_args`` are repo-specific pytest flags. They are passed only where the caller
    asks for them — in practice only to the visible-suite runs, never to the targeted
    per-subtask runs, since anything that deselects tests must not be able to deselect the
    one test that proves a bug."""
    xml = "/tmp/report.xml"
    if env.exists(xml):
        env.remove(xml)
    cmd = ["python", "-m", "pytest"] + list(paths) + [
        "-p", "no:cacheprovider", "-o", "addopts=", "-q",
        "--continue-on-collection-errors", "--junitxml=" + xml,
    ] + list(extra_args)
    expression = keyword_expression(names)
    if expression:
        cmd += ["-k", expression]
    captured = {"command": " ".join(cmd), "returncode": None, "text": "", "truncated": False}
    try:
        # stderr folded into stdout so the captured text reads like the real console, in
        # order, rather than two streams glued together after the fact.
        r = env.execute(cmd, cwd=repo, timeout=timeout, merge_stderr=True)
    except subprocess.TimeoutExpired as e:
        log("pytest TIMEOUT after %ds" % timeout)
        partial = e.output or ""
        if not isinstance(partial, str):  # bytes when the child died before decoding
            partial = partial.decode("utf-8", "replace")
        captured["text"], captured["truncated"] = cap.clip(
            partial + "\n\n[... pytest timed out after %ds and was killed ...]\n" % timeout)
        return None, True, captured
    log("pytest rc=%d" % r.returncode)
    log(r.stdout[-1200:])
    captured["returncode"] = r.returncode
    captured["text"], captured["truncated"] = cap.clip(r.stdout)
    # Internal/usage failures can leave a partial report with passing cases.
    # Preserve the existing test/collection-failure handling for statuses 0/1/2.
    if r.returncode not in (0, 1, 2):
        log("pytest runner failed before producing a trustworthy report")
        return None, False, captured
    if not env.exists(xml):
        return None, False, captured
    return parse_junit(env, xml), False, captured
