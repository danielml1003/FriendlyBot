"""Entry point: run `python bot.py` to start the bot."""

import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import db

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID", "").strip()

# Each file in cogs/ is a group of commands. Add a new file and list it here to add more features.
COGS = ["cogs.general", "cogs.gaming", "cogs.study", "cogs.tft"]

log = logging.getLogger("bot")


class FriendlyBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned,
            # Slash commands don't need any "privileged" intents, so nothing extra to enable in the portal.
            intents=discord.Intents.default(),
            # Never let user-typed text (todos, reminders, LFG notes) ping @everyone or roles.
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )

    async def setup_hook(self):
        db.init()
        for cog in COGS:
            await self.load_extension(cog)
        self.tree.on_error = self.on_app_command_error

        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %d commands to test server %s", len(synced), GUILD_ID)
            # Remove any global copies from earlier runs, so commands don't show up twice.
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
        else:
            synced = await self.tree.sync()
            log.info("Synced %d commands globally (can take a few minutes to appear)", len(synced))

    async def on_ready(self):
        log.info("Logged in as %s (ID: %s)", self.user, self.user.id)
        await self.change_presence(activity=discord.Game(name="/help"))

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CommandOnCooldown):
            msg = f"Slow down! Try again in {error.retry_after:.0f}s."
        elif isinstance(error, app_commands.NoPrivateMessage):
            msg = "That command only works in a server."
        elif isinstance(error, app_commands.MissingPermissions):
            msg = "You don't have permission to use that."
        else:
            log.exception("Error in /%s", interaction.command.name if interaction.command else "?", exc_info=error)
            msg = "Something went wrong running that command. 😵"

        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


def main():
    if not TOKEN or TOKEN == "paste-your-token-here":
        raise SystemExit("DISCORD_TOKEN is missing. Copy .env.example to .env and paste your bot token into it.")
    # root_logger=True shows our own log lines (like "Logged in as ...") next to discord.py's.
    FriendlyBot().run(TOKEN, root_logger=True)


if __name__ == "__main__":
    main()
