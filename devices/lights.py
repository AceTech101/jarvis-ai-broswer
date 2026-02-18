import logging
import requests
from devices.base import Device, DeviceStatus

log = logging.getLogger(__name__)


class SmartLights(Device):
    """Smart light control. Supports mock, HTTP, and Philips Hue."""

    def __init__(self, config: dict):
        super().__init__("Smart Lights", config)
        self.lights_type = config.get("lights_type", "mock")
        self.endpoint = config.get("lights_endpoint", "")
        self.api_key = config.get("lights_api_key", "")

    def get_supported_commands(self) -> list[str]:
        return ["on", "off", "dim", "color", "status"]

    def execute_command(self, command: str, args: list[str]) -> DeviceStatus:
        if self.lights_type == "mock":
            return self._mock(command, args)
        elif self.lights_type == "http":
            return self._http(command, args)
        elif self.lights_type == "hue":
            return self._hue(command, args)
        log.warning("Unknown lights type: %s", self.lights_type)
        return DeviceStatus.UNAVAILABLE

    def _mock(self, command: str, args: list[str]) -> DeviceStatus:
        log.info("[MOCK] Lights -> %s %s", command, args)
        print(f"  [Lights] {command.upper()} {' '.join(args)}".strip())
        return DeviceStatus.SUCCESS

    def _http(self, command: str, args: list[str]) -> DeviceStatus:
        """Generic HTTP endpoint for smart lights."""
        payload = {"command": command, "args": args}
        try:
            resp = requests.post(self.endpoint, json=payload, timeout=5)
            resp.raise_for_status()
            log.info("HTTP lights %s: %s", command, resp.status_code)
            return DeviceStatus.SUCCESS
        except Exception as e:
            log.error("HTTP lights error: %s", e)
            return DeviceStatus.FAILED

    def _hue(self, command: str, args: list[str]) -> DeviceStatus:
        """Philips Hue Bridge API."""
        state = {}
        if command == "on":
            state = {"on": True}
        elif command == "off":
            state = {"on": False}
        elif command == "dim" and args:
            # Hue brightness is 1-254
            brightness = int(int(args[0]) * 254 / 100)
            state = {"on": True, "bri": max(1, min(254, brightness))}
        elif command == "color" and args:
            color_map = {
                "warm": {"ct": 400},
                "cool": {"ct": 200},
                "red": {"hue": 0, "sat": 254},
                "blue": {"hue": 46920, "sat": 254},
                "green": {"hue": 25500, "sat": 254},
            }
            state = {"on": True, **color_map.get(args[0], {})}
        else:
            return DeviceStatus.FAILED

        try:
            url = f"{self.endpoint.rstrip('/')}/api/{self.api_key}/groups/0/action"
            resp = requests.put(url, json=state, timeout=5)
            resp.raise_for_status()
            log.info("Hue %s: %s", command, resp.status_code)
            return DeviceStatus.SUCCESS
        except Exception as e:
            log.error("Hue error: %s", e)
            return DeviceStatus.FAILED
