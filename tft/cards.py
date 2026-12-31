"""TFT image cards (drawn with Pillow) and matching text embeds.

Each card is first turned into a plain data object (ProfileCard, LastGameCard, LadderCard).
The image and the text embed are both made from that object, so they always show the same
information. If drawing fails for any reason, `card_or_embed` falls back to the embed.
"""

from __future__ import annotations

import asyncio
import io
import logging
import math
import textwrap
from dataclasses import dataclass, field
from datetime import datetime, timezone

import discord
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .ddragon import IconsUnavailable, StaticData
from .stats import (
    ProfileStats,
    Rank,
    game_ended_ms,
    is_double_up,
    order_ladder,
    ordinal,
    participant,
    profile_stats,
    queue_id,
    sort_units,
    team_placement,
)

log = logging.getLogger("tft.cards")

# ---------------------------------------------------------------- card data


@dataclass
class ItemView:
    id: str
    name: str


@dataclass
class UnitView:
    id: str
    name: str
    cost: int | None
    stars: int
    items: list[ItemView] = field(default_factory=list)


@dataclass
class TraitView:
    id: str
    name: str
    units: int = 0
    style: int = 0  # Riot's style: 1 bronze, 2 silver, 3 unique (one-champion trait), 4 gold, 5 prismatic


@dataclass
class ProfileCard:
    riot_id: str
    region: str
    rank: Rank | None
    stats: ProfileStats | None
    top_traits: list[TraitView]


@dataclass
class LastGameCard:
    riot_id: str
    region: str
    mode: str
    placement: int  # team placement (1-4) for Double Up
    double_up: bool
    level: int
    ended_at: datetime
    units: list[UnitView]
    traits: list[TraitView]
    augments: list[ItemView]


@dataclass
class LadderRow:
    position: int
    name: str
    riot_id: str
    rank: Rank | None


@dataclass
class LadderCard:
    server: str
    rows: list[LadderRow]


# ---------------------------------------------------------------- building cards from Riot data


def build_profile(riot_id: str, region: str, rank: Rank | None, ranked_games: list[dict], static: StaticData) -> ProfileCard:
    """`ranked_games` are the player's participant records from their recent Ranked games, newest first."""
    stats = profile_stats(ranked_games)
    traits = [TraitView(t, static.name("trait", t)) for t in (stats.top_traits if stats else [])]
    return ProfileCard(riot_id, region, rank, stats, traits)


def build_last_game(riot_id: str, region: str, match: dict, puuid: str, static: StaticData) -> LastGameCard | None:
    me = participant(match, puuid)
    if me is None:
        return None
    double_up = is_double_up(match)
    placement = int(me.get("placement", 0))
    units = [
        UnitView(
            id=u.get("character_id", ""),
            name=static.name("champion", u.get("character_id", "")),
            cost=static.cost(u.get("character_id", "")),
            stars=int(u.get("tier", 1)),
            items=[ItemView(i, static.name("item", i)) for i in u.get("itemNames", [])],
        )
        for u in sort_units(me.get("units", []), static.cost)
    ]
    active = [t for t in me.get("traits", []) if t.get("style", 0) > 0]
    active.sort(key=lambda t: (-t.get("style", 0), -t.get("num_units", 0)))
    traits = [TraitView(t["name"], static.name("trait", t["name"]), t.get("num_units", 0), t.get("style", 0)) for t in active]
    augments = [ItemView(a, static.name("augment", a)) for a in me.get("augments", [])]
    return LastGameCard(
        riot_id=riot_id,
        region=region,
        mode="Double Up" if double_up else static.queue_label(queue_id(match)),
        placement=team_placement(placement) if double_up else placement,
        double_up=double_up,
        level=int(me.get("level", 0)),
        ended_at=datetime.fromtimestamp(game_ended_ms(match) / 1000, timezone.utc),
        units=units,
        traits=traits,
        augments=augments,
    )


def build_ladder(server: str, players: list[tuple[str, Rank | None, str]]) -> LadderCard:
    """`players` are (display name, rank, Riot ID) tuples."""
    rows = [LadderRow(pos, name, riot_id, rank) for pos, name, rank, riot_id in order_ladder(players)]
    return LadderCard(server, rows)


# ---------------------------------------------------------------- text embeds (fallback)

MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
STYLE_NAMES = {1: "bronze", 2: "silver", 4: "gold", 5: "prismatic"}  # 3 is a one-champion "unique" trait


def _stars(n: int) -> str:
    return "★" * max(1, min(n, 4))


def profile_embed(card: ProfileCard) -> discord.Embed:
    embed = discord.Embed(title=f"{card.riot_id} · {card.region}", color=discord.Color.gold())
    embed.add_field(name="Rank", value=card.rank.label if card.rank else "Unranked", inline=False)
    s = card.stats
    if s is None:
        embed.add_field(name="Recent ranked games", value="No recent ranked games to show.", inline=False)
    else:
        embed.add_field(name="Games", value=str(s.games))
        embed.add_field(name="1st places", value=str(s.firsts))
        embed.add_field(name="Top 4", value=f"{s.top4_rate}%")
        embed.add_field(name="Avg place", value=f"{s.avg_placement:.1f}")
        if card.top_traits:
            embed.add_field(name="Most played traits", value=", ".join(t.name for t in card.top_traits), inline=False)
        embed.set_footer(text=f"Based on the last {s.games} ranked game{'s' if s.games != 1 else ''}")
    return embed


def last_game_embed(card: LastGameCard) -> discord.Embed:
    when = discord.utils.format_dt(card.ended_at, "R")
    embed = discord.Embed(
        title=f"{card.mode} · {ordinal(card.placement)}",
        description=f"{card.riot_id} · {card.region} · Level {card.level} · ended {when}",
        color=_placement_color_discord(card.placement, card.double_up),
    )
    lines = []
    for u in card.units:
        items = f" — {', '.join(i.name for i in u.items)}" if u.items else ""
        lines.append(f"{_stars(u.stars)} {u.name}{items}")
    embed.add_field(name="Champions", value="\n".join(lines)[:1024] or "None", inline=False)
    if card.traits:
        traits = ", ".join(f"{t.units} {t.name}" + (f" ({STYLE_NAMES[t.style]})" if t.style in STYLE_NAMES else "") for t in card.traits)
        embed.add_field(name="Traits", value=traits[:1024], inline=False)
    if card.augments:
        embed.add_field(name="Augments", value=", ".join(a.name for a in card.augments)[:1024], inline=False)
    return embed


def ladder_embed(card: LadderCard) -> discord.Embed:
    lines = []
    for row in card.rows:
        badge = MEDALS.get(row.position, f"`#{row.position}`")
        rank = row.rank.label if row.rank else "Unranked"
        lines.append(f"{badge} **{discord.utils.escape_markdown(row.name)}** ({row.riot_id}) — {rank}")
    return discord.Embed(title=f"🏆 {card.server} TFT ladder", description="\n".join(lines)[:4096], color=discord.Color.gold())


def _placement_color_discord(placement: int, double_up: bool) -> discord.Color:
    top = 2 if double_up else 4
    if placement == 1:
        return discord.Color.gold()
    return discord.Color.green() if placement <= top else discord.Color.dark_grey()


# ---------------------------------------------------------------- drawing

WIDTH = 1200
PAD = 40
BG = (27, 29, 34)
PANEL = (37, 40, 47)
TEXT = (235, 236, 240)
MUTED = (154, 160, 166)
COST_COLORS = {1: (128, 128, 128), 2: (17, 178, 136), 3: (32, 122, 199), 4: (196, 64, 218), 5: (255, 185, 59)}
EXTRA_COST = (230, 80, 80)  # special units (cost 6+)
STAR_COLORS = {1: (176, 120, 80), 2: (190, 200, 210), 3: (255, 205, 70)}
# Checked against real matches: unique traits (style 3) are always 1/1, gold is style 4.
STYLE_COLORS = {1: (160, 113, 94), 2: (124, 143, 146), 3: (204, 118, 52), 4: (189, 154, 56), 5: (110, 200, 230)}
TIER_COLORS = {
    "IRON": (107, 94, 87), "BRONZE": (165, 112, 74), "SILVER": (154, 164, 175), "GOLD": (212, 168, 69),
    "PLATINUM": (58, 168, 160), "EMERALD": (47, 176, 106), "DIAMOND": (108, 141, 245),
    "MASTER": (176, 92, 230), "GRANDMASTER": (224, 70, 78), "CHALLENGER": (242, 201, 76),
}
MEDAL_COLORS = {1: (242, 201, 76), 2: (190, 200, 210), 3: (176, 120, 80)}


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def _png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _icon(icons: dict, key, size: int) -> Image.Image | None:
    data = icons.get(key)
    if not data:
        return None
    try:
        img = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        return None
    return ImageOps.fit(img, (size, size), method=Image.Resampling.LANCZOS)


def _star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color) -> None:
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r if i % 2 == 0 else r * 0.45
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=color)


def _hexagon(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color) -> None:
    points = [(cx + r * math.cos(math.pi / 6 + i * math.pi / 3), cy + r * math.sin(math.pi / 6 + i * math.pi / 3)) for i in range(6)]
    draw.polygon(points, fill=color)


def _time_ago(ended_at: datetime, now: datetime | None = None) -> str:
    seconds = int(((now or datetime.now(timezone.utc)) - ended_at).total_seconds())
    if seconds < 90:
        return "just now"
    for unit, size in (("year", 365 * 86400), ("month", 30 * 86400), ("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            n = seconds // size
            return f"{n} {unit}{'s' if n != 1 else ''} ago"
    return "just now"  # pragma: no cover


def _trait_chips(draw, image, icons, traits: list[TraitView], x0: int, y: int, font) -> int:
    """Draw trait chips, wrapping onto new lines. Returns the y below the last line."""
    x = x0
    chip_h = 44
    for t in traits:
        label = f"{t.units} {t.name}" if t.units else t.name
        width = 44 + 10 + int(draw.textlength(label, font=font)) + 18
        if x + width > WIDTH - PAD:
            x, y = x0, y + chip_h + 12
        draw.rounded_rectangle((x, y, x + width, y + chip_h), radius=10, fill=PANEL)
        _hexagon(draw, x + 22, y + chip_h / 2, 19, STYLE_COLORS.get(t.style, STYLE_COLORS[5] if t.style > 5 else PANEL))
        icon = _icon(icons, ("trait", t.id), 26)
        if icon:
            image.paste(icon, (x + 9, y + 9), icon)
        draw.text((x + 54, y + chip_h / 2), label, font=font, fill=TEXT, anchor="lm")
        x += width + 12
    return y + chip_h


def render_last_game(card: LastGameCard, icons: dict) -> bytes:
    big, mid, small = _font(64), _font(28), _font(22)
    tile, gap, item = 92, 14, 28
    per_row = (WIDTH - 2 * PAD + gap) // (tile + gap)
    unit_rows = max(1, math.ceil(len(card.units) / per_row))
    # Generous height (one trait per line, worst case); the image is cropped to its content at the end.
    aug_rows = math.ceil(len(card.augments) / 3)
    height = PAD + 120 + unit_rows * (tile + 26 + item + 24) + 10 + len(card.traits) * 56 + 30 + aug_rows * 76 + PAD

    image = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(image)

    # header: placement, mode, player
    top = 2 if card.double_up else 4
    color = STAR_COLORS[3] if card.placement == 1 else (95, 200, 150) if card.placement <= top else MUTED
    draw.text((PAD, PAD), ordinal(card.placement), font=big, fill=color)
    draw.text((PAD + 170, PAD + 8), f"{card.mode} · Level {card.level}", font=mid, fill=TEXT)
    draw.text((PAD + 170, PAD + 46), _time_ago(card.ended_at), font=small, fill=MUTED)
    draw.text((WIDTH - PAD, PAD + 8), card.riot_id, font=mid, fill=TEXT, anchor="ra")
    draw.text((WIDTH - PAD, PAD + 46), card.region, font=small, fill=MUTED, anchor="ra")

    # champions: stars above, cost-colored border, items below
    y = PAD + 120
    for index, unit in enumerate(card.units):
        row, col = divmod(index, per_row)
        x = PAD + col * (tile + gap)
        ty = y + row * (tile + 26 + item + 24) + 22
        for s in range(unit.stars):
            _star(draw, x + tile / 2 + (s - (unit.stars - 1) / 2) * 22, ty - 12, 10, STAR_COLORS.get(unit.stars, STAR_COLORS[3]))
        border = COST_COLORS.get(unit.cost, EXTRA_COST if (unit.cost or 0) > 5 else COST_COLORS[1])
        draw.rounded_rectangle((x, ty, x + tile, ty + tile), radius=10, fill=border)
        icon = _icon(icons, ("champion", unit.id), tile - 8)
        if icon:
            image.paste(icon, (x + 4, ty + 4), icon)
        else:
            draw.rounded_rectangle((x + 4, ty + 4, x + tile - 4, ty + tile - 4), radius=8, fill=PANEL)
            label = "\n".join(textwrap.wrap(unit.name, 10)[:3])
            draw.multiline_text((x + tile / 2, ty + tile / 2), label, font=_font(15), fill=TEXT, anchor="mm", align="center")
        items_w = min(len(unit.items), 3) * (item + 2) - 2
        for i, it in enumerate(unit.items[:3]):
            ix = int(x + (tile - items_w) / 2 + i * (item + 2))
            iy = ty + tile + 6
            item_icon = _icon(icons, ("item", it.id), item)
            if item_icon:
                image.paste(item_icon, (ix, iy), item_icon)
            else:
                draw.rectangle((ix, iy, ix + item, iy + item), fill=PANEL)

    y = PAD + 120 + unit_rows * (tile + 26 + item + 24) + 10
    if card.traits:
        y = _trait_chips(draw, image, icons, card.traits, PAD, y, small) + 30

    for index, aug in enumerate(card.augments):
        row, col = divmod(index, 3)
        x, ay = PAD + col * 372, y + row * 76
        icon = _icon(icons, ("augment", aug.id), 52)
        draw.rounded_rectangle((x, ay, x + 360, ay + 64), radius=10, fill=PANEL)
        if icon:
            image.paste(icon, (x + 6, ay + 6), icon)
        draw.text((x + 70, ay + 32), aug.name, font=small, fill=TEXT, anchor="lm")
    if card.augments:
        y += aug_rows * 76 - 12
    else:
        y -= 30 if card.traits else 0
    return _png(image.crop((0, 0, WIDTH, min(height, y + PAD))))


def render_profile(card: ProfileCard, icons: dict) -> bytes:
    title, big, mid, small = _font(40), _font(56), _font(28), _font(22)
    height = 560 if card.stats else 330
    image = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(image)

    draw.text((PAD, PAD), card.riot_id, font=title, fill=TEXT)
    draw.text((WIDTH - PAD, PAD + 10), card.region, font=mid, fill=MUTED, anchor="ra")
    rank_color = TIER_COLORS.get(card.rank.tier, TEXT) if card.rank else MUTED
    draw.text((PAD, PAD + 70), card.rank.label if card.rank else "Unranked", font=big, fill=rank_color)

    y = PAD + 170
    s = card.stats
    if s is None:
        draw.text((PAD, y), "No recent ranked games to show.", font=mid, fill=MUTED)
        return _png(image)

    boxes = [("Games", str(s.games)), ("1st places", str(s.firsts)), ("Top 4", f"{s.top4_rate}%"), ("Avg place", f"{s.avg_placement:.1f}")]
    box_w = (WIDTH - 2 * PAD - 3 * 20) // 4
    for i, (label, value) in enumerate(boxes):
        x = PAD + i * (box_w + 20)
        draw.rounded_rectangle((x, y, x + box_w, y + 130), radius=14, fill=PANEL)
        draw.text((x + box_w / 2, y + 52), value, font=big, fill=TEXT, anchor="mm")
        draw.text((x + box_w / 2, y + 104), label, font=small, fill=MUTED, anchor="mm")

    y += 160
    if card.top_traits:
        draw.text((PAD, y), "Most played traits", font=small, fill=MUTED)
        _trait_chips(draw, image, icons, [TraitView(t.id, t.name, 0, 4) for t in card.top_traits], PAD, y + 34, small)
    draw.text((WIDTH - PAD, height - PAD), f"Last {s.games} ranked game{'s' if s.games != 1 else ''}", font=small, fill=MUTED, anchor="rd")
    return _png(image)


def render_ladder(card: LadderCard, icons: dict) -> bytes:
    title, mid, small = _font(40), _font(28), _font(22)
    row_h = 76
    height = PAD + 80 + len(card.rows) * (row_h + 10) + PAD
    image = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(image)
    draw.text((PAD, PAD), f"{card.server} TFT ladder", font=title, fill=TEXT)

    y = PAD + 80
    for row in card.rows:
        draw.rounded_rectangle((PAD, y, WIDTH - PAD, y + row_h), radius=12, fill=PANEL)
        circle = MEDAL_COLORS.get(row.position, (70, 74, 82))
        draw.ellipse((PAD + 16, y + 14, PAD + 64, y + 62), fill=circle)
        draw.text((PAD + 40, y + 38), str(row.position), font=mid, fill=BG if row.position in MEDAL_COLORS else TEXT, anchor="mm")
        draw.text((PAD + 84, y + 24), row.name, font=mid, fill=TEXT, anchor="lm")
        draw.text((PAD + 84, y + 56), row.riot_id, font=small, fill=MUTED, anchor="lm")
        rank_text = row.rank.label if row.rank else "Unranked"
        rank_color = TIER_COLORS.get(row.rank.tier, TEXT) if row.rank else MUTED
        draw.text((WIDTH - PAD - 20, y + row_h / 2), rank_text, font=mid, fill=rank_color, anchor="rm")
        y += row_h + 10
    return _png(image)


# ---------------------------------------------------------------- icons each card needs


def profile_icons(card: ProfileCard):
    return [("trait", t.id) for t in card.top_traits]


def last_game_icons(card: LastGameCard):
    wanted = [("champion", u.id) for u in card.units]
    wanted += [("item", i.id) for u in card.units for i in u.items]
    wanted += [("trait", t.id) for t in card.traits]
    wanted += [("augment", a.id) for a in card.augments]
    return wanted


def ladder_icons(card: LadderCard):
    return []


KINDS = {
    ProfileCard: (render_profile, profile_icons, profile_embed, "tft-profile.png"),
    LastGameCard: (render_last_game, last_game_icons, last_game_embed, "tft-last-game.png"),
    LadderCard: (render_ladder, ladder_icons, ladder_embed, "tft-ladder.png"),
}


async def card_or_embed(static: StaticData, card) -> dict:
    """Keyword arguments for sending `card`: {"file": ...} with the image, or {"embed": ...} if drawing fails."""
    render, wanted, embed, filename = KINDS[type(card)]
    try:
        if static.version is None:
            raise IconsUnavailable("Data Dragon hasn't loaded")
        icons = await static.icons(wanted(card))
        png = await asyncio.to_thread(render, card, icons)
        return {"file": discord.File(io.BytesIO(png), filename=filename)}
    except Exception:
        log.warning("Could not draw %s, sending text instead", filename, exc_info=True)
        return {"embed": embed(card)}
