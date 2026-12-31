import asyncio
import json
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tft.ddragon import FILES, IconsUnavailable, StaticData, norm_id, pretty_id

FIXTURES = Path(__file__).parent / "fixtures" / "ddragon"
VERSION = "16.24.1"


def fixture_files():
    return {kind: json.loads((FIXTURES / f"{name}.json").read_text()) for kind, name in FILES.items()}


@pytest.fixture
def static(tmp_path):
    data = StaticData(cache_dir=tmp_path)
    data.load(VERSION, fixture_files())
    return data


# ---------------------------------------------------------------- IDs


@pytest.mark.parametrize("a,b", [
    ("TFT19_Ziggs", "DA_Ziggs19"),
    ("TFT19_Ahri", "DA_19_Ahri"),
    ("TFT_Item_InfinityEdge", "DA_InfinityEdge"),
    ("TFT19_Augment_AimHigh", "DA_19_AimHigh"),
    ("TFT19_Zeri_UniqueTrait", "DA_Zeri19_UniqueTrait"),
    ("Set19_Arcanist", "DA_Arcanist19"),
])
def test_norm_id_matches_match_and_ddragon_styles(a, b):
    assert norm_id(a) == norm_id(b)


@pytest.mark.parametrize("raw,pretty", [
    ("TFT19_Foo", "Foo"),
    ("TFT19_BrandNewChamp", "Brand New Champ"),
    ("TFT_Item_SomeNewItem", "Some New Item"),
    ("DA_Mystery19", "Mystery"),
])
def test_pretty_id(raw, pretty):
    assert pretty_id(raw) == pretty


# ---------------------------------------------------------------- lookups from real (trimmed) Data Dragon files


def test_lookups_with_match_style_ids(static):
    assert static.name("champion", "TFT19_Ahri") == "Ahri"
    assert static.cost("TFT19_Ahri") == 4
    assert static.cost("TFT19_Kennen") == 1
    assert static.name("trait", "TFT19_Arcanist") == "Arcanist"
    assert static.name("item", "TFT_Item_InfinityEdge") == "Infinity Edge"
    assert static.name("augment", "TFT19_Augment_AimHigh") == "Aim High"


def test_champion_uses_square_icon(static):
    assert static.lookup("champion", "TFT19_Ahri").image == "img/tft-champion/DA_19_Ahri.png"


def test_unknown_ids_get_readable_names_and_no_icon(static):
    assert static.name("champion", "TFT19_Foo") == "Foo"
    assert static.cost("TFT19_Foo") is None
    assert static.icon_path("champion", "TFT19_Foo") is None


def test_queue_labels(static):
    assert [static.queue_label(q) for q in (1100, 1090, 1160, 1220, 3000)] == [
        "Ranked", "Normal", "Double Up", "Tocker's Trials", "Custom"]
    assert static.queue_label(1130) == "Hyper Roll"  # not in this set's file: built-in fallback
    assert static.queue_label(424242) == "TFT"


# ---------------------------------------------------------------- icon cache


def run_with_icon_server(static, handler, test):
    async def main():
        app = web.Application()
        app.router.add_route("GET", "/{tail:.*}", handler)
        server = TestServer(app)
        await server.start_server()
        static.base_url = str(server.make_url("")).rstrip("/")
        try:
            return await test()
        finally:
            await static.close()
            await server.close()

    return asyncio.run(main())


def test_icon_downloads_once_then_reads_from_disk(static):
    calls = []

    async def handler(request):
        calls.append(request.path)
        return web.Response(body=b"PNGDATA")

    async def test():
        first = await static.icon("champion", "TFT19_Ahri")
        second = await static.icon("champion", "TFT19_Ahri")
        return first, second

    first, second = run_with_icon_server(static, handler, test)
    assert first == second == b"PNGDATA"
    assert calls == [f"/cdn/{VERSION}/img/tft-champion/DA_19_Ahri.png"]
    assert static.icon_path("champion", "TFT19_Ahri").read_bytes() == b"PNGDATA"


def test_missing_icon_returns_none_and_is_not_retried(static):
    calls = []

    async def handler(request):
        calls.append(request.path)
        return web.Response(status=404)

    async def test():
        return [await static.icon("item", "TFT_Item_InfinityEdge") for _ in range(2)]

    assert run_with_icon_server(static, handler, test) == [None, None]
    assert len(calls) == 1


def test_unreachable_icon_server_raises(static):
    static.base_url = "http://127.0.0.1:9"

    async def test():
        try:
            await static.icon("champion", "TFT19_Ahri")
        finally:
            await static.close()

    with pytest.raises(IconsUnavailable):
        asyncio.run(test())


def test_refresh_failure_keeps_old_data(static):
    static.base_url = "http://127.0.0.1:9"

    async def test():
        try:
            return await static.refresh()
        finally:
            await static.close()

    assert asyncio.run(test()) is False
    assert static.version == VERSION and static.name("champion", "TFT19_Ahri") == "Ahri"
