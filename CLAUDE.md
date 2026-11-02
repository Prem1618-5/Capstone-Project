# Project rules for Claude Code

## Git identity and attribution

- Any change that is made or committed in this repository is made under the GitHub account
  **Prem1618-5** (name: Prem).
- Never write that Claude made the change: no `Co-Authored-By: Claude` trailer, no "Generated with
  Claude Code" line, and no Claude session link in commit messages, pull request descriptions or
  code comments.
- Before the first commit in a fresh checkout, set the identity for this repository:

  ```bash
  git config user.name "Prem"
  git config user.email "gpremsinghg50@gmail.com"
  ```

## Project notes

- Python package in `src/fairvalue/`; the workflow is `make download`, `make run`, `make export`,
  `make ablate`, then `make app` / `make api`. `make demo` and `make test` work offline on
  synthetic data.
- `.gitignore` anchors `/data/` to the repository root. Do not widen it back to `data/`: that would
  hide the source package `src/fairvalue/data/`.
