import asyncio
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

import db

DURATION_RE = re.compile(r"(\d+)\s*(d|h|m|s)?", re.IGNORECASE)
UNIT_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int | None:
    """'10m', '1h30m', '2d', '45' (minutes) -> seconds. None if it can't be read."""
    text = text.strip().lower().replace(" ", "")
    if not text or DURATION_RE.sub("", text):  # leftover characters = something we don't understand
        return None
    return sum(int(n) * UNIT_SECONDS[unit or "m"] for n, unit in DURATION_RE.findall(text))


def fmt_minutes(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}h {m}m" if h else f"{m}m"


def in_minutes(minutes: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


@dataclass
class Pomodoro:
    focus: int
    brk: int
    rounds: int
    round: int = 1
    phase: str = "focus"  # "focus" or "break"
    phase_started: float = field(default_factory=time.time)
    ends_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    task: asyncio.Task | None = None


class Study(commands.Cog):
    """📚 Study"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.pomodoros: dict[int, Pomodoro] = {}  # user id -> running timer

    async def cog_load(self):
        self.check_reminders.start()

    async def cog_unload(self):
        self.check_reminders.cancel()
        for p in self.pomodoros.values():
            if p.task:
                p.task.cancel()

    # ---------------- pomodoro ----------------

    pomodoro = app_commands.Group(name="pomodoro", description="Focus timer for studying")

    @pomodoro.command(name="start", description="Start a focus timer (25 min focus / 5 min break by default)")
    @app_commands.describe(
        focus="Minutes to focus (default 25)",
        break_="Minutes of break between rounds (default 5)",
        rounds="How many focus rounds (default 1)",
    )
    @app_commands.rename(break_="break")
    async def pomodoro_start(
        self,
        interaction: discord.Interaction,
        focus: app_commands.Range[int, 1, 180] = 25,
        break_: app_commands.Range[int, 1, 60] = 5,
        rounds: app_commands.Range[int, 1, 8] = 1,
    ):
        if interaction.user.id in self.pomodoros:
            return await interaction.response.send_message(
                "You already have a timer running. Check it with `/pomodoro status` or end it with `/pomodoro stop`.",
                ephemeral=True,
            )

        p = Pomodoro(focus=focus, brk=break_, rounds=rounds, ends_at=in_minutes(focus))
        self.pomodoros[interaction.user.id] = p
        guild_id = interaction.guild_id or 0
        p.task = asyncio.create_task(self._run_pomodoro(interaction.user, interaction.channel, guild_id, p))

        rounds_text = f" × {rounds} rounds" if rounds > 1 else ""
        await interaction.response.send_message(
            f"📚 {interaction.user.mention} is focusing for **{focus} min**{rounds_text}. "
            f"Ends {discord.utils.format_dt(p.ends_at, 'R')}. Good luck!"
        )

    async def _run_pomodoro(self, user: discord.abc.User, channel, guild_id: int, p: Pomodoro):
        try:
            for r in range(1, p.rounds + 1):
                p.round, p.phase, p.phase_started, p.ends_at = r, "focus", time.time(), in_minutes(p.focus)
                await asyncio.sleep(p.focus * 60)
                db.log_study(user.id, guild_id, p.focus)

                if r == p.rounds:
                    total = p.focus * p.rounds
                    await self._say(channel, f"🎉 {user.mention} Done! You focused for **{fmt_minutes(total)}**. "
                                             f"Take a {p.brk}-minute break, you earned it.")
                    break

                p.phase, p.phase_started, p.ends_at = "break", time.time(), in_minutes(p.brk)
                await self._say(channel, f"⏰ {user.mention} Round {r}/{p.rounds} done! Take a **{p.brk}-minute** break. "
                                         f"Back to work {discord.utils.format_dt(p.ends_at, 'R')}.")
                await asyncio.sleep(p.brk * 60)
                await self._say(channel, f"📚 {user.mention} Break's over — round {r + 1}/{p.rounds}, "
                                         f"focus for **{p.focus} min**.")
        finally:
            # Only remove the entry if it's still ours (the user may have stopped this one and started a new one).
            if self.pomodoros.get(user.id) is p:
                del self.pomodoros[user.id]

    @staticmethod
    async def _say(channel, text: str):
        try:
            await channel.send(text)
        except (discord.HTTPException, AttributeError):
            pass  # no permission to talk in that channel, or it's gone

    @pomodoro.command(name="status", description="See how much time is left on your timer")
    async def pomodoro_status(self, interaction: discord.Interaction):
        p = self.pomodoros.get(interaction.user.id)
        if not p:
            return await interaction.response.send_message("No timer running. Start one with `/pomodoro start`.", ephemeral=True)
        what = "Focusing" if p.phase == "focus" else "On a break"
        await interaction.response.send_message(
            f"{what} — round {p.round}/{p.rounds}, ends {discord.utils.format_dt(p.ends_at, 'R')}.", ephemeral=True
        )

    @pomodoro.command(name="stop", description="Stop your timer early (time you already focused still counts)")
    async def pomodoro_stop(self, interaction: discord.Interaction):
        p = self.pomodoros.pop(interaction.user.id, None)
        if not p:
            return await interaction.response.send_message("You don't have a timer running.", ephemeral=True)
        p.task.cancel()

        msg = "⏹️ Timer stopped."
        if p.phase == "focus":
            minutes = int((time.time() - p.phase_started) // 60)
            if minutes >= 1:
                db.log_study(interaction.user.id, interaction.guild_id or 0, minutes)
                msg += f" Logged **{fmt_minutes(minutes)}** of focus."
        await interaction.response.send_message(msg, ephemeral=True)

    # ---------------- stats ----------------

    @app_commands.command(description="See study time from pomodoro timers in this server")
    @app_commands.describe(member="Whose stats to show (default: you)")
    @app_commands.guild_only()
    async def studystats(self, interaction: discord.Interaction, member: discord.Member | None = None):
        member = member or interaction.user
        s = db.study_stats(member.id, interaction.guild_id)
        embed = discord.Embed(title=f"📊 {member.display_name}'s study stats", color=discord.Color.teal())
        embed.add_field(name="Last 7 days", value=fmt_minutes(s["week"]))
        embed.add_field(name="All time", value=fmt_minutes(s["total"]))
        embed.add_field(name="Focus sessions", value=str(s["sessions"]))
        embed.set_thumbnail(url=member.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(description="Who studied the most this week?")
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction):
        rows = db.leaderboard(interaction.guild_id, days=7)
        if not rows:
            return await interaction.response.send_message("Nobody has studied yet this week. Be the first: `/pomodoro start` 📚")
        medals = ["🥇", "🥈", "🥉"]
        lines = [f"{medals[i] if i < 3 else f'`#{i + 1}`'} <@{uid}> — {fmt_minutes(mins)}" for i, (uid, mins) in enumerate(rows)]
        embed = discord.Embed(title="🏆 Study leaderboard (last 7 days)", description="\n".join(lines),
                              color=discord.Color.gold())
        await interaction.response.send_message(embed=embed)

    # ---------------- todo list ----------------

    todo = app_commands.Group(name="todo", description="Your personal to-do list")

    @todo.command(name="add", description="Add something to your to-do list")
    @app_commands.describe(task="What do you need to do?")
    async def todo_add(self, interaction: discord.Interaction, task: app_commands.Range[str, 1, 200]):
        if len(db.list_todos(interaction.user.id)) >= 25:
            return await interaction.response.send_message("Your list is full (25 items). Finish some first! 💪", ephemeral=True)
        db.add_todo(interaction.user.id, task)
        await interaction.response.send_message(f"📝 Added: **{task}**", ephemeral=True)

    @todo.command(name="list", description="Show your to-do list")
    async def todo_list(self, interaction: discord.Interaction):
        items = db.list_todos(interaction.user.id)
        if not items:
            return await interaction.response.send_message("Your list is empty. Add something with `/todo add`.", ephemeral=True)
        lines = [f"`{i}.` {text}" for i, text in enumerate(items, start=1)]
        embed = discord.Embed(title="📝 Your to-do list", description="\n".join(lines), color=discord.Color.blurple())
        embed.set_footer(text="Finish one with /todo done <number>")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @todo.command(name="done", description="Tick something off your list")
    @app_commands.describe(number="The item's number from /todo list")
    async def todo_done(self, interaction: discord.Interaction, number: app_commands.Range[int, 1, 25]):
        text = db.remove_todo(interaction.user.id, number)
        if text is None:
            return await interaction.response.send_message(f"There's no item #{number}. Check `/todo list`.", ephemeral=True)
        left = len(db.list_todos(interaction.user.id))
        extra = " That was the last one — all done! 🎉" if left == 0 else f" {left} to go."
        await interaction.response.send_message(f"✅ Finished: ~~{text}~~{extra}", ephemeral=True)

    @todo.command(name="clear", description="Delete your whole to-do list")
    async def todo_clear(self, interaction: discord.Interaction):
        n = db.clear_todos(interaction.user.id)
        await interaction.response.send_message(f"🗑️ Cleared {n} item(s).", ephemeral=True)

    # ---------------- reminders ----------------

    @app_commands.command(description="Remind me about something later")
    @app_commands.describe(when="How long from now, like 10m, 1h30m or 2d", what="What should I remind you about?")
    async def remind(self, interaction: discord.Interaction, when: str, what: app_commands.Range[str, 1, 300]):
        seconds = parse_duration(when)
        if not seconds or seconds > 30 * 86400:
            return await interaction.response.send_message(
                "I couldn't read that time. Use something like `10m`, `1h30m` or `2d` (max 30 days).", ephemeral=True
            )
        due = int(time.time()) + seconds
        db.add_reminder(interaction.user.id, interaction.channel_id, due, what)
        due_dt = datetime.fromtimestamp(due, timezone.utc)
        await interaction.response.send_message(
            f"⏰ Got it! I'll remind you {discord.utils.format_dt(due_dt, 'R')}: **{what}**", ephemeral=True
        )

    @tasks.loop(seconds=15)
    async def check_reminders(self):
        # Reminders are saved in the database, so they still go off after the bot restarts.
        for r in db.due_reminders(int(time.time())):
            text = f"⏰ <@{r['user_id']}> Reminder: **{r['text']}**"
            try:
                channel = self.bot.get_channel(r["channel_id"]) or await self.bot.fetch_channel(r["channel_id"])
                await channel.send(text)
            except discord.HTTPException:
                try:  # can't post in that channel anymore, so try a DM
                    user = await self.bot.fetch_user(r["user_id"])
                    await user.send(text)
                except discord.HTTPException:
                    pass
            db.delete_reminder(r["id"])

    @check_reminders.before_loop
    async def before_check_reminders(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(Study(bot))
