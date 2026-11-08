"""Safe second-pass Discord cleanup. Never deletes channels or categories."""
import discord
from discord import app_commands

DESTINATIONS = {
    "dashboard-videos": "HUB COMMAND CENTER",
    "algo-lab-videos": "ACADEMY & TRADING",
    "education-videos": "ACADEMY & TRADING",
    "channels": "COMMUNITY",
}
PROTECTED = {"rules", "verify-x", "moderator-only", "bot-commands"}
DUPLICATE_NAMES = {"promo-codes", "dashboard", "games-and-events"}


def cleanup_plan(guild):
    cats = {c.name.casefold(): c for c in guild.categories}
    moves, notices = [], []
    for name, dest in DESTINATIONS.items():
        matches = [c for c in guild.text_channels if c.name == name]
        target = cats.get(dest.casefold())
        if not target:
            notices.append(f"Missing destination {dest}; skip #{name}")
        elif len(matches) != 1:
            notices.append(f"#{name}: {len(matches)} matches; skip")
        elif matches[0].category_id != target.id:
            moves.append((matches[0], target))
    for name in sorted(DUPLICATE_NAMES):
        matches = [c for c in guild.text_channels if c.name == name]
        if len(matches) > 1:
            notices.append("Duplicate #" + name + ": " + ", ".join(
                f"ID {c.id} in {c.category.name if c.category else 'uncategorized'}" for c in matches))
    old = ("Text Channels", "Voice Channels", "PERSONAL HUB", "TRADING",
           "AFFILIATES & MANAGERS", "EDUCATION", "BOT COMMANDS", "Gaming Network — Start Here")
    for cat in guild.categories:
        if cat.name in old:
            notices.append(f"Legacy category {cat.name}: {len(cat.channels)} channels; retained")
    return moves, notices


def cleanup_preview(guild):
    moves, notices = cleanup_plan(guild)
    lines = [f"Second-pass cleanup for {guild.name}",
             f"Safe moves: {len(moves)}",
             *[f"#{ch.name} (ID {ch.id}) -> {cat.name}" for ch, cat in moves],
             "Duplicates/legacy categories (no automatic deletion):",
             *notices,
             "No permissions, roles, messages, channel IDs, or categories will be deleted."]
    return "\n".join(lines)[:1900]


def register_server_cleanup(tree):
    @tree.command(name="server_cleanup", description="Owner-only second-pass cleanup of XYZ.HUB")
    @app_commands.describe(mode="preview is read-only; apply only moves four safe, uniquely named text channels")
    @app_commands.choices(mode=[
        app_commands.Choice(name="preview", value="preview"),
        app_commands.Choice(name="apply", value="apply"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def server_cleanup(interaction: discord.Interaction, mode: app_commands.Choice[str]):
        guild = interaction.guild
        if not guild or interaction.user.id != guild.owner_id:
            return await interaction.response.send_message("Server owner only.", ephemeral=True)
        if mode.value == "preview":
            return await interaction.response.send_message(cleanup_preview(guild), ephemeral=True)
        if not guild.me or not guild.me.guild_permissions.manage_channels:
            return await interaction.response.send_message("Bot needs Manage Channels.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        moves, notices = cleanup_plan(guild)
        done, errors = [], []
        for ch, target in moves:
            if ch.name in PROTECTED or ch.name in DUPLICATE_NAMES:
                continue
            try:
                await ch.edit(category=target, sync_permissions=False,
                              reason="Owner requested XYZ.HUB second-pass cleanup")
                done.append(f"#{ch.name} -> {target.name}")
            except (discord.Forbidden, discord.HTTPException) as exc:
                errors.append(f"#{ch.name}: {type(exc).__name__}")
        result = (f"Cleanup: {len(done)} moved; {len(errors)} errors.\n"
                  + "\n".join(done + errors)
                  + f"\n{len(notices)} duplicate/legacy notices remain. "
                    "No channels or categories deleted. Run preview for IDs.")
        await interaction.followup.send(result[:1900], ephemeral=True)
