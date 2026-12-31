import asyncio

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tft.riot import (
    REGIONS,
    RateLimiter,
    RiotClient,
    RiotKeyError,
    RiotNotFound,
    RiotUnavailable,
)


# ---------------------------------------------------------------- 3.1 routing


def test_region_routing_table():
    expected = {
        "EUW": ("euw1", "europe"),
        "EUNE": ("eun1", "europe"),
        "TR": ("tr1", "europe"),
        "NA": ("na1", "americas"),
        "KR": ("kr", "asia"),
    }
    assert {name: (r.platform, r.regional) for name, r in REGIONS.items()} == expected


# ---------------------------------------------------------------- 3.2 rate limiter


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def test_limiter_101st_request_waits_for_two_minute_window():
    clock = FakeClock()
    limiter = RateLimiter(clock=clock, sleep=clock.sleep)

    async def run():
        for _ in range(100):
            await limiter.acquire()
        assert clock.now == 4.0  # 20 per second: requests 21, 41, 61, 81 each waited a second
        await limiter.acquire()  # 101st: must wait until the first request is 120 s old

    asyncio.run(run())
    assert clock.now == 120.0


def test_limiter_pause_delays_next_request():
    clock = FakeClock()
    limiter = RateLimiter(clock=clock, sleep=clock.sleep)
    limiter.pause(7)
    asyncio.run(limiter.acquire())
    assert clock.now == 7.0


# ---------------------------------------------------------------- 3.3 client against a fake Riot


def make_client(server, **kwargs):
    clock = FakeClock()
    client = RiotClient(
        "test-key",
        base_url=str(server.make_url("/")) + "{host}",
        limiter_factory=lambda: RateLimiter(clock=clock, sleep=clock.sleep),
        **kwargs,
    )
    return client, clock


def run_with_server(handler, test, **client_kwargs):
    """Start a fake Riot server where every request goes to `handler`, then run `test(client, clock)`."""

    async def main():
        app = web.Application()
        app.router.add_route("GET", "/{tail:.*}", handler)
        server = TestServer(app)
        await server.start_server()
        client, clock = make_client(server, **client_kwargs)
        try:
            return await test(client, clock)
        finally:
            await client.close()
            await server.close()

    return asyncio.run(main())


def status_handler(*statuses, body=None, headers=None):
    """Answers with each status in turn (the last one repeats)."""
    calls = []

    async def handler(request):
        calls.append(request)
        status = statuses[min(len(calls), len(statuses)) - 1]
        if status == 200:
            return web.json_response(body if body is not None else {"ok": True})
        return web.Response(status=status, headers=headers or {})

    handler.calls = calls
    return handler


def test_success_sends_key_and_encodes_riot_id():
    handler = status_handler(200, body={"puuid": "p1", "gameName": "Sam Wise", "tagLine": "EUW"})

    async def test(client, clock):
        return await client.account_by_riot_id(REGIONS["EUW"], "Sam Wise", "EÜW")

    result = run_with_server(handler, test)
    assert result["puuid"] == "p1"
    request = handler.calls[0]
    assert request.headers["X-Riot-Token"] == "test-key"
    assert request.path == "/europe/riot/account/v1/accounts/by-riot-id/Sam Wise/EÜW"


def test_rank_uses_platform_host_and_matches_use_regional_host():
    handler = status_handler(200, body=[])

    async def test(client, clock):
        await client.league_entries(REGIONS["NA"], "p1")
        await client.match_ids(REGIONS["NA"], "p1", count=40)
        await client.match(REGIONS["KR"], "KR_123")

    run_with_server(handler, test)
    paths = [r.path for r in handler.calls]
    assert paths == [
        "/na1/tft/league/v1/by-puuid/p1",
        "/americas/tft/match/v1/matches/by-puuid/p1/ids",
        "/asia/tft/match/v1/matches/KR_123",
    ]
    assert handler.calls[1].query["count"] == "40"


@pytest.mark.parametrize("status,error", [(401, RiotKeyError), (403, RiotKeyError), (404, RiotNotFound),
                                          (500, RiotUnavailable), (503, RiotUnavailable)])
def test_error_mapping(status, error):
    async def test(client, clock):
        await client.match(REGIONS["EUW"], "EUW1_1")

    with pytest.raises(error):
        run_with_server(status_handler(status), test)


def test_429_waits_retry_after_then_retries_once():
    handler = status_handler(429, 200, headers={"Retry-After": "3"})

    async def test(client, clock):
        result = await client.match(REGIONS["EUW"], "EUW1_1")
        return result, clock.now

    result, waited = run_with_server(handler, test)
    assert result == {"ok": True}
    assert waited == 3.0 and len(handler.calls) == 2


def test_repeated_429_becomes_unavailable():
    handler = status_handler(429, headers={"Retry-After": "2"})

    async def test(client, clock):
        await client.match(REGIONS["EUW"], "EUW1_1")

    with pytest.raises(RiotUnavailable):
        run_with_server(handler, test)
    assert len(handler.calls) == 2


def test_timeout_becomes_unavailable():
    async def slow(request):
        await asyncio.sleep(1)
        return web.json_response({})

    async def test(client, clock):
        await client.match(REGIONS["EUW"], "EUW1_1")

    with pytest.raises(RiotUnavailable):
        run_with_server(slow, test, timeout=0.1)


def test_unreachable_server_becomes_unavailable():
    async def main():
        client = RiotClient("k", base_url="http://127.0.0.1:9/{host}", timeout=2)
        try:
            await client.match(REGIONS["EUW"], "EUW1_1")
        finally:
            await client.close()

    with pytest.raises(RiotUnavailable):
        asyncio.run(main())
