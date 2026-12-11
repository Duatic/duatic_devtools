# Quick start

## Pre-commit

```yaml
repos:
  - repo: https://github.com/Duatic/duatic_devtools
    rev: <tag>
    hooks:
      # NOTE: These match their underlying hooks, thus have no 'duatic-' prefix, like their commands
      - id: clang-format
      - id: ruff-check
      - id: ruff-format
      # Fully custom hooks
      - id: check-xacro
      - id: format-xacro
```

## CLI

```bash
# Install the hooks, thus the CLI tools
pip install <duatic_devtools_repo>
# clang-format with duatic style
duatic-clang-format [--install-style-file] a.cpp b.hpp c.h
# ruff with duatic rules
duatic-ruff <check|format> [--install-config-file] a.py b.py
# xacro formatting
format-xacro [<args>] a.urdf.xacro b.xacro
# xacro checking
check-xacro [--disable <CODE>] a.urdf.xacro b.xacro
```

# Documentation

| Page | Content |
|---|---|
| [duatic-clang-format](docs/duatic-clang-format.md) | clang-format wrapper with the duatic style |
| [duatic-ruff](docs/duatic-ruff.md) | ruff wrapper with the duatic rules |
| [check-xacro](docs/check-xacro.md) | every check with its **code**, grouped by topic |
| [format-xacro](docs/format-xacro.md) | every formatting rule, number normalisation, attribute order per tag, errors |
