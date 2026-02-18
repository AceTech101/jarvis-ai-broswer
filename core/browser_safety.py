"""Browser agent safety validator — blocks dangerous actions."""

import re
import logging

log = logging.getLogger(__name__)

# Keywords in buttons/links that suggest dangerous actions
DANGEROUS_CLICK_KEYWORDS = [
    "buy", "purchase", "checkout", "pay now", "place order", "complete order",
    "delete", "remove", "erase", "unsubscribe",
    "send", "post", "publish", "submit", "tweet", "reply",
    "confirm purchase", "add to cart",
]

# Input fields that should never be automated
DANGEROUS_INPUT_PATTERNS = [
    "password", "passwd", "creditcard", "card-number", "card_number",
    "cvv", "cvc", "ssn", "social-security",
]

# Domains where extra caution is needed
SENSITIVE_DOMAINS = [
    "paypal.com", "venmo.com", "zelle.com", "cashapp.com",
    "amazon.com/buy", "amazon.com/gp/buy",
    "chase.com", "wellsfargo.com", "bankofamerica.com",
    "mail.google.com/mail/u/0/#compose",  # composing emails
]


class BrowserSafetyValidator:
    """Validates browser actions for safety before execution."""

    def validate(self, action: dict, context: dict) -> tuple[bool, str]:
        """
        Check if an action is safe to execute.
        Returns (is_safe, reason). If not safe, reason explains why.
        """
        action_type = action.get("type", "")

        if action_type == "click":
            return self._check_click(action, context)
        elif action_type == "type":
            return self._check_type(action, context)
        elif action_type == "navigate":
            return self._check_navigate(action, context)
        elif action_type in ("scroll", "extract", "finish"):
            return True, ""

        return True, ""

    def _check_click(self, action: dict, context: dict) -> tuple[bool, str]:
        desc = (action.get("description", "") + " " + action.get("selector", "")).lower()
        text = action.get("text", "").lower() if "text" in action else ""
        combined = desc + " " + text

        for keyword in DANGEROUS_CLICK_KEYWORDS:
            if keyword in combined:
                log.warning("Blocked click: keyword '%s' in '%s'", keyword, combined[:80])
                return False, f"Blocked: click contains dangerous keyword '{keyword}'"

        # Check if on sensitive domain
        url = context.get("url", "").lower()
        for domain in SENSITIVE_DOMAINS:
            if domain in url:
                log.warning("Blocked click on sensitive domain: %s", domain)
                return False, f"Blocked: clicking on sensitive domain ({domain})"

        return True, ""

    def _check_type(self, action: dict, context: dict) -> tuple[bool, str]:
        selector = action.get("selector", "").lower()
        name = action.get("name", "").lower() if "name" in action else ""
        text = action.get("text", "")

        # Block password fields
        for pattern in DANGEROUS_INPUT_PATTERNS:
            if pattern in selector or pattern in name:
                log.warning("Blocked type into dangerous field: %s", pattern)
                return False, f"Blocked: cannot type into {pattern} field"

        # Block credit card numbers
        digits_only = re.sub(r'\D', '', text)
        if len(digits_only) >= 13 and len(digits_only) <= 19:
            log.warning("Blocked: text looks like credit card number")
            return False, "Blocked: text looks like a credit card number"

        # Block SSN
        if re.match(r'^\d{3}-?\d{2}-?\d{4}$', text):
            log.warning("Blocked: text looks like SSN")
            return False, "Blocked: text looks like a Social Security Number"

        return True, ""

    def _check_navigate(self, action: dict, context: dict) -> tuple[bool, str]:
        url = action.get("url", "").lower()

        if url.startswith("file://"):
            return False, "Blocked: cannot navigate to file:// URLs"

        if url.startswith("javascript:"):
            return False, "Blocked: cannot execute javascript: URLs"

        return True, ""
