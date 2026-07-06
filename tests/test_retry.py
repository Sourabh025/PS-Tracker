"""tests/test_retry.py - Tests for retry utilities."""
from __future__ import annotations

import asyncio
import pytest

from utils.retry import retry_async, with_retry
from exceptions import RetryExhaustedError


class TestRetryAsync:

    @pytest.mark.asyncio
    async def test_succeeds_on_first_attempt(self):
        """Should return result without retrying."""
        call_count = 0

        async def ok():
            nonlocal call_count
            call_count += 1
            return "success"

        result = await retry_async(ok, max_attempts=3, base_delay=0.01)
        assert result == "success"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure(self):
        """Should retry and succeed on third attempt."""
        call_count = 0

        async def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("fail")
            return "success"

        result = await retry_async(
            flaky, max_attempts=3, base_delay=0.01, label="flaky_test"
        )
        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_after_max_attempts(self):
        """Should raise RetryExhaustedError after all attempts fail."""
        async def always_fail():
            raise RuntimeError("permanent failure")

        with pytest.raises(RetryExhaustedError):
            await retry_async(
                always_fail, max_attempts=2, base_delay=0.01
            )

    @pytest.mark.asyncio
    async def test_uses_explicit_delay_list(self):
        """Should use the provided delay list instead of exponential."""
        fired_delays = []
        original_sleep = asyncio.sleep

        async def mock_sleep(delay):
            fired_delays.append(delay)

        call_count = 0

        async def two_fails():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("x")
            return "ok"

        # Patch asyncio.sleep temporarily
        import utils.retry as retry_mod
        old_sleep = retry_mod.asyncio.sleep
        retry_mod.asyncio.sleep = mock_sleep
        try:
            await retry_async(two_fails, delays=[0.1, 0.2], max_attempts=3)
        finally:
            retry_mod.asyncio.sleep = old_sleep

        assert fired_delays == [0.1, 0.2]

    @pytest.mark.asyncio
    async def test_exception_filter(self):
        """Should only retry on specified exception types."""
        call_count = 0

        async def raises_value_error():
            nonlocal call_count
            call_count += 1
            raise TypeError("type error — not retried")

        with pytest.raises(RetryExhaustedError):
            await retry_async(
                raises_value_error,
                max_attempts=3,
                base_delay=0.01,
                exceptions=(TypeError,),
            )
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_decorator_with_retry(self):
        """@with_retry decorator should behave like retry_async."""
        call_count = 0

        @with_retry(max_attempts=3, base_delay=0.01)
        async def decorated():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise Exception("x")
            return "done"

        result = await decorated()
        assert result == "done"
        assert call_count == 2
