"""
Tests for authentication and security middleware.
Covers API key validation, rate limiting, and PII scrubbing.
"""

import pytest
from unittest.mock import Mock, patch
from gateway.middleware.auth import APIKeyAuthenticator, RateLimiter, PIIScrubber
from gateway.adapters.pii_scrubber import PIIScrubbingAdapter


class TestAPIKeyAuthenticator:
    """Test suite for API key authentication."""

    def setup_method(self):
        """Set up test fixtures."""
        self.auth_keys = {
            "dev-key": {"org": "dev", "tier": "basic", "rate_limit": 20},
            "prod-key": {"org": "prod", "tier": "premium", "rate_limit": 1000},
        }
        self.authenticator = APIKeyAuthenticator(self.auth_keys)

    def test_valid_api_key(self):
        """Test authentication with valid API key."""
        result = self.authenticator.authenticate("dev-key")
        assert result is not None
        assert result["org"] == "dev"
        assert result["tier"] == "basic"

    def test_invalid_api_key(self):
        """Test authentication with invalid API key."""
        with pytest.raises(Exception) as exc_info:
            self.authenticator.authenticate("invalid-key")
        assert "invalid" in str(exc_info.value).lower()

    def test_missing_api_key(self):
        """Test authentication with missing API key."""
        with pytest.raises(Exception) as exc_info:
            self.authenticator.authenticate(None)
        assert "missing" in str(exc_info.value).lower()

    def test_premium_tier_access(self):
        """Test premium tier has higher rate limit."""
        result = self.authenticator.authenticate("prod-key")
        assert result["rate_limit"] == 1000
        assert result["tier"] == "premium"


class TestRateLimiter:
    """Test suite for sliding-window rate limiting."""

    def setup_method(self):
        """Set up test fixtures."""
        self.rate_limiter = RateLimiter(rate_per_minute=10)

    def test_allow_first_request(self):
        """Test first request is allowed."""
        assert self.rate_limiter.is_allowed("user_1") is True

    def test_allow_multiple_requests_within_limit(self):
        """Test multiple requests within limit are allowed."""
        user = "user_1"
        for _ in range(9):
            assert self.rate_limiter.is_allowed(user) is True

    def test_reject_request_over_limit(self):
        """Test request is rejected when over limit."""
        user = "user_1"
        # Fill up the limit
        for _ in range(10):
            self.rate_limiter.is_allowed(user)
        # Next request should be rejected
        assert self.rate_limiter.is_allowed(user) is False

    def test_separate_limits_per_user(self):
        """Test each user has separate rate limit."""
        assert self.rate_limiter.is_allowed("user_1") is True
        assert self.rate_limiter.is_allowed("user_2") is True
        # Fill user_1
        for _ in range(9):
            self.rate_limiter.is_allowed("user_1")
        # user_1 should be limited
        assert self.rate_limiter.is_allowed("user_1") is False
        # user_2 should still have capacity
        assert self.rate_limiter.is_allowed("user_2") is True

    def test_reset_after_window(self):
        """Test rate limit resets after time window."""
        user = "user_1"
        # Fill limit
        for _ in range(10):
            self.rate_limiter.is_allowed(user)
        assert self.rate_limiter.is_allowed(user) is False

        # Mock time passage (would be >60s in production)
        with patch('time.time', return_value=time.time() + 65):
            # After window expires, should allow new requests
            assert self.rate_limiter.is_allowed(user) is True


class TestPIIScrubber:
    """Test suite for PII scrubbing adapter."""

    def setup_method(self):
        """Set up test fixtures."""
        self.scrubber = PIIScrubbingAdapter()

    def test_scrub_email(self):
        """Test email scrubbing."""
        text = "Contact me at john.doe@example.com"
        result = self.scrubber.scrub(text)
        assert "john.doe@example.com" not in result
        assert "[EMAIL]" in result or "***" in result

    def test_scrub_phone_number(self):
        """Test phone number scrubbing."""
        text = "Call me at (555) 123-4567"
        result = self.scrubber.scrub(text)
        assert "555" not in result or "[PHONE]" in result

    def test_scrub_ssn(self):
        """Test SSN scrubbing."""
        text = "My SSN is 123-45-6789"
        result = self.scrubber.scrub(text)
        assert "123-45-6789" not in result

    def test_scrub_credit_card(self):
        """Test credit card scrubbing."""
        text = "Card: 4532-1234-5678-9010"
        result = self.scrubber.scrub(text)
        assert "4532" not in result

    def test_scrub_dict(self):
        """Test scrubbing nested dictionaries."""
        data = {
            "user": "john.doe@example.com",
            "phone": "(555) 123-4567",
            "nested": {
                "ssn": "123-45-6789"
            }
        }
        result = self.scrubber.scrub_dict(data)
        # All PII should be removed
        assert "john.doe@example.com" not in str(result)
        assert "123-45-6789" not in str(result)

    def test_scrub_list(self):
        """Test scrubbing lists."""
        data = [
            "email@example.com",
            "(555) 123-4567"
        ]
        result = self.scrubber.scrub_list(data)
        assert "email@example.com" not in str(result)

    def test_scrub_preserves_non_pii(self):
        """Test non-PII text is preserved."""
        text = "This is a normal message"
        result = self.scrubber.scrub(text)
        assert "normal message" in result

    def test_get_stats(self):
        """Test scrubbing statistics."""
        self.scrubber.scrub("Email: test@example.com and call 555-1234")
        stats = self.scrubber.get_stats()
        assert stats["emails"] > 0
        assert stats["total_redacted"] >= 2


class TestSecurityIntegration:
    """Integration tests for security components."""

    def test_full_authentication_flow(self):
        """Test full authentication and rate limiting flow."""
        keys = {"test-key": {"org": "test", "tier": "basic", "rate_limit": 5}}
        authenticator = APIKeyAuthenticator(keys)
        limiter = RateLimiter(rate_per_minute=5)

        # Authenticate
        result = authenticator.authenticate("test-key")
        assert result is not None

        # Check rate limit
        for i in range(5):
            allowed = limiter.is_allowed("test-key")
            assert allowed is True

        # 6th request should fail
        assert limiter.is_allowed("test-key") is False

    def test_scrubbing_authenticated_request(self):
        """Test PII scrubbing on authenticated requests."""
        scrubber = PIIScrubbingAdapter()

        request_data = {
            "task_id": "task_001",
            "user_email": "john@example.com",
            "user_phone": "(555) 123-4567",
            "instructions": "Analyze sentiment"
        }

        cleaned = scrubber.scrub_dict(request_data)
        assert "john@example.com" not in str(cleaned)
        assert "task_001" in str(cleaned)  # Non-PII preserved
        assert "sentiment" in str(cleaned)


# Helper import for time module in test
import time
