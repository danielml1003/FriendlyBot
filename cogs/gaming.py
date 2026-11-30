import random
import re

import discord
from discord import app_commands
from discord.ext import commands

DICE_RE = re.compile(r"^\s*(\d*)\s*d\s*(\d+)\s*([+-]\s*\d+)?\s*$", re.IGNORECASE)


def roll_dice(spec: str) -> tuple[list[int], int, int, int] | None:
    """Parse things like 'd20', '2d6', '3d8+2'. Returns (rolls, sides, modifier, total), or None if invalid."""
    m = DICE_RE.match(spec)
    if not m:
        return None
    count = int(m.group(1) or 1)
    sides = int(m.group(2))
    modifier = int(m.group(3).replace(" ", "")) if m.group(3) else 0
    if not (1 <= count <= 100 and 2 <= sides <= 1000):
        return None
    rolls = [random.randint(1, sides) for _ in range(count)]
    return rolls, sides, modifier, sum(rolls) + modifier


class LFGView(discord.ui.View):
    """The Join / Leave / Cancel buttons under a /lfg post."""

    def __init__(self, host: discord.Member, game: str, slots: int, when: str | None, note: str | None):
        super().__init__(timeout=6 * 60 * 60)  # buttons stop working after 6 hours
        self.host = host
        self.game = game
        self.slots = slots
        self.when = when
        self.note = note
        self.players: list[discord.abc.User] = [host]
        self.message: discord.Message | None = None
        self.cancelled = False

    def is_in(self, user: discord.abc.User) -> bool:
        return any(p.id == user.id for p in self.players)

    def build_embed(self) -> discord.Embed:
        full = len(self.players) >= self.slots
        if self.cancelled:
            title, color = f"❌ LFG: {self.game} (cancelled)", discord.Color.dark_grey()
        elif full:
            title, color = f"✅ LFG: {self.game} (full)", discord.Color.green()
        else:
            title, color = f"🎮 LFG: {self.game}", discord.Color.blurple()

        embed = discord.Embed(title=title, description=self.note, color=color)
        embed.add_field(name="When", value=self.when or "Now")
        embed.add_field(name="Players", value=f"{len(self.players)}/{self.slots}")
        embed.add_field(name="Squad", value="\n".join(p.mention for p in self.players), inline=False)
        embed.set_footer(text=f"Hosted by {self.host.display_name}")
        return embed

    def disable_all(self):
        for item in self.children:
            item.disabled = True

    @discord.ui.button(label="Join", style=discord.ButtonStyle.success, emoji="✅")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.is_in(interaction.user):
            return await interaction.response.send_message("You're already in this squad!", ephemeral=True)
        if len(self.players) >= self.slots:
            return await interaction.response.send_message("Sorry, the squad is full.", ephemeral=True)

        self.players.append(interaction.user)
        full = len(self.players) >= self.slots
        button.disabled = full
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        if full:
            mentions = " ".join(p.mention for p in self.players)
            await interaction.followup.send(f"🎉 Squad's full! {mentions} — time to play **{self.game}**!")

    @discord.ui.button(label="Leave", style=discord.ButtonStyle.secondary)
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id == self.host.id:
            return await interaction.response.send_message("You're the host — use **Cancel** instead.", ephemeral=True)
        if not self.is_in(interaction.user):
            return await interaction.response.send_message("You're not in this squad.", ephemeral=True)

        self.players = [p for p in self.players if p.id != interaction.user.id]
        self.join.disabled = False
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("Only the host can cancel this.", ephemeral=True)
        self.cancelled = True
        self.disable_all()
        self.stop()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_timeout(self):
        self.disable_all()
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Gaming(commands.Cog):
    """🎮 Gaming"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(description="Roll dice, like d20, 2d6 or 3d8+2")
    @app_commands.describe(dice="What to roll (default: 1d6)")
    async def roll(self, interaction: discord.Interaction, dice: str = "1d6"):
        result = roll_dice(dice)
        if result is None:
            return await interaction.response.send_message(
                "I couldn't read that. Try `d20`, `2d6` or `3d8+2` (up to 100 dice, 2–1000 sides).", ephemeral=True
            )
        rolls, sides, modifier, total = result
        spec = dice.replace(" ", "").lower()
        if len(rolls) == 1 and modifier == 0:
            text = f"🎲 **{spec}** → **{total}**"
        else:
            mod = f" {'+' if modifier >= 0 else '-'} {abs(modifier)}" if modifier else ""
            text = f"🎲 **{spec}** → [{', '.join(map(str, rolls))}]{mod} = **{total}**"

        if sides == 20 and len(rolls) == 1:
            if rolls[0] == 20:
                text += "  ✨ **NATURAL 20!**"
            elif rolls[0] == 1:
                text += "  💀 critical fail..."
        await interaction.response.send_message(text)

    @app_commands.command(description="Flip a coin")
    async def coinflip(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"🪙 **{random.choice(['Heads', 'Tails'])}!**")

    @app_commands.command(description="Can't decide? Let the bot pick (e.g. what game to play)")
    @app_commands.describe(options="Choices separated by commas, like: Minecraft, Valorant, Rocket League")
    async def pick(self, interaction: discord.Interaction, options: str):
        choices = [o.strip() for o in options.split(",") if o.strip()]
        if len(choices) < 2:
            return await interaction.response.send_message(
                "Give me at least 2 options separated by commas.", ephemeral=True
            )
        await interaction.response.send_message(f"🤔 Out of {len(choices)} options I pick... **{random.choice(choices)}**!")

    @app_commands.command(description="Split players into random teams")
    @app_commands.describe(
        count="How many teams (default 2)",
        players="Names separated by commas. Leave empty to use everyone in your voice channel",
    )
    @app_commands.guild_only()
    async def teams(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 2, 10] = 2,
        players: str | None = None,
    ):
        if players:
            names = [p.strip() for p in players.split(",") if p.strip()]
        else:
            voice = interaction.user.voice
            if not voice or not voice.channel:
                return await interaction.response.send_message(
                    "Join a voice channel first, or list players like `players: Alex, Sam, Jo, Kim`.", ephemeral=True
                )
            names = [m.display_name for m in voice.channel.members if not m.bot]

        if len(names) < count:
            return await interaction.response.send_message(
                f"Need at least {count} players for {count} teams (I found {len(names)}).", ephemeral=True
            )

        random.shuffle(names)
        embed = discord.Embed(title=f"⚔️ {count} random teams", color=discord.Color.orange())
        for i in range(count):
            embed.add_field(name=f"Team {i + 1}", value="\n".join(names[i::count]))
        await interaction.response.send_message(embed=embed)

    @app_commands.command(description="Looking for group — find people to play with")
    @app_commands.describe(
        game="What are you playing?",
        players="Total squad size, including you (default 5)",
        when="When? e.g. 'now', 'in 30 min', '8pm'",
        note="Anything else (rank, mode, mic required...)",
    )
    @app_commands.guild_only()
    async def lfg(
        self,
        interaction: discord.Interaction,
        game: app_commands.Range[str, 1, 100],
        players: app_commands.Range[int, 2, 25] = 5,
        when: app_commands.Range[str, 1, 100] | None = None,
        note: app_commands.Range[str, 1, 300] | None = None,
    ):
        view = LFGView(interaction.user, game, players, when, note)
        await interaction.response.send_message(embed=view.build_embed(), view=view)
        view.message = await interaction.original_response()


async def setup(bot: commands.Bot):
    await bot.add_cog(Gaming(bot))
