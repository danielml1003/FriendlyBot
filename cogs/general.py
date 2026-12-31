import discord
from discord import app_commands
from discord.ext import commands


class General(commands.Cog):
    """⚙️ General"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(description="Check if the bot is alive")
    async def ping(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"Pong! 🏓 {round(self.bot.latency * 1000)} ms")

    @app_commands.command(name="help", description="See everything this bot can do")
    async def help_command(self, interaction: discord.Interaction):
        # Built automatically from the loaded cogs, so new commands show up here without editing this.
        embed = discord.Embed(title="What I can do", color=discord.Color.blurple())
        for cog in self.bot.cogs.values():
            # walk_app_commands also finds commands inside groups, including a whole-cog group like /tft.
            lines = [
                f"`/{cmd.qualified_name}` — {cmd.description}"
                for cmd in cog.walk_app_commands()
                if not isinstance(cmd, app_commands.Group)
            ]
            if lines:
                embed.add_field(name=cog.description or cog.qualified_name, value="\n".join(lines), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(General(bot))
