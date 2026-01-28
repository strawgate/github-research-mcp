'### Relevant Documentation
- CONTRIBUTING.md
- CODE_OF_CONDUCT.md
- .github/PULL_REQUEST_TEMPLATE.md
- .github/ISSUE_TEMPLATE/module-checklist.md
- [Beats Developer Guide - Contributing](https://www.elastic.co/guide/en/beats/devguide/current/beats-contributing.html)

### First-Timer Traps (Human-Enforced Requirements)

#### Code Style & Patterns
- **[Go] Trap**: Redundant nil checks after error handling. If `err != nil` is checked, don\'t check if the returned object is nil if the function contract guarantees it. (PR #48394)
- **[Go] Trap**: Hardcoding limits in logic. Prefer making limits (like aggregation sizes or timeouts) configurable in the module settings. (PR #46681)
- **[Go] Trap**: Manual timer management in benchmarks. Use `for b.Loop() { ... }` (Go 1.24+) which handles `ResetTimer` and `StopTimer` automatically. (PR #48407)
- **[Python] Trap**: Using `!=` for identity checks. Prefer `is not` for idiomatic Python consistency, especially when combined with `and`. (PR #48394)
- **[Testing] Trap**: Using `assert.NotNil` when the test should stop. Use `require.NotNil` to abort the test immediately if a dependency is missing. (PR #48394)

#### Architecture & Module Design
- **[Metricbeat] Trap**: Inconsistent field naming in MongoDB modules. Ensure fields like `size`, `count`, `avgObjSize` are mapped correctly to their legacy counterparts for cumulative docs. (PR #46681)
- **[OTel] Trap**: Placing translation logic in Beats. OTel translation logic often belongs in the `elastic-agent` repository to avoid duplication and confusion. (PR #48552)
- **[Config] Trap**: Including trailing slashes in Host URIs. Always trim trailing `/` from hostnames in Stack Monitoring or AutoOps configurations to prevent request failures. (PR #48430, #48450)
- **[Docker] Trap**: Using obsolete `version` property in Docker Compose files. Modern Compose spec considers the top-level `version` element obsolete; remove it to avoid CI warnings. (PR #46562, #46856)

#### Documentation
- **[Versioning] Trap**: Missing `{applies_to}` badges. New features or documentation updates MUST include version tags (e.g., ` {applies_to} stack: ga 9.4 `) to indicate when they were introduced. (PR #48218, #48333)
- **[Versioning] Trap**: Incorrect version ranges in docs. Use specific syntax like `ga 9.0.6+` which renders as `9.0+` for clarity in cumulative documentation. (PR #48509, #48510)
- **[Changelog] Trap**: Missing changelog fragments. Every user-facing change requires a YAML fragment in `./changelog/fragments` using the changelog tool. (PR #47709, #48432)

#### Process & Review
- **[Labels] Trap**: Missing `Team:<team>` label. PRs will be flagged by `botelastic` if they lack a team assignment label. (PR #48123, #43084)
- **[Backports] Trap**: Forgetting backport labels. Most bug fixes and enhancements require `backport-active-9` or `backport-8.x` labels for Mergify to handle automated backporting. (PR #48218, #47709)
- **[CLA] Trap**: Unsigned Contributor Agreement. Commits from authors who haven\'t signed the Elastic CLA will be blocked by `cla-checker-service`. (PR #48123)
- **[Drafts] Trap**: Submitting troubleshooting PRs as "Ready for Review". Use Draft mode for CI debugging or "not for merge" experiments to avoid wasting reviewer time. (PR #43084, #41782)

### Quick Reference
[ ] Ensure no redundant nil checks exist after `err != nil`.
[ ] Use `b.Loop()` for Go benchmarks.
[ ] Use `require` instead of `assert` for critical test setup checks.
[ ] Trim trailing slashes from all host URI configurations.
[ ] Remove `version` property from any new Docker Compose files.
[ ] Add `{applies_to}` badges to any new documentation sections.
[ ] Create a changelog fragment in `./changelog/fragments` for user-facing changes.
[ ] Apply the correct `Team:<team>` label to the PR.
[ ] Apply backport labels (`backport-active-9`, etc.) if the fix is for a released version.
[ ] Verify the Elastic CLA is signed for all commit authors.
[ ] Use Draft PRs for CI troubleshooting or work-in-progress.
[ ] Check if OTel translation logic should actually reside in the `elastic-agent` repo.
[ ] Ensure Metricbeat fields follow ECS and naming conventions.
[ ] Use `is not` instead of `!=` in Python scripts.
[ ] Make limits and timeouts configurable rather than hardcoded.'