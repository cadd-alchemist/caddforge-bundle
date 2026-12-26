"""Check a compatible producer update with one installed conformance client."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

# A third party using only public contracts. Install into separate search roots
# so a stale package cannot be mistaken for the replacement.
EXAMPLE = """
from caddforge.config import BaseConfig
from caddforge.host import Capabilities, HostSpec, Requirements

class Config(BaseConfig):
    count: int = 1

class Plugin:
    section = "example"
    name = "bundle-check"
    config_cls = Config
    workflow_cls = object
    input_ports = ()
    output_ports = ()
    host_spec = HostSpec(editable=tuple(Config.__annotations__), requirements=Requirements(planning=(),local=()),
        setup=Capabilities(),execution=Capabilities(),results=Capabilities())
"""


def verify_upgrade() -> None:
    """Run the unchanged standard client in the full installed environment."""
    from caddforge.host.conformance import Client, check_descriptor

    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        search = directory / "installed"
        client = Client(
            sys.executable,
            dict(
                os.environ,
                CADDFORGE_HOST_ROOT=str(directory / "host"),
                PYTHONPATH=str(search),
            ),
        )
        name = "example/bundle-check"
        if any(tool["id"] == name for tool in client.call("catalog")["tools"]):
            raise ValueError("The fixture must be new to the installation")
        for n in [1, 2]:
            root = directory / str(n)
            root.mkdir()
            (root / "pyproject.toml").write_text(f"""
[build-system]
requires=["hatchling"]
build-backend="hatchling.build"
[project]
name="example-bundle-producer"
version="{n}"
dependencies=["caddforge-core>=0.21.0"]
[project.entry-points."caddforge.tools"]
example="example_bundle_producer:Plugin"
[tool.hatch.build.targets.wheel]
include=["example_bundle_producer.py"]
""")
            code = EXAMPLE
            if n == 2:
                code = code.replace(
                    "count: int = 1", "count: int = 2\n    label: str = 'new'"
                )
                search.rename(directory / "previous")
            (root / "example_bundle_producer.py").write_text(code)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "--isolated",
                    "install",
                    "--quiet",
                    "--no-build-isolation",
                    "--no-index",
                    "--no-deps",
                    "--target",
                    str(search),
                    str(root),
                ],
                check=True,
                cwd=root,
            )
            tool = check_descriptor(client, name)
            if tool["defaults"]["count"] != n or (
                "label" in tool["spec"]["editable"]
            ) != (n == 2):
                raise ValueError(
                    "The client did not see the updated defaults and fields"
                )


if __name__ == "__main__":
    verify_upgrade()
