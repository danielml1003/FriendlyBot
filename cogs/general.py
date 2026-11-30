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
            lines = []
            for cmd in cog.get_app_commands():
                if isinstance(cmd, app_commands.Group):
                    lines += [f"`/{cmd.name} {sub.name}` — {sub.description}" for sub in cmd.commands]
                else:
                    lines.append(f"`/{cmd.name}` — {cmd.description}")
            if lines:
                embed.add_field(name=cog.description or cog.qualified_name, value="\n".join(lines), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(General(bot))
