"""stitch.ps1 and uninstall.ps1: every Docker call goes through Invoke-Docker, so a redirected stderr cannot end the script early."""

from __future__ import annotations

import os
import re

import dupscan
import pytest


def bare_docker_calls(text: str, script: str = "stitch.ps1") -> list[str]:
    """Lines that run `docker` directly: not in a comment, a quoted string, the header block or the helper itself."""
    found, in_block = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("<#"):
            in_block = True
        if in_block:
            in_block = "#>" not in line
            continue
        code = re.sub(r"\"[^\"]*\"|'[^']*'", "''", line)
        code = re.sub(r"(^|\s)#.*", "", code)
        if re.search(r"(?<![\w-])docker\s+\S", code) and "docker @args" not in code:
            found.append(f"{script}:{n}: {line.strip()}")
    return found


@pytest.mark.parametrize("script", ["stitch.ps1", "uninstall.ps1"])
def test_every_docker_call_in_the_windows_scripts_goes_through_the_helper(script):
    path = os.path.join(dupscan.ROOT, script)
    if not os.path.exists(path):
        pytest.skip(f"{script} is not in this image (working-tree QA mounts it)")
    with open(path, encoding="utf-8") as fh:
        bare = bare_docker_calls(fh.read(), script)
    assert not bare, "call Invoke-Docker, not docker (a redirected stderr would end the script):\n" + "\n".join(bare)


def test_the_docker_call_check_sees_a_bare_call_and_ignores_the_rest():
    script = "\n".join(
        [
            "<#",
            "  Saves remembering the docker flags.",
            "#>",
            "function Invoke-Docker { try { docker @args } finally { } }",
            "# `docker images -q` prints nothing",
            "Write-Host 'run docker build now'",
            "Invoke-Docker build -t $image $root",
            "$id = docker ps -a -q",
        ]
    )
    assert bare_docker_calls(script) == ["stitch.ps1:8: $id = docker ps -a -q"]
