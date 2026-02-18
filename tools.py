"""Command parser for device control.

Handles both new format (#lights:dim:50) and legacy format (3d_printer-1).
"""

import logging
from devices.registry import DeviceRegistry
from config import load_config

log = logging.getLogger(__name__)

_registry = None


def _get_registry() -> DeviceRegistry:
    global _registry
    if _registry is None:
        _registry = DeviceRegistry(load_config())
    return _registry


def parse_command(command: str) -> None:
    """Parse and execute a device command.

    Supports:
        New format: "printer:on", "lights:dim:50"
        Legacy format: "3d_printer-1", "lights-0"
    """
    command = command.strip().lstrip("#")

    # Convert legacy format (3d_printer-1) to new format (printer:on)
    if "-" in command and ":" not in command:
        device, value = command.rsplit("-", 1)
        device = device.replace("3d_printer", "printer")
        cmd = "on" if value == "1" else "off"
        command = f"{device}:{cmd}"

    tag = f"#{command}"
    registry = _get_registry()
    status = registry.parse_and_execute(tag)
    log.info("Command '%s' -> %s", tag, status.value)
