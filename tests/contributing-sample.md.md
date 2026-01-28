'# Contributing to Beats: The AI Agent Guide

This guide is specifically designed for AI coding agents and high-level contributors. It focuses on the "unwritten rules" and "first-timer traps"—requirements that pass automated linting and testing but are frequently caught during human review.

## Relevant Documentation
Before contributing, please familiarize yourself with the following existing guides:
- **CODE_OF_CONDUCT.md**: Community standards and behavior.
- **CONTRIBUTING.md**: High-level contribution overview and links to the Beats Developer Guide.
- **.github/PULL_REQUEST_TEMPLATE.md**: Mandatory checklist and description requirements for all PRs.
- **.github/ISSUE_TEMPLATE/**: Specific templates for bugs, features, and flaky tests.
- **Beats Developer Guide**: Comprehensive technical documentation (linked in CONTRIBUTING.md).

---

## First-Timer Traps (Human-Enforced Requirements)

The following requirements are mined from thousands of PR reviews. They represent the patterns maintainers prefer but do not (or cannot) enforce via automated tooling.

### Code Style & Go Patterns

**[Go] Defensive Nil Checks**: Even if an error is handled, maintainers often prefer explicit nil checks on returned pointers if the function comes from an external library or a complex internal module. `if err != nil { return err }` is often followed by `if res == nil { return fmt.Errorf(...) }`. (PR #48280, #48394)

**[Go] Redundant Logic Guards**: Avoid adding "mechanic" nil checks or length checks if the preceding logic already guarantees the state. For example, checking `if len(slice) > 0` before a loop that won\'t run on an empty slice is discouraged. (PR #48394)

**[Go] Error Check Suppression**: If you must ignore an error, do not just use `_ = func()`. You must add a `//nolint:errcheck` comment with a clear explanation of why the error is safe to ignore. (PR #46681)

**[Go] Counter Naming Convention**: The `_total` suffix in metric names is strictly reserved for counters. If you are naming a gauge or an interval metric, avoid this suffix. `httpjson_interval_pages_total` → `httpjson_interval_pages`. (PR #36169)

**[Go] Unsafe Pointer Usage**: Modules interacting with system APIs (like `winlogbeat/sys`) have strict rules regarding `unsafe.Pointer`. Ensure you are following Go\'s pointer alignment and safety rules to avoid garbage collector issues. (PR #36650)

**[Go] Context Status Access**: Avoid direct access to `v2.Context.StatusReporter` in standalone Beats. Use the `UpdateStatus` method instead to ensure compatibility with both standalone and Agent-managed modes. (PR #48076)

**[Python] Idiomatic Comparisons**: In scripts (like `docs_collector.py`), prefer `!=` over `is not` for string comparisons. While `is not` works for singletons, `!=` is the standard for value comparison in the Beats codebase. (PR #48394)

### Architecture & Module Design

**[Arch] Cross-Repo Code Location**: Translation logic for OTel or shared Agent components often belongs in the `elastic-agent` repository rather than `beats`. If you find yourself duplicating logic found in `elastic-agent`, it\'s a sign the code should be moved or imported. (PR #48552)

**[Arch] Parallel Build Limits**: When modifying `magefile` or `Makefile` targets, do not spawn an unlimited number of parallel processes. Excessive parallelization (e.g., `n` processes where `n` is CPU cores) has been known to cause "Agent Lost" errors in Buildkite CI due to resource exhaustion. Aim for `n/2`. (PR #41033)

**[Arch] Hardcoded vs. Configurable Limits**: Security-sensitive limits (like max decoding length for Prometheus remote write) should always be configurable in the module\'s `config.go` rather than hardcoded as constants. (PR #46681, #48361)

**[Arch] Registry Migration**: When changing how state is stored (e.g., in Filebeat), ensure you provide a migration path for the `registrar`. Maintainers will reject changes that break existing state files without a clear upgrade path. (PR #36650)

**[Arch] Feature Flagging**: New experimental features should be guarded by feature flags in `libbeat/common/features`. This allows them to be merged into `main` without being enabled by default in releases. (PR #41903)

### Documentation & Metadata

**[Docs] Cumulative Documentation Phrasing**: When updating `fields.yml`, use specific phrasing for fields that have changed names in previous versions. Example: "In versions before X.Y.Z, this field is called `old.field.name`." (PR #46681)

**[Docs] applies_to Syntax**: The `applies_to` badges in documentation have a strict syntax for version ranges. Use `stack: 8.10.0 - 9.1.0` rather than informal descriptions. (PR #48518)

**[Docs] Trailing Slashes in URIs**: Configuration examples for Elasticsearch or Kibana hosts should never include a trailing slash. Maintainers prefer internal trimming logic, but the documentation must show the clean URI. `http://localhost:9200/` → `http://localhost:9200`. (PR #48450)

**[Docs] Default Value Documentation**: If a configuration setting has a default value, it must be explicitly stated in the `_meta/config/*.yml.tmpl` files and the corresponding `.asciidoc` documentation. (PR #44931)

**[Docs] Index Naming Restrictions**: Data stream and index names must follow strict Elasticsearch naming conventions. Avoid characters like `\\`, `/`, `*`, `?`, `"`, `<`, `>`, `|`, space, `,`, or `#`. (Heartbeat docs)

**[Docs] Field Release Status**: Every new field in `fields.yml` must have a `release` property (e.g., `ga`, `beta`, `experimental`). Omitting this is a common review blocker. (PR #46681)

### Testing & CI

**[Test] Early Abort with require**: In Go tests, use the `github.com/stretchr/testify/require` package for nil checks and critical setup. Use `require.NotNil(t, obj)` instead of `assert.NotNil` if the rest of the test depends on `obj` being non-nil. (PR #48394)

**[Test] Stress Testing**: For concurrency-heavy changes, maintainers expect you to have run the `script/stresstest.sh` utility. Mentioning this in your PR description significantly speeds up approval. (PR Template)

**[Test] Docker Environment Consistency**: Integration tests using `docker-compose` must remove the obsolete `version` property from the YAML files to avoid noise in CI logs. (PR #46856)

**[Test] Flaky Test Attribution**: If you are fixing a flaky test, you must link the specific issue from the `.github/ISSUE_TEMPLATE/flaky-test.md` in your PR description. (PR #35138)

**[Test] Golden File Updates**: If your change modifies the output format of a Beat, you must update the "golden files" in the module\'s `testdata` directory. Reviews will fail if the `go test -update` command hasn\'t been run. (PR #46681)

### Process & PR Workflow

**[Process] Backport Labels**: PRs that fix bugs or security vulnerabilities **must** have backport labels (e.g., `backport-8.19`, `backport-active-9`). If you are unsure, add `backport-active-all`. (PR #48123, #47709)

**[Process] Team Attribution**: Every PR must have a `Team:<team-name>` label. If you don\'t know the team, use `needs_team` and a maintainer will assign it. PRs without team labels are often ignored by automated triage. (PR #48123, #43084)

**[Process] Changelog Fragments**: Do not manually edit `CHANGELOG.asciidoc`. Use the [changelog tool](https://github.com/elastic/elastic-agent-changelog-tool) to create a YAML fragment in `./changelog/fragments`. (PR #48450, #48361)

**[Process] Draft PRs for Debugging**: If you are opening a PR to trigger CI for debugging purposes (e.g., testing a fix for "no such host"), you must mark it as a **Draft** and include "Debug" or "Draft" in the title. (PR #43084)

**[Process] CLA Signing**: The Contributor License Agreement (CLA) check is mandatory. If the `cla-checker-service` fails, your PR cannot be merged, regardless of approvals. (PR #48123)

**[Process] PR Title Prefixing**: Use conventional commit-style prefixes in PR titles (e.g., `feat:`, `fix:`, `docs:`, `chore:`). For backports, the automated tool will add the version prefix, but for manual PRs, consistency is key. (PR #46856)

---

## Quick Reference Checklist

- [ ] **Defensive Coding**: Did I add nil checks for pointers returned by external libraries?
- [ ] **Metric Naming**: Did I avoid using `_total` for non-counter metrics?
- [ ] **Error Handling**: Did I provide an explanation for every `//nolint:errcheck`?
- [ ] **Build Safety**: If I modified build scripts, did I limit parallel processes to `n/2`?
- [ ] **URI Formatting**: Are all host URIs in my config examples free of trailing slashes?
- [ ] **Metadata**: Does every new field in `fields.yml` have a `release` status?
- [ ] **Documentation**: Did I use the correct `applies_to` syntax for version ranges?
- [ ] **Testing**: Did I use `require.NotNil` for critical test dependencies?
- [ ] **Golden Files**: Did I run `go test -update` if my output format changed?
- [ ] **Labels**: Does my PR have a `Team:<team>` label and appropriate `backport-` labels?
- [ ] **Changelog**: Did I use the changelog tool to create a fragment instead of editing the main file?
- [ ] **Docker**: Did I remove the `version` property from any new or modified `docker-compose.yml` files?
- [ ] **Standalone Compatibility**: Did I avoid direct access to `StatusReporter` in favor of `UpdateStatus`?
- [ ] **Configurability**: Are my new security limits configurable instead of hardcoded?
- [ ] **CLA**: Have I signed the Elastic Contributor Agreement?'