# duatic_devtools

Builds and publishes `.deb` packages from Duatic's source repositories, and contains reusable cross-stack tooling for
developers.

## packaging

Full detail in `packaging/README.md`.

```bash
packaging/workspace/clone_all.sh          # clone the public source repositories
packaging/workspace/verify_isolation.sh   # check none of them can push
packaging/workspace/gen_release_set.sh    # work out the release set and the rosdep mapping
packaging/workspace/build_all.sh          # build in dependency order
packaging/archive/publish_archives.sh     # publish one signed archive root per licensable unit
```

A per-package tag like `<package>/1.0.1` builds and publishes that one package. The
orchestrator rebuilds everything in dependency order, for a new ROS distro, a new Ubuntu release or
a toolchain change.

`ROS_DISTRO_TARGET` and `OS_VERSION` select the build; jazzy and kilted both build today. The ROS
distro ends up in the Debian package name and the Ubuntu release in the archive suite, so one
archive serves every ROS distro built for that Ubuntu.

## formatting

`.pre-commit-config.yaml` defines the hooks every repository runs. Python is linted and formatted by `ruff`
at 120 columns (rules in `ruff.toml`). Line endings are LF and tabs are
replaced by spaces.

This repository exports these hooks with their options in `.pre-commit-hooks.yaml`, so other
repositories reference it in their own `.pre-commit-config.yaml` instead of copying files. Pin an
exact release tag: pre-commit caches each `rev` by name and would not notice a moving tag like `v1`.
`pre-commit autoupdate` moves the pin to the latest release.

```yaml
repos:
  - repo: https://github.com/Duatic/duatic_devtools
    rev: vX.Y.Z  # an exact release tag (from the first one with .pre-commit-hooks.yaml on)
    hooks:
      # General
      - id: check-added-large-files
      - id: check-case-conflict
      - id: check-json
      - id: check-merge-conflict
      - id: check-symlinks
      - id: check-xml
      - id: check-yaml
      - id: end-of-file-fixer
      - id: mixed-line-ending
      - id: trailing-whitespace
      - id: fix-byte-order-marker
      - id: remove-tabs
      - id: codespell
      - id: actionlint
      - id: shellcheck  # needs docker
      - id: hadolint-docker  # needs docker
      # Python and docs
      - id: check-ast
      - id: debug-statements
      - id: ruff-check  # replaces flake8 and pyupgrade
      - id: ruff-format  # replaces black
      - id: pydoclint  # Sphinx docstring sections
      - id: doc8
      # C++ and CMake (the ament hooks need a ROS installation and run on commit only)
      - id: clang-format
      - id: ament_cppcheck
      - id: ament_cpplint
      - id: ament_lint_cmake
```

Every hook ships with entry arguments that enforce the Duatic style (the Python line length, LF line endings, the C++ style).
A repository can still override them by overriding `args` (or `entry`; discouraged) in its own `.pre-commit-config.yaml`.
The header of `.pre-commit-hooks.yaml` shows how.

`CONTRIBUTING.md` covers installing and running pre-commit. CI runs the same configuration through
the pre-commit workflow of `Duatic/ci-workflows`.

`.clang-format` is the C++ style. The `clang-format` hook installs the one of its `rev` into the root
of the repository, then runs clang-format as usual, so editors and plain `clang-format` calls use the
same style. The hook also runs when `.clang-format` or `.pre-commit-config.yaml` change: a `rev` bump
updates the file, and a local edit is reverted. It overwrites an existing `.clang-format` and fails
once when it does, to allow staging the file. The hook always formats with the packaged style, so a
`.clang-format` in a subdirectory is ignored, on purpose, to enforce one common style.

`ruff.toml` holds the Python lint rules and is handled exactly like `.clang-format`: the `ruff-check`
hook installs the one of its `rev` into the repository root (overwriting and failing once, to allow
staging it) and always lints with it, so a `ruff.toml`, `setup.cfg` or `.flake8` of the repository is
ignored. It also replaces the repositories' `pydocstyle` hooks (pep257 convention, no missing-docstring rules).

To change a hook, edit `.pre-commit-config.yaml`, run `pre-commit-hooks/generate_hooks.py` (needs
`pip install -e '.[dev]'`) and commit both files. CI fails if they disagree.

The generator pins the hook's tool to the `rev` for the languages `python`, `golang` and
`docker_image`. Hooks of any other language (e.g. `system`) are currently copied from upstream unpinned, so when contributing
a hook with a new language please add an if-branch in `remote_hook` of `generate_hooks.py`.

## Planned

- docker helper scripts
