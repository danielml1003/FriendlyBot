import asyncio
import logging
import os
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

import db
from tft import cards
from tft.ddragon import StaticData
from tft.riot import DEFAULT_REGION, RiotClient, RiotError, RiotKeyError, RiotNotFound
from tft.service import TFTService
from tft.stats import RiotIdError, parse_riot_id

log = logging.getLogger("cogs.tft")

RegionChoice = Literal["EUW", "EUNE", "NA", "TR", "KR"]

NOT_SET_UP = "TFT isn't set up on this bot yet. The bot owner needs to add a Riot API key (`RIOT_API_KEY`); the README explains how."
KEY_NEEDS_RENEWING = "The bot's Riot API key needs renewing, so TFT stats are paused. Let the bot owner know! 🔑"
RIOT_DOWN = "Riot isn't responding right now. Try again in a minute. ⏳"
ACCOUNT_GONE = "Riot couldn't find that account any more. Try linking it again with `/tft link`."
EMPTY_LADDER = "The ladder is empty! Run `/tft link` with your Riot ID to join it. 🏆"
SERVER_ONLY = "The ladder only works in a server."


def _name(user: discord.abc.User) -> str:
    return discord.utils.escape_markdown(user.display_name)


class TFT(commands.GroupCog, group_name="tft", group_description="Teamfight Tactics stats"):
    """🏆 TFT"""

    def __init__(self, bot: commands.Bot, api_key: str | None = None, static: StaticData | None = None, client=None):
        self.bot = bot
        key = (os.getenv("RIOT_API_KEY") or "").strip() if api_key is None else api_key
        self.static = static or StaticData()
        self.client = client or (RiotClient(key) if key else None)
        self.service = TFTService(self.client, self.static) if self.client else None
        self._background: set[asyncio.Task] = set()
        super().__init__()

    async def cog_load(self):
        if self.service is None:
            log.info("RIOT_API_KEY isn't set, so /tft commands will say TFT isn't set up.")
            return
        self._spawn(self.static.ensure_fresh())

    async def cog_unload(self):
        for task in self._background:
            task.cancel()
        if self.client:
            await self.client.close()
        await self.static.close()

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)  # keep a reference so the task isn't garbage-collected
        task.add_done_callback(self._background.discard)

    # ---------------------------------------------------------------- shared replies

    async def _not_set_up(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(NOT_SET_UP, ephemeral=True)

    async def _riot_error(self, interaction: discord.Interaction, error: RiotError, *, public: bool) -> None:
        """Tell the user privately what went wrong. For public commands, remove the 'thinking' message first."""
        if isinstance(error, RiotKeyError):
            log.error("Riot rejected the API key; renew RIOT_API_KEY in .env. (%s)", error)
            message = KEY_NEEDS_RENEWING
        elif isinstance(error, RiotNotFound):
            message = ACCOUNT_GONE
        else:
            log.warning("Riot API unavailable: %s", error)
            message = RIOT_DOWN
        if public:
            try:
                await interaction.delete_original_response()
            except discord.HTTPException:
                pass
        await interaction.followup.send(message, ephemeral=True)

    async def _link_for(self, interaction: discord.Interaction, member: Optional[discord.User]):
        """The target's link, or None after privately telling the caller how to fix it."""
        target = member or interaction.user
        link = db.tft_get_link(target.id)
        if link is None:
            if target.id == interaction.user.id:
                message = "You haven't linked a Riot account yet. Use `/tft link` with your Riot ID, for example `/tft link riot_id:Sam#EUW`."
            else:
                message = f"{_name(target)} hasn't linked a Riot account."
            await interaction.response.send_message(message, ephemeral=True)
        return link

    async def _send_card(self, interaction: discord.Interaction, card) -> None:
        await interaction.followup.send(**await cards.card_or_embed(self.static, card))

    # ---------------------------------------------------------------- commands

    @app_commands.command(description="Link your Riot account so the bot can show your TFT stats")
    @app_commands.describe(riot_id="Your Riot ID with its tag, like Sam#EUW", region="The region you play on (default EUW)")
    async def link(self, interaction: discord.Interaction, riot_id: str, region: RegionChoice = DEFAULT_REGION):
        if self.service is None:
            return await self._not_set_up(interaction)
        try:
            name, tag = parse_riot_id(riot_id)
        except RiotIdError as e:
            return await interaction.response.send_message(str(e), ephemeral=True)

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            account = await self.service.find_account(region, name, tag)
        except RiotNotFound:
            return await interaction.followup.send(
                f"I couldn't find the Riot ID **{discord.utils.escape_markdown(f'{name}#{tag}')}** on {region}. "
                "Check the spelling and the tag, for example `Sam#EUW`.",
                ephemeral=True,
            )
        except RiotError as e:
            return await self._riot_error(interaction, e, public=False)

        game_name, tag_line = account.get("gameName") or name, account.get("tagLine") or tag
        official = discord.utils.escape_markdown(f"{game_name}#{tag_line}")
        try:
            db.tft_save_link(interaction.user.id, account["puuid"], game_name, tag_line, region)
        except db.AccountTaken:
            return await interaction.followup.send(
                f"**{official}** is already linked by someone else, so I can't link it to you.", ephemeral=True
            )

        message = f"Linked to **{official}** ({region}). ✅"
        if interaction.guild is not None:
            db.tft_join_ladder(interaction.guild.id, interaction.user.id)
            message += "\nYou're on this server's `/tft ladder`."
        else:
            message += "\nRun `/tft link` in a server to join that server's ladder."
        await interaction.followup.send(message, ephemeral=True)
        self._spawn(self.service.prefetch(db.tft_get_link(interaction.user.id)))

    @app_commands.command(description="Unlink your Riot account and leave every TFT ladder")
    async def unlink(self, interaction: discord.Interaction):
        if self.service is None:
            return await self._not_set_up(interaction)
        link = db.tft_get_link(interaction.user.id)
        if link is None or not db.tft_unlink(interaction.user.id):
            return await interaction.response.send_message("You don't have a linked Riot account, so there's nothing to unlink.", ephemeral=True)
        self.service.forget(link["puuid"])
        await interaction.response.send_message("Done! Your Riot account is unlinked and you've left every TFT ladder. 👋", ephemeral=True)

    @app_commands.command(description="Show a TFT profile card: rank and recent ranked results")
    @app_commands.describe(member="Whose profile to show (default: you)")
    async def profile(self, interaction: discord.Interaction, member: Optional[discord.User] = None):
        if self.service is None:
            return await self._not_set_up(interaction)
        link = await self._link_for(interaction, member)
        if link is None:
            return
        await interaction.response.defer(thinking=True)
        try:
            await self.static.ensure_fresh()
            player = await self.service.player(link)
            rank = await self.service.rank(player)
            games = await self.service.ranked_games(player)
        except RiotError as e:
            return await self._riot_error(interaction, e, public=True)
        card = cards.build_profile(player.riot_id, player.region.name, rank, games, self.static)
        await self._send_card(interaction, card)

    @app_commands.command(name="lastgame", description="Show a card of the most recent TFT game")
    @app_commands.describe(member="Whose last game to show (default: you)")
    async def last_game(self, interaction: discord.Interaction, member: Optional[discord.User] = None):
        if self.service is None:
            return await self._not_set_up(interaction)
        link = await self._link_for(interaction, member)
        if link is None:
            return
        await interaction.response.defer(thinking=True)
        try:
            await self.static.ensure_fresh()
            player = await self.service.player(link)
            match = await self.service.last_game(player)
        except RiotError as e:
            return await self._riot_error(interaction, e, public=True)
        if match is None:
            return await interaction.followup.send(f"I couldn't find any recent TFT games for **{discord.utils.escape_markdown(player.riot_id)}**.")
        card = cards.build_last_game(player.riot_id, player.region.name, match, player.puuid, self.static)
        await self._send_card(interaction, card)

    @app_commands.command(description="Show this server's TFT ladder, ordered by official rank")
    async def ladder(self, interaction: discord.Interaction):
        if self.service is None:
            return await self._not_set_up(interaction)
        guild = interaction.guild
        if guild is None:
            return await interaction.response.send_message(SERVER_ONLY, ephemeral=True)
        links = db.tft_ladder_links(guild.id)
        if not links:
            return await interaction.response.send_message(EMPTY_LADDER)

        await interaction.response.defer(thinking=True)
        members = await asyncio.gather(*(self._member(guild, link["discord_user_id"]) for link in links))
        present = [(link, member) for link, member in zip(links, members) if member is not None]
        if not present:
            return await interaction.followup.send(EMPTY_LADDER)
        try:
            players = await asyncio.gather(*(self.service.player(link) for link, _ in present))
            ranks = await asyncio.gather(*(self.service.rank(player) for player in players))
        except RiotError as e:
            return await self._riot_error(interaction, e, public=True)
        rows = [(member.display_name, rank, player.riot_id) for (_, member), player, rank in zip(present, players, ranks)]
        await self._send_card(interaction, cards.build_ladder(guild.name, rows))

    @staticmethod
    async def _member(guild: discord.Guild, user_id: int) -> Optional[discord.Member]:
        """The server member, or None if they've left the server."""
        member = guild.get_member(user_id)
        if member is not None:
            return member
        try:
            return await guild.fetch_member(user_id)
        except discord.NotFound:
            return None


async def setup(bot: commands.Bot):
    await bot.add_cog(TFT(bot))
