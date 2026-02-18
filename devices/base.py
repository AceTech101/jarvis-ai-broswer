from abc import ABC, abstractmethod
from enum import Enum


class DeviceStatus(Enum):
    SUCCESS = "success"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class Device(ABC):
    """Base class for controllable devices."""

    def __init__(self, name: str, config: dict):
        self.name = name
        self.config = config

    @abstractmethod
    def execute_command(self, command: str, args: list[str]) -> DeviceStatus:
        """Execute a command on this device."""

    @abstractmethod
    def get_supported_commands(self) -> list[str]:
        """Return list of supported command names."""

    def supports(self, command: str) -> bool:
        return command in self.get_supported_commands()
