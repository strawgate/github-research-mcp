'### First-Timer Traps (Human-Enforced Requirements)

**Documentation Requirements**
- **`applies_to` syntax**: When documenting version applicability in `fields.yml` and `.md` files, use the documented syntax. Example: `bad` → `version: ga: 9.4.0` in `fields.yml` and `{applies_to}\\`stack: ga 9.4.0\\`\\` in `.md` files. (Source: PR #48334, #48333)
- **Consistent terminology**: Use consistent language for technical terms throughout the documentation. Example: Choose "direct keys" or "direct credentials" and stick to it. (Source: PR #47922)
- **Elaborate on bugs/issues**: Provide thorough explanations for bugs or issues in PR descriptions or linked issues, even if the code fix is self-explanatory. (Source: PR #47774)
- **New script READMEs**: Include a `README` file or comprehensive comments at the beginning of new scripts explaining how to run them. (Source: PR #48493)
- **Changelog updates**: Always add an entry to `./changelog/fragments` for new features or bug fixes, ensuring the `pr` field is correctly formatted. (Source: PR #43933, #48480)

**Code Style and Best Practices (Go-specific)**
- **Error handling**: Wrap errors with context for better diagnosability and avoid double logging. Example: `fmt.Errorf("read %s: %w", filePath, err)`. (Source: PR #47759)
- **Naming conventions**: Adhere to Go naming conventions, especially for initialisms (e.g., `AppID` instead of `ApplicationId`) and use `lowerCamelCase` for local variables. (Source: PR #47759)
- **`gofumpt`**: Run `gofumpt` on new Go files to ensure consistent formatting. (Source: PR #47759)
- **API surface**: Make functions and types unexported if they are not part of the public API to reduce the API surface. (Source: PR #47759)
- **Defensive programming**: Add checks for potentially `nil` values, especially when interacting with external APIs, even if "ideally" they should not be `nil`. (Source: PR #48280)
- **Testing loggers**: In tests, use `logp.NewNopLogger` or `logptest.NewTestingLogger` instead of global loggers. (Source: PR #48445)
- **Go test file naming**: Ensure Go test files follow the `[filename]_test.go` naming convention. (Source: PR #46681)
- **Redundant checks**: Avoid redundant code checks that are already covered by earlier error handling. (Source: PR #48394)

**Architectural Preferences**
- **Separation of concerns**: Logic specific to `elastic-agent` should reside in the `elastic-agent` repository, not in `beats`. (Source: PR #48552)
- **CI resource utilization**: Maximize CPU utilization for faster builds in CI, unless it demonstrably leads to instability (e.g., "Agent Lost" errors). (Source: PR #41033)

**Process Requirements**
- **License verification**: Verify the license of any external code snippets or libraries used. (Source: PR #47759)

### PR Process
- **Commit message format**: The PR title will be used as the commit message title. The "Proposed commit message" section in the PR template should explain "WHAT" (patterns, algorithms, architecture) and "WHY" (rationale, motivation) for the changes. If the title is sufficient, state "See title". (Source: .github/PULL_REQUEST_TEMPLATE.md)
- **PR labels**: Label PRs with one of the following: `Bug`, `Enhancement`, `Breaking change`, `Deprecation`, `Cleanup`, `Docs`. (Source: .github/PULL_REQUEST_TEMPLATE.md)
- **Checklist**: Complete the mandatory checklist in the PR template before submitting. Do not remove any items; strike through those that do not apply. (Source: .github/PULL_REQUEST_TEMPLATE.md)

### Review Expectations
- **Code comments**: Comment code, especially in hard-to-understand areas. (Source: .github/PULL_REQUEST_TEMPLATE.md)
- **Documentation updates**: Make corresponding changes to documentation and default configuration files. (Source: .github/PULL_REQUEST_TEMPLATE.md)
- **Tests**: Add tests that prove the fix is effective or the feature works. Consider using `stresstest.sh` and race detector for stability. (Source: .github/PULL_REQUEST_TEMPLATE.md)

### Quick Reference
[ ] Commit message format: Explain WHAT and WHY in PR description (or "See title")
[ ] PR title format: Descriptive of the change
[ ] Changelog updated (if required): Entry in `./changelog/fragments`
[ ] Docs updated (if required): Consistent terminology, `applies_to` syntax
[ ] Code commented: Hard-to-understand areas explained
[ ] Tests added/updated: Prove effectiveness/functionality
[ ] `gofumpt` run on Go files
[ ] External code licenses verified
'