"""
PII scrubber adapter for data sanitization.
"""

import re
import logging
from typing import Any, Dict, List, Union


logger = logging.getLogger(__name__)


class PIIScrubbingAdapter:
    """Adapter for scrubbing personally identifiable information from data."""

    # Regex patterns for common PII types
    PATTERNS = {
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "phone_us": r"\b(?:\+?1[-.\s]?)?\(?([0-9]{3})\)?[-.\s]?([0-9]{3})[-.\s]?([0-9]{4})\b|\b\d{3}[-.\s]\d{4}\b",
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "credit_card": r"\b(?:\d{4}[-\s]?){3}\d{4}\b",
        "ip_address": r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b",
        "passport": r"\b[A-Z]{1,2}\d{6,9}\b",
        "name": r"\b[A-Z][a-z]+ [A-Z][a-z]+\b",  # Simple capitalized name pattern
    }

    REDACTION_REPLACEMENTS = {
        "email": "[EMAIL]",
        "phone_us": "[PHONE]",
        "ssn": "[SSN]",
        "credit_card": "[CARD]",
        "ip_address": "[IP]",
        "passport": "[PASSPORT]",
        "name": "[NAME]",
    }

    def __init__(self, patterns: Dict[str, str] = None):
        """Initialize with optional custom patterns."""
        if patterns:
            self.PATTERNS.update(patterns)

        self.compiled_patterns = {
            key: re.compile(pattern, re.MULTILINE)
            for key, pattern in self.PATTERNS.items()
        }
        self._stats = {"emails": 0, "phones": 0, "ssns": 0, "total_redacted": 0}

    def scrub_string(self, text: str) -> str:
        """Scrub PII from a single string."""
        if not isinstance(text, str):
            return text

        scrubbed = text
        for pii_type, pattern in self.compiled_patterns.items():
            replacement = self.REDACTION_REPLACEMENTS.get(pii_type, f"[{pii_type.upper()}]")
            matches = pattern.findall(scrubbed)
            if matches:
                count = len(matches)
                scrubbed = pattern.sub(replacement, scrubbed)
                self._stats["total_redacted"] += count
                if pii_type == "email":
                    self._stats["emails"] += count
                elif pii_type == "phone_us":
                    self._stats["phones"] += count
                elif pii_type == "ssn":
                    self._stats["ssns"] += count

        return scrubbed

    def scrub(self, data: Union[str, Dict, List]) -> Union[str, Dict, List]:
        """Scrub PII with type detection."""
        if isinstance(data, str):
            return self.scrub_string(data)
        elif isinstance(data, dict):
            return self.scrub_dict(data)
        elif isinstance(data, (list, tuple)):
            return self.scrub_list(data)
        return data

    def get_stats(self) -> Dict:
        """Return accumulated scrubbing statistics."""
        return dict(self._stats)

    def scrub_list(self, items: List) -> List:
        """Scrub PII from a list."""
        return [
            self.scrub_string(item) if isinstance(item, str) else
            self.scrub_dict(item) if isinstance(item, dict) else
            self.scrub_list(item) if isinstance(item, list) else
            item
            for item in items
        ]

    def scrub_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively scrub PII from a dictionary."""
        if not isinstance(data, dict):
            return data

        scrubbed = {}
        for key, value in data.items():
            if isinstance(value, str):
                scrubbed[key] = self.scrub_string(value)
            elif isinstance(value, dict):
                scrubbed[key] = self.scrub_dict(value)
            elif isinstance(value, (list, tuple)):
                scrubbed[key] = self.scrub_list(value)
            else:
                scrubbed[key] = value

        return scrubbed

