import logging
from devices.base import Device, DeviceStatus
from devices.printer import Printer3D
from devices.lights import SmartLights

log = logging.getLogger(__name__)


class DeviceRegistry:
    """Central registry for all controllable devices."""

    def __init__(self, config: dict):
        self.devices: dict[str, Device] = {}
        if config.get("devices_enabled", False):
            self.register("printer", Printer3D(config))
            self.register("lights", SmartLights(config))
            log.info(
                "Device registry loaded: %s",
                ", ".join(self.devices.keys()),
            )

    def register(self, device_id: str, device: Device) -> None:
        self.devices[device_id] = device

    def execute(self, device_id: str, command: str, args: list[str] | None = None) -> DeviceStatus:
        device = self.devices.get(device_id)
        if not device:
            log.warning("Unknown device: %s", device_id)
            return DeviceStatus.UNAVAILABLE
        if not device.supports(command):
            log.warning("Device '%s' doesn't support '%s'", device_id, command)
            return DeviceStatus.FAILED
        return device.execute_command(command, args or [])

    def parse_and_execute(self, tag: str) -> DeviceStatus:
        """Parse a command tag like '#lights:dim:50' and execute it."""
        device_id, command, args = self.parse_tag(tag)
        return self.execute(device_id, command, args)

    @staticmethod
    def parse_tag(tag: str) -> tuple[str, str, list[str]]:
        """Parse '#device:command:arg1:arg2' into (device_id, command, args)."""
        parts = tag.lstrip("#").split(":")
        device_id = parts[0] if parts else ""
        command = parts[1] if len(parts) > 1 else "on"
        args = parts[2:] if len(parts) > 2 else []
        return device_id, command, args
