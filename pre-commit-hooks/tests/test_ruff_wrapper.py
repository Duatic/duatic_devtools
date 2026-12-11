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

"""Smoke tests of `duatic-ruff`: it lints with the packaged `ruff.toml` and installs it on request.

They run the console script of the installed package and are skipped where it is not installed."""

import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    shutil.which("duatic-ruff") is None or shutil.which("ruff") is None,
    reason="duatic-ruff and ruff are not installed",
)

PACKAGED = Path(__file__).resolve().parents[2] / "ruff.toml"


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run `duatic-ruff` in a directory.

    :param cwd: working directory, i.e. the root of the repository that is checked
    :type cwd: Path
    :param *args: the command line
    :type *args: str
    :returns: the finished process, with its output as text
    :rtype: subprocess.CompletedProcess[str]
    """
    return subprocess.run(["duatic-ruff", *args], cwd=cwd, capture_output=True, text=True)


def test_installs_the_config_once_and_fails_only_the_first_time(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")

    first = run(tmp_path, "check", "--install-config-file", "a.py")
    second = run(tmp_path, "check", "--install-config-file", "a.py")

    assert first.returncode == 1 and second.returncode == 0
    assert (tmp_path / "ruff.toml").read_text() == PACKAGED.read_text()


def test_restores_an_edited_config(tmp_path):
    (tmp_path / "ruff.toml").write_text("line-length = 10\n")

    result = run(tmp_path, "check", "--install-config-file", "ruff.toml")

    assert result.returncode == 1
    assert (tmp_path / "ruff.toml").read_text() == PACKAGED.read_text()


def test_without_the_flag_nothing_is_installed(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")

    result = run(tmp_path, "check", "a.py")

    assert result.returncode == 0 and not (tmp_path / "ruff.toml").exists()


def test_uses_the_packaged_rules_not_the_nested_ones(tmp_path):
    # The local config would allow the unused import, the packaged one does not (F401)
    (tmp_path / "ruff.toml").write_text('[lint]\nselect = ["E"]\n')
    (tmp_path / "a.py").write_text("import os\n")

    result = run(tmp_path, "check", "a.py")

    assert result.returncode == 1 and "F401" in result.stdout


def test_format_uses_the_packaged_line_length(tmp_path):
    (tmp_path / "ruff.toml").write_text("line-length = 10\n")
    call = "result = some_function(argument_one, argument_two, argument_three, argument_four)\n"
    (tmp_path / "a.py").write_text(call)

    result = run(tmp_path, "format", "a.py")

    # Fits in 120 columns, so it stays on one line; and nothing is installed by the format hook
    assert result.returncode == 0
    assert (tmp_path / "a.py").read_text() == call
    assert (tmp_path / "ruff.toml").read_text() == "line-length = 10\n"


def test_requires_a_subcommand(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")

    missing = run(tmp_path, "a.py")
    unknown = run(tmp_path, "lint", "a.py")

    assert missing.returncode == 2 and "usage" in missing.stderr
    assert unknown.returncode == 2 and not (tmp_path / "ruff.toml").exists()
