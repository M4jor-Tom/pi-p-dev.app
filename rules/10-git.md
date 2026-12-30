## Git

Commit format: `<type>[(scope)][!]: <description>`, with the body and footers
separated by a blank line.

Types: `feat` (MINOR) · `fix` (PATCH) · `refactor` · `test` · `docs` · `ci` ·
`chore` · `perf` · `build`.
Breaking change: `!` after the type/scope **or** a `BREAKING CHANGE:` footer
(MAJOR, case-sensitive).
Reference: <https://www.conventionalcommits.org/en/v1.0.0/>

Gitflow: create `feat/*`, `fix/*`, `release/*` branches from `develop`, merge
into `main` at release; use `--ff-only` if the Git repository has fewer than
4 developers.
