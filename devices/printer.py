import logging
import requests
from devices.base import Device, DeviceStatus

log = logging.getLogger(__name__)


class Printer3D(Device):
    """3D printer control. Supports mock, OctoPrint, and Moonraker."""

    def __init__(self, config: dict):
        super().__init__("3D Printer", config)
        self.printer_type = config.get("printer_type", "mock")
        self.endpoint = config.get("printer_endpoint", "")
        self.api_key = config.get("printer_api_key", "")

    def get_supported_commands(self) -> list[str]:
        return ["on", "off", "status", "pause", "resume"]

    def execute_command(self, command: str, args: list[str]) -> DeviceStatus:
        if self.printer_type == "mock":
            return self._mock(command, args)
        elif self.printer_type == "octoprint":
            return self._octoprint(command)
        elif self.printer_type == "moonraker":
            return self._moonraker(command)
        log.warning("Unknown printer type: %s", self.printer_type)
        return DeviceStatus.UNAVAILABLE

    def _mock(self, command: str, args: list[str]) -> DeviceStatus:
        log.info("[MOCK] 3D Printer -> %s %s", command, args)
        print(f"  [3D Printer] {command.upper()} {' '.join(args)}".strip())
        return DeviceStatus.SUCCESS

    def _octoprint(self, command: str) -> DeviceStatus:
        """OctoPrint REST API."""
        cmd_map = {
            "pause": ("POST", "/api/job", {"command": "pause", "action": "pause"}),
            "resume": ("POST", "/api/job", {"command": "pause", "action": "resume"}),
            "off": ("POST", "/api/job", {"command": "cancel"}),
            "status": ("GET", "/api/job", None),
        }
        if command not in cmd_map:
            log.warning("OctoPrint: unsupported command '%s'", command)
            return DeviceStatus.FAILED

        method, path, payload = cmd_map[command]
        headers = {"X-Api-Key": self.api_key}
        try:
            url = f"{self.endpoint.rstrip('/')}{path}"
            if method == "POST":
                resp = requests.post(url, json=payload, headers=headers, timeout=5)
            else:
                resp = requests.get(url, headers=headers, timeout=5)
            resp.raise_for_status()
            log.info("OctoPrint %s: %s", command, resp.status_code)
            return DeviceStatus.SUCCESS
        except Exception as e:
            log.error("OctoPrint error: %s", e)
            return DeviceStatus.FAILED

    def _moonraker(self, command: str) -> DeviceStatus:
        """Moonraker (Klipper) API."""
        cmd_map = {
            "pause": "/printer/print/pause",
            "resume": "/printer/print/resume",
            "off": "/printer/print/cancel",
            "status": "/printer/info",
        }
        if command not in cmd_map:
            return DeviceStatus.FAILED

        try:
            url = f"{self.endpoint.rstrip('/')}{cmd_map[command]}"
            resp = requests.post(url, timeout=5)
            resp.raise_for_status()
            log.info("Moonraker %s: %s", command, resp.status_code)
            return DeviceStatus.SUCCESS
        except Exception as e:
            log.error("Moonraker error: %s", e)
            return DeviceStatus.FAILED
