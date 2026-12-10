# Wrapper (`duatic-ruff`)

Runs `ruff check` or `ruff format` with the `ruff.toml` of the hook's revision, so every repository is linted and formatted the same way. It replaces the flake8, pyupgrade, pydocstyle and black hooks.

## What happens

| Step | What happens |
|---|---|
| 1. Install | only with `--install-config-file`: the packaged `ruff.toml` is copied into the **current directory** if it is missing or differs. pre-commit runs hooks from the repository root, so that is where it lands |
| 2. Lint / format | `ruff check ARG... --config <packaged ruff.toml>` or `ruff format ...`, depending on the subcommand; with or without the install flag. A `ruff.toml`, `pyproject.toml`, `setup.cfg` or `.flake8` in the repository is ignored, on purpose, to enforce one common set of rules |

The config is installed together with the package (`data-files` in `pyproject.toml`), so it always
belongs to the same revision as the hook. Editors and plain `ruff` calls in the repository use the
installed file as well.

## Rules

See the comments in [`ruff.toml`](../../ruff.toml) for the selected rules and every ignored one. The line length is 120,
and `ruff format` uses the same file (black-compatible style).

## Command line

```bash
duatic-ruff check|format [--install-config-file] [--fix] FILE...
```

| Option | Meaning |
|---|---|
| `--install-config-file` | install the packaged `ruff.toml` into the current directory (see above) |
| *(anything else)* | forwarded to the ruff subcommand (files and options). `--config <packaged>` is appended last, so a user cannot override it |

| Exit code | Meaning |
|---|---|
| 0 | no findings, config unchanged |
| 1 | the config was installed or changed (stage it), or ruff found problems |
| 2 | `ruff` not found on `PATH`, or no/unknown subcommand |

An existing `ruff.toml` is **overwritten** if `--install-config-file` is passed, and the hook fails once, so stage the file. The second run passes.

## Examples

```bash
# Install the config (first run: exit 1), then lint and fix
duatic-ruff check --install-config-file --fix a.py b.py
# Only lint with the packaged config, without installing it
duatic-ruff check a.py b.py
# Format
duatic-ruff format a.py b.py
```

## The hook (`.pre-commit-hooks.yaml`)

| Hook id | Entry | `files` | Notes |
|---|---|---|---|
| `ruff-check` | `duatic-ruff check --install-config-file` | `\.(py\|pyi\|ipynb)$` plus `^ruff\.toml$` and `^\.pre-commit-config\.yaml$` | `language: python`; `ruff` itself comes from `additional_dependencies` (`git+...ruff-pre-commit`). Scripts without an extension are not linted |
| `ruff-format` | `duatic-ruff format` | *(upstream default)* | does not install the config (`ruff-check` does) |

The ids are the ones of the upstream hooks.
