"""
Security middleware for Social-MoE API.
Handles authentication, rate limiting, and PII scrubbing.
"""

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
import time
import re
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from common.config import get_config


logger = logging.getLogger(__name__)


class APIKeyAuthenticator:
    """API key authentication with multi-key support."""

    def __init__(self, api_keys: dict = None):
        self.config = get_config()
        self.api_keys = api_keys if api_keys is not None else self.config.security.api_keys

    def authenticate(self, api_key_or_request) -> dict:
        """Authenticate by API key string or FastAPI Request object."""
        if hasattr(api_key_or_request, "headers"):
            api_key = api_key_or_request.headers.get("X-API-Key")
        else:
            api_key = api_key_or_request

        if not api_key:
            raise ValueError("Missing API key")

        key_info = self.api_keys.get(api_key)
        if not key_info:
            raise ValueError("Invalid API key")

        return key_info

    async def authenticate_request(self, request: Request) -> dict:
        """Async version for FastAPI middleware use."""
        api_key = request.headers.get("X-API-Key")
        if not api_key and self.config.debug:
            return {"org": "dev", "tier": "free"}
        return self.authenticate(api_key)


class RateLimiter:
    """Sliding window rate limiter."""

    def __init__(self, rate_per_minute: int = 20, requests_per_minute: int = None):
        self.requests_per_minute = requests_per_minute if requests_per_minute is not None else rate_per_minute
        self.requests = defaultdict(list)

    def is_allowed(self, client_id: str) -> bool:
        """Return True if within rate limit, False otherwise."""
        now = time.time()
        window_start = now - 60

        self.requests[client_id] = [
            t for t in self.requests[client_id] if t > window_start
        ]

        if len(self.requests[client_id]) >= self.requests_per_minute:
            return False

        self.requests[client_id].append(now)
        return True


class PIIScrubber:
    """PII scrubbing using regex patterns."""

    # Pattern definitions
    PATTERNS = {
        "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
        "phone": r"\+?1?\d{9,15}",
        "ssn": r"\d{3}-\d{2}-\d{4}",
        "credit_card": r"\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}",
        "name": r"\b[A-Z][a-z]+ [A-Z][a-z]+\b",  # Simple name pattern
    }

    def __init__(self):
        self.compiled_patterns = {
            name: re.compile(pattern)
            for name, pattern in self.PATTERNS.items()
        }

    def scrub(self, text: str) -> str:
        """Scrub PII from text."""
        if not isinstance(text, str):
            return text

        scrubbed = text
        for pii_type, pattern in self.compiled_patterns.items():
            replacement = f"[{pii_type.upper()}_REDACTED]"
            scrubbed = pattern.sub(replacement, scrubbed)

        return scrubbed

    def scrub_dict(self, data: dict) -> dict:
        """Recursively scrub PII from dict."""
        if not isinstance(data, dict):
            return data

        scrubbed = {}
        for key, value in data.items():
            if isinstance(value, str):
                scrubbed[key] = self.scrub(value)
            elif isinstance(value, dict):
                scrubbed[key] = self.scrub_dict(value)
            elif isinstance(value, list):
                scrubbed[key] = [
                    self.scrub(item) if isinstance(item, str)
                    else self.scrub_dict(item) if isinstance(item, dict)
                    else item
                    for item in value
                ]
            else:
                scrubbed[key] = value

        return scrubbed


class SecurityMiddleware:
    """Unified security middleware."""

    def __init__(self):
        self.config = get_config()
        self.authenticator = APIKeyAuthenticator()
        self.rate_limiter = RateLimiter(self.config.security.rate_limit_per_minute)
        self.pii_scrubber = PIIScrubber() if self.config.security.enable_pii_scrubbing else None

    async def process_request(self, request: Request) -> dict:
        """Process request through all security checks."""
        
        # 1. Authenticate
        key_info = await self.authenticator.authenticate(request)
        
        # 2. Rate limit (per API key / org)
        client_id = key_info.get("org", "unknown")
        if not self.rate_limiter.is_allowed(client_id):
            return {
                "authenticated": False,
                "error": "Rate limit exceeded",
            }

        # 3. Log access
        logger.info(f"Request from {client_id} ({key_info.get('tier')})")

        return {
            "authenticated": True,
            "org": key_info.get("org"),
            "tier": key_info.get("tier"),
            "timestamp": time.time()
        }

    def process_input(self, data: dict) -> dict:
        """Process and sanitize input data."""
        if self.pii_scrubber and self.config.security.enable_pii_scrubbing:
            data = self.pii_scrubber.scrub_dict(data)
        
        return data

    def process_output(self, data: dict) -> dict:
        """Process and sanitize output data."""
        # Avoid exposing sensitive info in responses
        if isinstance(data, dict):
            safe_data = data.copy()
            # Remove internal fields
            safe_data.pop("_internal_state", None)
            safe_data.pop("_debug", None)
            return safe_data
        return data
