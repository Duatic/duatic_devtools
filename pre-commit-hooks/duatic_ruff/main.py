#!/usr/bin/env python3
# Copyright 2026 Duatic AG
#
# Redistribution and use in source and binary forms, with or without modification, are permitted provided that
# the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this list of conditions, and
#    the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions, and
#    the following disclaimer in the documentation and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or
#    promote products derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED
# WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
# PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
# ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
# TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
# HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
# NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.


"""Run ``ruff check`` or ``ruff format`` with the ``ruff.toml`` of this repository's revision.

The command line is the one of ruff: ``duatic-ruff check|format [options] [files]``.

The config is installed together with the hook (see ``data-files`` in pyproject.toml) and used from
there. With ``--install-config-file`` it is also copied into the root of the repository that is being
checked, so that editors and plain ``ruff`` calls use the very same rules.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path

# ruff config file
CONFIG = "ruff.toml"

# Files that only trigger the hook, so that the config is installed or restored on their change
TRIGGERS = (CONFIG, ".pre-commit-config.yaml")

# Without this flag (CLI usage) the config is not installed and an existing ruff.toml is not touched
INSERT_FLAG = "--install-config-file"

# Subcommands of ruff that are supported
SUBCOMMANDS = ("check", "format")


def packaged_config() -> Path:
    """Locate the ``ruff.toml`` that was installed together with this package.

    :returns: path of the installed file, which is the one of the hook's revision
    :rtype: Path
    """
    dist = distribution("duatic-devtools-hooks")
    entry = next(p for p in dist.files or [] if p.name == CONFIG)
    return Path(dist.locate_file(entry))


def main() -> int:
    """Lint the given files with the packaged config, installing it into the root if asked to.

    The first argument is the ruff subcommand (``check`` or ``format``). With
    ``--install-config-file``, the config is put into the working directory (pre-commit runs hooks
    from the repository root). The remaining command line is forwarded to ruff as files and options,
    unless they are only triggers.

    :returns: the exit code of ruff, or 1 if the config was installed or changed, so that the user
        stages it; 2 if ruff cannot be run or the subcommand is missing (nothing is installed then)
    :rtype: int
    """
    subcommand, options = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if subcommand not in SUBCOMMANDS:
        print(
            f"usage: duatic-ruff {{{','.join(SUBCOMMANDS)}}} [--install-config-file] [ruff options] [files]",
            file=sys.stderr,
        )
        return 2

    # The hook environment should provide ruff
    if shutil.which("ruff") is None:
        print("SHOULD NOT HAPPEN: ruff not found on PATH", file=sys.stderr)
        return 2

    changed = False
    config_file = packaged_config()
    if INSERT_FLAG in options:
        source = config_file.read_bytes()
        destination = Path.cwd() / CONFIG
        if changed := (not destination.is_file() or destination.read_bytes() != source):
            destination.write_bytes(source)

    code = 0
    if arguments := [a for a in options if a not in (*TRIGGERS, INSERT_FLAG)]:
        # NOTE: --config also makes ruff ignore a repo's nested configs.
        #       This follows our intent to enforce a common style. It comes last, to win over a user's --config
        command = ["ruff", subcommand, *arguments, "--config", str(config_file)]
        code = subprocess.call(command)

    return code or int(changed)


if __name__ == "__main__":
    sys.exit(main())
