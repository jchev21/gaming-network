"""XYZ.HUB owner-only launch publisher. Never creates, renames or deletes channels."""
import hashlib
import io
import json
import zipfile
import os
from pathlib import Path

import discord
from discord import app_commands

GUILD_ID = 1566290427366080612
SLOTS = {
    "start": ("START HERE", "whats-to-come"),
    "hub": ("HUB COMMAND CENTER", "coming-soon"),
    "games": ("GAMES & COMPETITIONS", "coming-soon"),
    "academy": ("ACADEMY", "academy-coming-soon"),
    "trading": ("TRADING", "coming-soon"),
    "manager": ("MANAGER", "manager-coming-soon"),
    "affiliate": ("AFFILIATE", "affiliate-coming-soon"),
    "firms": ("PROPFIRMS-HUB", "coming-soon"),
}
MEDIA_KINDS = ("full", "short", "promo", "invite")
VIDEO_SLUGS = {"start": "01_start_here_network", "hub": "02_hub_command_center", "games": "03_games_competitions", "academy": "04_academy_algo_lab", "trading": "05_trading_ai_journals", "manager": "06_manager_team_control", "affiliate": "07_affiliate_creator_studio", "firms": "08_prop_firm_command_center"}
BUNDLE_MAP = {}
for _key, _stem in VIDEO_SLUGS.items():
    BUNDLE_MAP[f"videos/full/{_stem}.mp4"] = (_key, "full")
    BUNDLE_MAP[f"videos/shorts/{_stem}_SHORT.mp4"] = (_key, "short")
BUNDLE_MAP.update({
    "videos/promos/01_full_network_promo.mp4": ("start", "promo"),
    "videos/promos/02_join_as_player.mp4": ("start", "invite"),
    "videos/promos/03_invite_prop_firms.mp4": ("firms", "promo"),
    "videos/promos/04_request_affiliate_partnership.mp4": ("affiliate", "promo"),
})
MAX_MEDIA_BYTES = 20 * 1024 * 1024

def clean(s):
    return str(s).strip().casefold()

def destination(guild, key):
    category_name, channel_name = SLOTS[key]
    matches = [
        ch for ch in guild.text_channels
        if ch.category is not None
        and clean(ch.category.name) == clean(category_name)
        and clean(ch.name) == clean(channel_name)
    ]
    if len(matches) != 1:
        raise ValueError(f"{key}: expected one {category_name} / #{channel_name}; found {len(matches)}")
    return matches[0]

def check_owner(interaction):
    return (
        interaction.guild is not None
        and interaction.guild.id == GUILD_ID
        and interaction.guild.owner_id == interaction.user.id
    )

def load_json(path, fallback):
    if not path.is_file():
        return fallback
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else fallback
    except (ValueError, OSError):
        return fallback

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)

def media_path(media_root, key, kind):
    return media_root / f"{key}_{kind}.mp4"

def media_ready(media_root, key):
    return all(media_path(media_root, key, kind).is_file() for kind in ("full", "short"))

def compose_embed(key, row):
    body = str(row["description"]).replace(
        "🎬 **Video preview attached:** Full walkthrough (and short preview).",
        "🎬 **Preview videos:** full walkthrough and short version attached."
    )
    if len(body) > 4000:
        raise ValueError(f"{key}: embed description exceeds 4000 characters")
    embed = discord.Embed(
        title=str(row["title"])[:256],
        description=body,
        color=discord.Color(0xA78BFA),
    )
    embed.set_footer(text=f"XYZ.HUB concept preview • simulated data • XYZHUB-LAUNCH:{key}")
    return embed

def registered_message(message, key):
    return any(
        (embed.footer and embed.footer.text and f"XYZHUB-LAUNCH:{key}" in embed.footer.text)
        for embed in message.embeds
    )

def register_launch_publisher(tree, data_dir):
    root = Path(data_dir) / "launch_publisher"
    media_root = root / "media"
    media_root.mkdir(parents=True, exist_ok=True)
    state_path = root / "state.json"
    content_path = Path(__file__).with_name("launch_content.json")
    content = load_json(content_path, {})
    rows = {x.get("key"): x for x in content.get("messages", []) if isinstance(x, dict)}
    group = app_commands.Group(name="launch", description="XYZ.HUB launch publishing controls")

    async def deny_if_needed(interaction):
        if not check_owner(interaction):
            await interaction.response.send_message("XYZ.HUB server owner only.", ephemeral=True)
            return True
        return False

    def audit(guild):
        state = load_json(state_path, {"messages": {}})
        issues, info, targets = [], [], {}
        for key in SLOTS:
            try:
                ch = destination(guild, key)
                targets[key] = ch
                old = state.get("messages", {}).get(key)
                if old and int(old["channel_id"]) != ch.id:
                    issues.append(f"{key}: channel changed from recorded ID; blocked")
                missing = [k for k in ("full", "short") if not media_path(media_root, key, k).is_file()]
                if key not in rows:
                    issues.append(f"{key}: content missing")
                info.append(f"{key}: #{ch.name} ({ch.id}) | {'POSTED' if old else 'not posted'} | media: {'ready' if not missing else 'missing ' + ','.join(missing)}")
                if missing:
                    issues.append(f"{key}: upload {', '.join(missing)}")
            except (ValueError, KeyError) as e:
                issues.append(str(e))
        return state, targets, issues, info

    @group.command(name="preview", description="Read-only channel and video preflight; publishes nothing")
    async def preview(interaction: discord.Interaction):
        if await deny_if_needed(interaction):
            return
        _, _, issues, info = audit(interaction.guild)
        msg = "**XYZ.HUB launch preview (NO CHANGES)**\n" + "\n".join(info)
        msg += "\n\n**Publish blockers:** " + (", ".join(issues) if issues else "none")
        await interaction.response.send_message(msg[:1950], ephemeral=True)

    @group.command(name="status", description="Show saved post IDs and media readiness")
    async def status(interaction: discord.Interaction):
        if await deny_if_needed(interaction):
            return
        state, _, _, info = audit(interaction.guild)
        await interaction.response.send_message(
            ("**Recorded messages:** " + str(len(state.get("messages", {}))) + "\n" + "\n".join(info))[:1950],
            ephemeral=True,
        )

    @group.command(name="upload", description="Owner uploads the full/short demo for one category")
    @app_commands.describe(slot="start, hub, games, academy, trading, manager, affiliate or firms",
                           full="Full category walkthrough MP4", short="Short category walkthrough MP4",
                           promo="Optional category promo MP4")
    async def upload(interaction: discord.Interaction, slot: str,
                     full: discord.Attachment | None = None,
                     short: discord.Attachment | None = None,
                     promo: discord.Attachment | None = None):
        if await deny_if_needed(interaction):
            return
        key = clean(slot)
        if key not in SLOTS:
            return await interaction.response.send_message("Unknown category. Use /launch preview for category names.", ephemeral=True)
        files = {"full": full, "short": short, "promo": promo}
        files = {k: v for k, v in files.items() if v is not None}
        if not files:
            return await interaction.response.send_message("Attach at least one MP4.", ephemeral=True)
        for kind, attachment in files.items():
            if not attachment.filename.lower().endswith(".mp4") or attachment.size > MAX_MEDIA_BYTES or attachment.size < 1000:
                return await interaction.response.send_message(f"{kind}: expected MP4 under 20MB.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        saved = []
        for kind, attachment in files.items():
            raw = await attachment.read()
            if len(raw) > MAX_MEDIA_BYTES or len(raw) < 1000 or raw[4:8] != b"ftyp":
                return await interaction.followup.send(f"{kind}: invalid MP4 or too large; nothing else changed.", ephemeral=True)
            path = media_path(media_root, key, kind)
            tmp = path.with_suffix(".upload")
            tmp.write_bytes(raw)
            os.replace(tmp, path)
            saved.append(f"{kind} ({len(raw) // 1024} KB, SHA256 {hashlib.sha256(raw).hexdigest()[:10]})")
        await interaction.followup.send(f"Saved {key}: " + "; ".join(saved), ephemeral=True)

    @group.command(name="import_zip", description="Import official XYZ.HUB MP4 bundle (one of four small ZIPs)")
    @app_commands.describe(bundle="ZIP containing the original videos/full, videos/shorts or videos/promos paths")
    async def import_zip(interaction: discord.Interaction, bundle: discord.Attachment):
        if await deny_if_needed(interaction):
            return
        if not bundle.filename.lower().endswith(".zip") or bundle.size > 12 * 1024 * 1024:
            return await interaction.response.send_message("Expected a ZIP under 12 MB. Use a numbered XYZ.HUB upload part.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            compressed = await bundle.read()
            with zipfile.ZipFile(io.BytesIO(compressed), "r") as archive:
                entries = [x for x in archive.infolist() if not x.is_dir()]
                if not entries or len(entries) > 22 or len({x.filename for x in entries}) != len(entries):
                    raise ValueError("Unexpected number of files or duplicate paths")
                if any(x.filename not in BUNDLE_MAP or x.file_size < 1000
                       or x.file_size > MAX_MEDIA_BYTES or (x.flag_bits & 1) for x in entries):
                    raise ValueError("Bundle contains unrecognized, oversized or encrypted media")
                if sum(x.file_size for x in entries) > 60 * 1024 * 1024:
                    raise ValueError("Uncompressed bundle size is too large")
                verified = []
                for item in entries:
                    data = archive.read(item)
                    if len(data) != item.file_size or data[4:8] != b"ftyp":
                        raise ValueError("Non-MP4 content or incorrect size: " + item.filename)
                    verified.append((BUNDLE_MAP[item.filename], data))
            # All entries validated before writing any files.
            for (key, kind), raw in verified:
                p = media_path(media_root, key, kind)
                tmp = p.with_suffix(".upload")
                tmp.write_bytes(raw)
                os.replace(tmp, p)
            uploaded = ", ".join(f"{key}:{kind}" for (key, kind), _ in verified)
            await interaction.followup.send(
                f"Imported {len(verified)} MP4s into the protected Railway media volume.\n{uploaded}"[:1900],
                ephemeral=True,
            )
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as e:
            await interaction.followup.send(
                f"ZIP import rejected; no announcement posted: {type(e).__name__}: {str(e)[:300]}",
                ephemeral=True,
            )

    @group.command(name="publish", description="Post approved eight launch presentations once, with videos")
    async def publish(interaction: discord.Interaction):
        if await deny_if_needed(interaction):
            return
        state, targets, issues, _ = audit(interaction.guild)
        if issues:
            return await interaction.response.send_message(
                "Publishing blocked; run /launch preview. Missing assets or channel mismatch:\n" +
                "\n".join(issues)[:1600], ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        posted, failures = [], []
        for key, channel in targets.items():
            if state.get("messages", {}).get(key):
                continue
            perms = channel.permissions_for(interaction.guild.me)
            if not (perms.view_channel and perms.send_messages and perms.embed_links and perms.attach_files):
                failures.append(f"{key}: bot lacks Send/Embed/Attach permission")
                break
            items = [media_path(media_root, key, k) for k in MEDIA_KINDS if media_path(media_root, key, k).is_file()]
            try:
                files = [discord.File(str(p), filename=p.name) for p in items]
                msg = await channel.send(
                    embed=compose_embed(key, rows[key]),
                    files=files,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                state.setdefault("messages", {})[key] = {"channel_id": channel.id, "message_id": msg.id}
                atomic_json(state_path, state)
                posted.append(f"{key}: {msg.id}")
            except (discord.HTTPException, OSError, ValueError) as e:
                failures.append(f"{key}: {type(e).__name__}: {str(e)[:100]}")
                break
        report = f"Newly published: {len(posted)} / 8\n" + "\n".join(posted + failures)
        report += "\nExisting recorded messages were skipped. State is saved after each successful post."
        await interaction.followup.send(report[:1900], ephemeral=True)

    @group.command(name="refresh", description="Update existing launch copy without duplicating posts or touching attachments")
    async def refresh(interaction: discord.Interaction):
        if await deny_if_needed(interaction):
            return
        state, targets, _, _ = audit(interaction.guild)
        await interaction.response.defer(ephemeral=True, thinking=True)
        done, issues = [], []
        for key, rec in state.get("messages", {}).items():
            ch = targets.get(key)
            if not ch or ch.id != int(rec["channel_id"]):
                issues.append(f"{key}: destination mismatch")
                continue
            try:
                msg = await ch.fetch_message(int(rec["message_id"]))
                if not registered_message(msg, key):
                    issues.append(f"{key}: marker mismatch; untouched")
                    continue
                await msg.edit(embed=compose_embed(key, rows[key]), allowed_mentions=discord.AllowedMentions.none())
                done.append(key)
            except (discord.HTTPException, OSError, KeyError, ValueError) as e:
                issues.append(f"{key}: {type(e).__name__}")
        await interaction.followup.send(("Updated copy: " + ", ".join(done) + "\n" + "\n".join(issues))[:1900], ephemeral=True)

    @group.command(name="rollback", description="Remove only verified launch posts previously recorded by this publisher")
    async def rollback(interaction: discord.Interaction):
        if await deny_if_needed(interaction):
            return
        state, targets, _, _ = audit(interaction.guild)
        await interaction.response.defer(ephemeral=True, thinking=True)
        done, issues = [], []
        for key, rec in list(state.get("messages", {}).items()):
            ch = targets.get(key)
            if not ch or ch.id != int(rec["channel_id"]):
                issues.append(f"{key}: channel mismatch; preserved")
                continue
            try:
                msg = await ch.fetch_message(int(rec["message_id"]))
                if not registered_message(msg, key):
                    issues.append(f"{key}: marker mismatch; preserved")
                    continue
                await msg.delete(reason="Owner-triggered XYZ.HUB launch rollback")
                del state["messages"][key]
                atomic_json(state_path, state)
                done.append(key)
            except discord.NotFound:
                issues.append(f"{key}: message missing; record preserved for review")
            except (discord.HTTPException, OSError, KeyError, ValueError) as e:
                issues.append(f"{key}: {type(e).__name__}")
        await interaction.followup.send(("Removed launch posts: " + ", ".join(done) + "\n" + "\n".join(issues))[:1900], ephemeral=True)

    @group.command(name="convert", description="Explicitly attempt to convert one existing category channel to Announcement type")
    @app_commands.describe(slot="Category key; no channel recreation")
    async def convert(interaction: discord.Interaction, slot: str):
        if await deny_if_needed(interaction):
            return
        key = clean(slot)
        if key not in SLOTS:
            return await interaction.response.send_message("Unknown category key.", ephemeral=True)
        try:
            channel = destination(interaction.guild, key)
            if channel.type == discord.ChannelType.news:
                return await interaction.response.send_message("Already an Announcement channel.", ephemeral=True)
            if not interaction.guild.me.guild_permissions.manage_channels:
                raise ValueError("Bot needs Manage Channels")
            await channel.edit(type=discord.ChannelType.news, reason="Owner explicitly requested XYZ.HUB announcement channel")
            await interaction.response.send_message(
                f"Requested conversion of #{channel.name}. Verify channel type in Discord.", ephemeral=True
            )
        except (discord.HTTPException, ValueError) as e:
            await interaction.response.send_message(
                f"Discord could not convert this channel. No replacement created: {type(e).__name__}: {str(e)[:250]}",
                ephemeral=True,
            )

    tree.add_command(group)


async def convert_announcement_channels_once(bot, data_dir):
    """One-time owner-requested conversion. Exact existing category/channel only.

    No channel recreation, category changes, role overwrites or crossposting.
    """
    await bot.wait_until_ready()
    try:
        guild = bot.get_guild(GUILD_ID)
        if guild is None:
            print("XYZ_COMING_SOON_CONVERSION blocked: target guild unavailable")
            return
        if "NEWS" not in guild.features and "COMMUNITY" not in guild.features:
            print("XYZ_COMING_SOON_CONVERSION blocked: server announcement feature absent")
            return
        state = Path(data_dir) / "launch_publisher" / "coming_soon_converted_v1.json"
        if state.is_file():
            print("XYZ_COMING_SOON_CONVERSION already recorded; nothing to change")
            return
        # Refuse all conversions if any channel name/category mapping is absent or ambiguous.
        targets = {key: destination(guild, key) for key in SLOTS}
        results = {"converted": {}, "already": [], "blocked": {}}
        for key, ch in targets.items():
            if ch.type == discord.ChannelType.news:
                results["already"].append(key)
                continue
            if not ch.permissions_for(guild.me).manage_channels:
                results["blocked"][key] = "bot lacks Manage Channels for this category"
                continue
            try:
                updated = await ch.edit(
                    type=discord.ChannelType.news,
                    reason="Owner-requested XYZ.HUB Coming Soon Announcement channel conversion",
                )
                if updated is not None and updated.type == discord.ChannelType.news:
                    results["converted"][key] = ch.id
                else:
                    results["blocked"][key] = "Discord did not confirm Announcement type"
            except (discord.Forbidden, discord.HTTPException, ValueError, TypeError) as exc:
                results["blocked"][key] = type(exc).__name__
        if not results["blocked"]:
            state.parent.mkdir(parents=True, exist_ok=True)
            temp = state.with_suffix(".tmp")
            temp.write_text(json.dumps(results, sort_keys=True, indent=2), encoding="utf-8")
            os.replace(temp, state)
        print("XYZ_COMING_SOON_CONVERSION " + json.dumps(results, sort_keys=True))
    except Exception as exc:
        print("XYZ_COMING_SOON_CONVERSION_FAILED " + type(exc).__name__ + ": " + str(exc)[:160])
