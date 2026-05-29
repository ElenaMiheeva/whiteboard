/**
 * Commitlint config — проверяет commit-message в pre-commit hook.
 * См. CONTRIBUTING.md §3.
 */
module.exports = {
  extends: ["@commitlint/config-conventional"],
  rules: {
    "subject-case": [2, "never", ["upper-case", "pascal-case"]],
    "header-max-length": [2, "always", 100],
    "type-enum": [
      2,
      "always",
      [
        "feat",
        "fix",
        "chore",
        "refactor",
        "docs",
        "test",
        "perf",
        "style",
        "build",
        "ci",
        "revert",
      ],
    ],
  },
};
