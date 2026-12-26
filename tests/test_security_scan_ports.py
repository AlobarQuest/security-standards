"""The scan's open-port check, against what macOS lsof prints."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

SCAN = Path(__file__).parents[1] / "scripts" / "security-scan.sh"
HEADER = "COMMAND    PID  USER   FD   TYPE DEVICE SIZE/OFF NODE NAME\n"


def _open_to_network(address: str) -> bool:
    found = re.search(r"^open_to_network\(\) \{.*?^\}", SCAN.read_text(), re.MULTILINE | re.DOTALL)
    assert found is not None
    line = f"OrbStack 60493 devon   52u  IPv4 0x1a2b      0t0  TCP {address} (LISTEN)\n"
    ran = subprocess.run(
        ["/bin/bash", "-c", f"{found.group()}\nopen_to_network"],
        input=HEADER + line,
        text=True,
        check=False,
    )
    return ran.returncode == 0


@pytest.mark.parametrize("address", ["*:8000", "0.0.0.0:8000", "[::]:8000"])
def test_a_listener_on_every_address_is_open(address: str) -> None:
    assert _open_to_network(address)


@pytest.mark.parametrize("address", ["127.0.0.1:8000", "[::1]:8000", "100.113.86.21:8000"])
def test_a_listener_on_one_address_is_not(address: str) -> None:
    assert not _open_to_network(address)
