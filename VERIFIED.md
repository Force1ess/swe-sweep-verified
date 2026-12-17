# SWE-Sweep Verified (SSV)

**SWE-Sweep Verified** is a curated, verified fork of [`facebookresearch/swe-sweep`](https://github.com/facebookresearch/swe-sweep) (anchored at `main` `3cd65a2d`, **100 repositories / 3,932 verified subtasks**).

It consolidates 29 high-value community pull requests, fixes the remaining verifier pipeline bugs from Issue #74, resolves cross-PR interactions, and adds live-verified microVM stability fixes so that pristine Oracle runs pass cleanly with `visible_ok = true` across all 100 repositories.

---

## What Changed vs. Upstream `main` (`3cd65a2d`)

### 1. Benchmark Purification & Leak Prevention (PRs #53–#57)
- **#53 — Zero-score fixes (14 tasks)**: Fixed Julia `swesweep/` path slicing, masked unstable memory addresses in `testify` test names, ignored unreliable must-pass tests across 11 tasks, and added Node 10 header-size build fixes for `babel`/`dayjs`.
- **#54 — Correct fixes not credited (16 tasks)**: Added per-task `source_files` / `test_dirs` classification (preventing valid source edits in `rails`/`duckdb` from being reverted while protecting hidden tests in `symfony`/`ruff`/`oxc`/etc.), exact Jest selection (`babel`), hidden-test fixture/binary rebuilds (`swc`/`tarantool`), `keycloak`/`duckdb`/`trino` fixes, and `sweep validate`.
- **#55 — Rebuilt empty/thin must-pass lists (17 tasks)**: Expanded regression gates from **784 → 165,757** must-pass tests across 17 tasks (`clippy`, `cvc5`, `dart-sdk`, `dolphinscheduler`, `elixir`, `go-git`, `keycloak`, `netty`, `nim`, `rails`, `ruff`, `swc`, `symfony`, `syn`, `tokio`, `trino`, `v`), updated `dart-sdk`/`netty`/`v` Dockerfiles, and added `tasks/check_base_lists.py`.
- **#56 — Wrong credit removal (23 tasks, 4,068 → 3,932 subtasks)**: Removed **126 duplicate subtasks** across 16 tasks and **10 zero-fix subtasks** that passed on an empty patch across 9 tasks.
- **#57 — Data-leak prevention (3 tasks)**: Pinned `syn`'s `Cargo.lock` (preventing newer `syn 2.x/3.x` sources with answers from entering the registry), pinned `symfony`'s `composer.lock` + PHPUnit `9.6.13`, and pinned `go`'s bootstrap image to `golang:1.17.5-bullseye`.

### 2. Grader, Verifier & Scoring Hardening (PRs #23–#45, #59–#67, #75)
- **#59, #60, #61, #63, #64, #65, #67**: Binary diff `git apply` alignment, `async def test_` pytest discovery, hyphenated pytest `-k` quoting, git diff header timestamp stripping, JerryScript shared timeout budget, Agda corpus listing timeout handling, and 5 timestamp-flaky `webpack` `FileSystemInfo` tests (+ `swesweep_eval.json` count sync).
- **#23, #25, #27, #28, #29, #30, #31, #32, #33, #34, #35, #36, #37, #38, #40, #45**: `selectors.DefaultSelector` above `select()` fd limit, timeout-bounded stdin writes, preserving source permissions when staging, C-quoted Git path restoration, nested JUnit traversal, GoogleTest `notrun` / mixed-tag classification, non-passing duplicate outcome preservation, pytest `INTERNALERROR` partial-report rejection, fail-closed `ReproductionEvaluationSuite` error propagation, git reset/restore abort on failure, declared F2P coverage requirement, and scoring/CLI hardening.
- **#75 + Remaining Issue #74 Fixes (54/100 tasks)**:
  - Reject `n_subtasks <= 0` in `scoring.py` and emit explicit runner/build errors on Go/Cargo non-zero exits (`#75`).
  - Preserve `n_subtasks = len(subtasks)` in `swesweep_grade.py` even when `agent_build_ok` is `False` (preventing silent denominator erasure on build failures).
  - Apply hidden `test.patch` **before** calling `suite.targets(test_diff, env=env)` so env-inspecting suites (`CTestSourceOwnerSuite`, `Z3UnitSuite`, etc.) see newly added tests.
  - Parse headerless `diff --git`, `rename from/to`, and `copy from/to` headers (with C-unquoting) in `touched_files()`, and guard `repo.restore_files()` with `if applied:`.

### 3. Additional Live-Verified MicroVM & Cross-PR Fixes
- **Upstream PR [#76](https://github.com/facebookresearch/swe-sweep/pull/76)**:
  - `gdal`: Explicit `evaluation.visible_timeout = 10800` (prevents 3600s default timeout on ~7,853 autotests).
  - `mypy`: Ignore `mypy.test.testdaemon.DaemonSuite.daemon.test::testDaemonStatusKillRestartRecheck` (socket/PID teardown race on microVMs).
  - `tarantool`: Ignore `app-tap/gh-4983-tnt-e-assert-false-hangs.test.` and `app-tap/clock.test.lua` (reproducible microVM timing/clock failures).
- **Cross-PR fixes discovered via live Oracle & re-grade verification**:
  - `reproduction_evaluation.py`: Refine PR `#30`'s fail-closed check so `outcomes` is discarded on `timed_out`, empty report, all-`error` build failure, or `<runner>`/`<build>`/`<suite>` sentinel errors (preserving PR `#75` crash/compile checks), while keeping populated reports that contain pre-existing ignored per-file/per-test `"error"` entries (e.g., `isomorphic-git`'s 8 ignored broken Jest spec files alongside 329 passing tests, JUnit `<error>` cases, `agda`, `clippy`, `dmd`, `idris`).
  - `go.py`: Pass `-run ^Test` alongside `-check.f` in gocheck targeted runs so unrelated `Example*` functions (e.g., `go-git`'s `ExampleClone`, which calls `log.Fatal` offline) do not abort passing gocheck runs under `#75` + `#30`.
  - `rails`: Ignore order-dependent `actionview::FrozenStringLiteralEnabledViewRenderTest#test_render_with_layout` (20,279/20,280 pass; previously zeroed a 138/138 Oracle run).
  - `symfony`: Ignore 7 `GeneratedConfigTest.testConfig` data sets that assert exact unsorted filesystem `readdir` array order across overlayfs/ext4 (39,876/39,883 pass; restored 148/149 `visible_ok = true`).
  - `trino`: Ignore 3 `TestFlakyTestRetryAnalyzer` self-tests (`testRetrying`, `testRetryingOverriddenTest`, `testRetryingParametricTest`) that intentionally fail/skip on attempt 1 and pass on retry — under PR `#35`'s non-passing duplicate outcome preservation they deterministically report `skipped` (11,267/11,270 pass; all 43/43 subtasks resolved).
  - `arrow` (8) & `opencv` (22): Move `DISABLED_*` GoogleTest `status="notrun"` cases from `passing` to `ignored` (upstream's base lists recorded them as `passed` before PR `#32` reclassified GoogleTest `notrun` as `skipped`).
  - `pulsar` (8) & `aws-cdk` (1): Move 8 TestNG retry self-tests (`DefaultTestRetriesTest`, `RetryAnalyzerTest`, `TestRetrySupport*RetryTest`) and 1 duplicate-title Jest test (`Task throws if WAIT_FOR_TASK_TOKEN is supplied as service integration pattern`) to `ignored` under PR `#35`'s non-passing duplicate outcome preservation.
  - `godot` (1): Ignore `[IP] resolve_hostname` (fails deterministically in offline DNS-isolated containers).
  - `swesweep_grade.py`: Defensive `getattr(config, "source_files", ())` for backward compatibility with minimal test configs; and in `_compare_visible()`, preserve upstream's empty-`base_pass` behavior (`visible_ok = true` on non-timeout `post is None` when `base_pass` is empty, preventing PR `#30` from permanently zeroing the 6 tasks whose pristine whole-suite runner cannot run offline: `datafusion`, `dmd`, `jest`, `oxc`, `phpspreadsheet`, `sunpy`).

---

## Container Images Rebuilt for SSV

Seven tasks carry runtime Dockerfile / lockfile changes relative to upstream `main` and require rebuilt container images:
- `trino` (#54)
- `dart-sdk`, `netty`, `v` (#55)
- `go`, `syn`, `symfony` (#57)

*(Note: `babel` and `dayjs` Dockerfiles from #53 only add a build-time Node 10 HTTP header limit and do not alter existing built images.)*

---

## Automated & Live Verification

- **Unit test suite**: `pytest -q tests/` — **190 passed, 64 subtests passed**
- **Shared-file consistency**: `python3 tasks/check_shared.py tasks` — **100 tasks, 73 shared files** (0 mismatches)
- **Must-pass list integrity**: `python3 tasks/check_base_lists.py tasks` — **100 tasks, 0 with findings** (6 known tasks without a list)
- **Live Oracle verification** (all 7 rebuilt images + all 17 PR `#55` / `#54` / `#53` / `#76` modified tasks, zero-LLM Oracle runs on isolated microVMs):

| Repository | Rebuilt Image? | Subtasks Resolved | `visible_ok` | Regressions | Notes |
|---|---:|---:|---:|---:|---|
| `arrow` | No | `47/47` | `true` | `0` | PR `#32` GoogleTest `DISABLED_*` alignment |
| `aws-cdk` | No | `37/37` | `true` | `0` | PR `#35` duplicate-title Jest alignment |
| `babel` | No | `31/31` | `true` | `0` | PR `#53` + `#54` exact Jest selection |
| `clippy` | No | `76/76` | `true` | `0` | PR `#55` must-pass list |
| `cvc5` | No | `38/38` | `true` | `0` | PR `#55` must-pass list |
| `dart-sdk` | **Yes** (`#55`) | `49/49` | `true` | `0` | PR `#55` `out/lib` + `out/version` symlinks & must-pass |
| `datafusion` | No | `36/36` | `true` | `0` | Empty `base_pass` whole-suite guard |
| `dolphinscheduler` | No | `10/10` | `true` | `0` | PR `#55` must-pass list |
| `duckdb` | No | `107/107` | `true` | `0` | PR `#54` grammar fix + `source_files` |
| `elixir` | No | `47/47` | `true` | `0` | PR `#55` must-pass list |
| `fsharp` | No | `28/28` | `true` | `0` | PR `#53` |
| `gdal` | No | `72/72` | `true` | `0` | PR `#76` `visible_timeout=10800` |
| `go` | **Yes** (`#57`) | `96/97` | `true` | `0` | PR `#57` pinned `go1.17.5` bootstrap |
| `go-git` | No | `22/22` | `true` | `0` | PR `#55` + `go.py` `-run ^Test` fix |
| `godot` | No | `17/17` | `true` | `0` | Offline DNS `[IP] resolve_hostname` alignment |
| `jest` | No | `20/20` | `true` | `0` | Empty `base_pass` whole-suite guard |
| `keycloak` | No | `57/57` | `true` | `0` | PR `#54` + `#55` |
| `modelingtoolkit-jl` | No | `10/10` | `true` | `0` | PR `#53` Julia path slicing |
| `mypy` | No | `91/91` | `true` | `0` | PR `#76` daemon race ignore |
| `netty` | **Yes** (`#55`) | `93/93` | `true` | `0` | PR `#55` `DnsNameResolverTest` + must-pass |
| `nim` | No | `192/192` | `true` | `0` | PR `#55` testament results + must-pass |
| `numpy` | No | `130/131` | `true` | `0` | PR `#53` |
| `opencv` | No | `47/47` | `true` | `0` | PR `#32` GoogleTest `DISABLED_*` alignment |
| `oxc` | No | `6/6` | `true` | `0` | Empty `base_pass` whole-suite guard |
| `pulsar` | No | `19/19` | `true` | `0` | PR `#35` TestNG retry self-test alignment |
| `rails` | No | `138/138` | `true` | `0` | PR `#54` + `#55` (20,279 must-pass) + order-flake fix |
| `ruff` | No | `52/52` | `true` | `0` | PR `#54` + `#55` |
| `swc` | No | `19/19` | `true` | `0` | PR `#54` + `#55` |
| `symfony` | **Yes** (`#57`) | `148/149` | `true` | `0` | PR `#54` + `#55` (39,876 must-pass) + `#57` + `readdir` fix |
| `syn` | **Yes** (`#57`) | `13/13` | `true` | `0` | PR `#55` + `#57` pinned `Cargo.lock` |
| `tarantool` | No | `39/39` | `true` | `0` | PR `#54` + `#56` + `#76` microVM fixes |
| `tokio` | No | `12/12` | `true` | `0` | PR `#55` must-pass list |
| `trino` | **Yes** (`#54`) | `43/43` | `true` | `0` | PR `#54` + `#55` (11,267 must-pass) + `#35` retry self-test fix |
| `v` | **Yes** (`#55`) | `239/239` | `true` | `0` | PR `#55` `structs_input.vv` + must-pass |
| `webpack` | No | `35/35` | `true` | `0` | PR `#67` timestamp flakes + count sync |
