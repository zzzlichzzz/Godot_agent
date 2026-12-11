"""Bind the process lifetime to the installation, never onefile's extraction root."""
from pathlib import Path

from python.runtime.exe_binding import policy_agent_dir
from python.substrate.deployment.installation import InstallationBusy, lease


def runtime_lease():
    return lease(policy_agent_dir(Path(__file__).resolve().parents[2]))
