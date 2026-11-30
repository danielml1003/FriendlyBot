# FriendlyBot

A Discord bot written in Python (discord.py) with gaming and study commands. Every command is a slash command, so type `/` in Discord to see them.

| Gaming | Study |
|---|---|
| `/roll` — dice like `d20`, `2d6+3` | `/pomodoro start / status / stop` — focus timer with breaks |
| `/coinflip` | `/studystats` — your study time (from pomodoros) |
| `/pick` — picks from a list, like which game to play | `/leaderboard` — who studied most this week |
| `/teams` — random teams from your voice channel or a list of names | `/todo add / list / done / clear` — private to-do list |
| `/lfg` — "looking for group" post with Join/Leave buttons | `/remind` — e.g. `when: 1h30m what: study for exam` |

Also: `/ping` and `/help`.

## Setup (about 10 minutes)

You need **Python 3.10 or newer**.

### 1. Create the bot on Discord
1. Go to <https://discord.com/developers/applications> → **New Application** → give it a name.
2. Open the **Bot** tab → **Reset Token** → copy the token. Treat it like a password. Anyone with the token can control your bot.
3. Copy your **Application ID** from the **General Information** tab.

### 2. Invite it to your server
Open this link after replacing `YOUR_APP_ID` with your Application ID:

```
https://discord.com/oauth2/authorize?client_id=YOUR_APP_ID&scope=bot+applications.commands&permissions=19456
```

(That grants View Channels, Send Messages and Embed Links, which is all the bot needs.)

### 3. Configure and run
```bash
git clone https://github.com/danielml1003/FriendlyBot.git
cd FriendlyBot
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Mac / Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to a new file named `.env` and fill it in:
- `DISCORD_TOKEN`: the token from step 1.
- `GUILD_ID` (recommended while testing): your server's ID. Commands then show up in that server instantly. To get the ID, turn on Developer Mode (Discord **Settings → Advanced**), then right-click your server icon → **Copy Server ID**.

Start it:
```bash
python bot.py
```

When it prints `Logged in as ...`, go to your server and type `/help`.

The bot runs only while `python bot.py` is running. To keep it online 24/7, run it on an always-on computer, a Raspberry Pi, or a small VPS or bot host.

## Project layout
```
bot.py          starts the bot and loads the cogs
db.py           SQLite storage (bot.db), used for todos, study time and reminders
cogs/general.py /ping, /help
cogs/gaming.py  /roll, /coinflip, /pick, /teams, /lfg
cogs/study.py   /pomodoro, /studystats, /leaderboard, /todo, /remind
openspec/       specs (what the bot does) and planned changes, see "Planning changes with OpenSpec"
.agents/skills/ OpenSpec skills for AI assistants (.claude/skills links to them)
```

## Adding your own command
Add a method like this inside any cog class, then restart the bot:

```python
@app_commands.command(description="Say hi")
async def hello(self, interaction: discord.Interaction):
    await interaction.response.send_message(f"Hi {interaction.user.mention}! 👋")
```

For a whole new feature area, create `cogs/yourthing.py` (copy `general.py` as a template) and add `"cogs.yourthing"` to `COGS` in `bot.py`. It shows up in `/help` automatically.

## Good to know
- Todos, study time and reminders are saved in `bot.db`, so they survive restarts. Pomodoro timers that are running and LFG buttons don't: if the bot restarts, they stop.
- With `GUILD_ID` set, the bot works only in that one server. To use it in several servers, leave `GUILD_ID` empty. New or changed commands can then take a few minutes to appear, and you may need to restart Discord (Ctrl+R).

## Planning changes with OpenSpec
This project uses [OpenSpec](https://github.com/Fission-AI/OpenSpec), so you and your AI assistant agree on what to build before writing code.

- `openspec/specs/` describes what the bot does today, one folder per feature (pomodoro, lfg, reminders, ...).
- `openspec/changes/` holds planned changes that aren't built yet.

**One-time setup** (needs Node.js 22.20+):
```bash
npm install -g @fission-ai/openspec@latest
```

Then, inside the project folder, refresh the AI skills. On Windows this step also repairs them after cloning.
```bash
openspec update
```

**Adding a feature** (in Claude Code):
1. `/openspec-explore`: think an idea through first (optional).
2. `/openspec-propose add-study-streaks`: writes the plan (proposal, spec changes, design, tasks). Read it and ask for changes.
3. `/openspec-apply-change`: builds it, following the tasks.
4. `/openspec-archive-change`: when it's done, merges the spec changes into `openspec/specs/`.

Check the specs with `openspec validate --all`, or browse everything with `openspec view`.

## License
GPL-3.0. See [LICENSE](LICENSE).
