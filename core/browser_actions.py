"""Pydantic models for browser agent actions — strict validation."""

from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional, Union


class ClickAction(BaseModel):
    type: Literal["click"] = "click"
    selector: str = Field(..., description="CSS selector of element to click")
    description: str = Field("", description="What this click does")


class TypeAction(BaseModel):
    type: Literal["type"] = "type"
    selector: str = Field(..., description="CSS selector of input field")
    text: str = Field(..., description="Text to type")
    press_enter: bool = Field(False, description="Press Enter after typing")


class ScrollAction(BaseModel):
    type: Literal["scroll"] = "scroll"
    direction: Literal["up", "down", "top", "bottom"] = "down"
    pixels: int = Field(500, description="Pixels to scroll")


class NavigateAction(BaseModel):
    type: Literal["navigate"] = "navigate"
    url: str = Field(..., description="URL to navigate to")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v


class ExtractAction(BaseModel):
    type: Literal["extract"] = "extract"
    selector: Optional[str] = Field(None, description="CSS selector (or body)")
    question: Optional[str] = Field(None, description="What to extract")


class FinishAction(BaseModel):
    type: Literal["finish"] = "finish"
    reason: str = Field(..., description="Why the task is complete")
    success: bool = True
    data: Optional[dict] = None


class NeedsConfirmationAction(BaseModel):
    type: Literal["needs_confirmation"] = "needs_confirmation"
    reason: str = Field(..., description="Why confirmation is needed")
    pending_action: dict = Field(..., description="The action that needs approval")


BrowserAction = Union[
    ClickAction, TypeAction, ScrollAction, NavigateAction,
    ExtractAction, FinishAction, NeedsConfirmationAction
]

ACTION_TYPES = {
    "click": ClickAction,
    "type": TypeAction,
    "scroll": ScrollAction,
    "navigate": NavigateAction,
    "extract": ExtractAction,
    "finish": FinishAction,
    "needs_confirmation": NeedsConfirmationAction,
}


def parse_action(action_dict: dict) -> BrowserAction:
    """Parse and validate an action dict into a typed model."""
    action_type = action_dict.get("type", "")
    model = ACTION_TYPES.get(action_type)
    if not model:
        raise ValueError(f"Unknown action type: {action_type}")
    return model(**action_dict)
