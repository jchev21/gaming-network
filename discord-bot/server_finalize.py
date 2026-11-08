"""Owner-only non-destructive final category cleanup.

Moves out-of-scope channels into a private archive, never deletes them.
Channel IDs, messages, integrations and webhooks are preserved.
"""
import discord
from discord import app_commands

ALLOWED = {
    "ACADEMY & TRADING": {"academy-coming-soon", "education", "watchlist", "algo-lab"},
    "AFFILIATE": {"affiliate-coming-soon", "affiliate-controls", "affiliate-announcements",
                  "affiliate-metrics", "affiliate-community", "affiliate-games", "affiliate-news"},
    "MANAGER": {"manager-coming-soon", "manager-controls", "manager-affiliates",
                "manager-community", "manager-games", "manager-news"},
}
ARCHIVE = "XYZ.HUB PRIVATE ARCHIVE"
PROTECTED_NAMES = {"rules", "verify-x", "announcements", "start-here",
                   "moderator-only", "bot-commands"}
# Duplicates are integration-sensitive; archive only after explicit ID audit.
INTEGRATION_SENSITIVE = {"promo-codes", "dashboard", "games-and-events"}
LEGACY_EMPTY = {"EDUCATION", "BOT COMMANDS", "Gaming Network — Start Here"}


def planned_moves(guild):
    moves, held = [], []
    for cat in guild.categories:
        if cat.name not in ALLOWED:
            continue
        for channel in cat.channels:
            if channel.name in ALLOWED[cat.name]:
                continue
            if channel.name in PROTECTED_NAMES or channel.name in INTEGRATION_SENSITIVE:
                held.append(f"#{channel.name} ({channel.id}): protected/integration-sensitive")
                continue
            moves.append(channel)
    return moves, held


def preview(guild):
    moves, held = planned_moves(guild)
    lines = [f"XYZ.HUB category cleanup: {len(moves)} archive moves",
             *[f"ARCHIVE #{c.name} ({c.id}) from {c.category.name}" for c in moves],
             f"Held for integration audit: {len(held)}", *held,
             "Archive is private; nothing is deleted. Existing IDs and messages preserved."]
    return "\n".join(lines)[:1900]


def private_overwrites(guild, channel):
    overwrites = dict(channel.overwrites)
    # Role-specific view grants override category @everyone deny.
    # Explicitly deny all guild roles except managed service roles, which
    # must also be denied to avoid inadvertently exposing archived data.
    for role in guild.roles:
        existing = overwrites.get(role, discord.PermissionOverwrite())
        existing.view_channel = False
        overwrites[role] = existing
    # Individual member overrides may also expose channels; clear them.
    for principal, overwrite in list(overwrites.items()):
        if isinstance(principal, discord.Member):
            overwrite.view_channel = False
            overwrites[principal] = overwrite
    return overwrites


def register_server_finalize(tree):
    @tree.command(name="server_finalize", description="Owner-only archive of channels not in approved category lists")
    @app_commands.describe(mode="preview or apply non-destructive private archive")
    @app_commands.choices(mode=[app_commands.Choice(name="preview", value="preview"),
                                app_commands.Choice(name="apply", value="apply")])
    @app_commands.default_permissions(administrator=True)
    async def server_finalize(interaction: discord.Interaction, mode: app_commands.Choice[str]):
        guild = interaction.guild
        if guild is None or interaction.user.id != guild.owner_id:
            return await interaction.response.send_message("Server owner only.", ephemeral=True)
        if mode.value == "preview":
            return await interaction.response.send_message(preview(guild), ephemeral=True)
        if not guild.me or not guild.me.guild_permissions.manage_channels:
            return await interaction.response.send_message("Bot needs Manage Channels.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        archive = discord.utils.get(guild.categories, name=ARCHIVE)
        errors, done = [], []
        if archive is None:
            try:
                archive = await guild.create_category(
                    ARCHIVE, overwrites={guild.default_role:
                    discord.PermissionOverwrite(view_channel=False)},
                    reason="XYZ.HUB owner-approved private archive")
            except (discord.Forbidden, discord.HTTPException) as exc:
                return await interaction.followup.send(
                    f"Archive creation failed: {type(exc).__name__}", ephemeral=True)
        # Archive category must remain private even if previously created.
        try:
            await archive.edit(overwrites={guild.default_role:
                discord.PermissionOverwrite(view_channel=False)},
                reason="Keep XYZ.HUB archive private")
        except (discord.Forbidden, discord.HTTPException) as exc:
            return await interaction.followup.send(
                f"Cannot secure archive: {type(exc).__name__}", ephemeral=True)
        moves, held = planned_moves(guild)
        for ch in moves:
            try:
                await ch.edit(category=archive, overwrites=private_overwrites(guild, ch),
                              sync_permissions=False,
                              reason="XYZ.HUB owner-approved reversible category cleanup")
                done.append(f"#{ch.name} ({ch.id})")
            except (discord.Forbidden, discord.HTTPException) as exc:
                errors.append(f"#{ch.name}: {type(exc).__name__}")
        # No legacy category deletion until all channel references are audited.
        message = (f"Final cleanup: {len(done)} archived, {len(errors)} errors; "
                   f"{len(held)} held for integration audit.\n"
                   + "\n".join(done + errors)
                   + "\nNo channels or categories deleted. Archive is private.")
        await interaction.followup.send(message[:1900], ephemeral=True)
