"""Loads the real bot with every cog (without logging in to Discord) and runs a few commands."""

import asyncio

import bot as bot_module
from cogs.tft import NOT_SET_UP

from conftest import FakeGuild, FakeInteraction, user


def find(bot, qualified_name):
    return next(c for c in bot.tree.walk_commands() if c.qualified_name == qualified_name)


def with_loaded_bot(test, monkeypatch):
    """Load every cog the way setup_hook does (minus syncing), run `test(bot)`, then shut down."""
    monkeypatch.delenv("RIOT_API_KEY", raising=False)

    async def main():
        async with bot_module.FriendlyBot() as friendly:  # sets the client up without logging in
            for cog in bot_module.COGS:
                await friendly.load_extension(cog)
            try:
                return await test(friendly)
            finally:
                for cog in list(friendly.extensions):
                    await friendly.unload_extension(cog)

    return asyncio.run(main())


def test_bot_starts_without_riot_key_and_other_commands_work(temp_db, monkeypatch):
    async def test(friendly):
        assert {"General", "Gaming", "Study", "TFT"} <= set(friendly.cogs)
        roll = FakeInteraction(user(1, "Sam"), FakeGuild())
        await find(friendly, "roll").callback(friendly.get_cog("Gaming"), roll, dice="2d6")
        profile = FakeInteraction(user(1, "Sam"), FakeGuild())
        await find(friendly, "tft profile").callback(friendly.get_cog("TFT"), profile)
        return roll, profile

    roll, profile = with_loaded_bot(test, monkeypatch)
    reply = roll.last.content or f"{roll.last.embed.title} {roll.last.embed.description}"
    assert "2d6" in reply
    assert profile.last.content == NOT_SET_UP and profile.last.ephemeral


def test_help_shows_tft_area_with_all_five_commands(temp_db, monkeypatch):
    async def test(friendly):
        interaction = FakeInteraction(user(1, "Sam"), FakeGuild())
        await find(friendly, "help").callback(friendly.get_cog("General"), interaction)
        return interaction

    interaction = with_loaded_bot(test, monkeypatch)
    fields = {f.name: f.value for f in interaction.last.embed.fields}
    assert list(fields) == ["⚙️ General", "🎮 Gaming", "📚 Study", "🏆 TFT"]
    for sub in ["link", "unlink", "profile", "lastgame", "ladder"]:
        assert f"`/tft {sub}`" in fields["🏆 TFT"]
    # groups in other cogs still show their subcommands
    assert "`/pomodoro start`" in fields["📚 Study"] and "`/todo add`" in fields["📚 Study"]
    assert interaction.last.ephemeral
