import asyncio
import pytest
from src.agent.control import BusyError, Control, exclusive


def test_duplicate_requests_and_exclusive_access():
    control = Control()
    async def run():
        async def operation():
            return "test"
        for _ in range(2):
            assert await control.invoke("key",operation) == "test"
        assert control.calls == 1
    with exclusive(control):
        with pytest.raises(BusyError), exclusive(Control()):
            pytest.fail("Concurrent access")
        asyncio.run(run())
    assert not control.requests
