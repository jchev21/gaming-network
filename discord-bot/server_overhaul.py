"""Owner-only, reversible-by-hand Discord channel organization.

No deletion, role changes, permission sync, or message migration.
Preview and apply share the same deterministic planning logic.
"""
import discord
from discord import app_commands

LAYOUT = (
    ("START HERE", ("rules", "start-here", "verify-x", "announcements")),
    ("COMMUNITY", ("suggestions", "gaming-videos", "affiliate-help")),
    ("HUB COMMAND CENTER", ("hub", "dashboard", "codes", "promo-codes", "code-drops", "giveaways", "alerts", "calendar")),
    ("GAMES & COMPETITIONS", ("games", "games-and-events", "rewards-and-points")),
    ("ACADEMY & TRADING", ("education", "algo-lab", "payout-reports", "scaling-vs-payouts")),
    ("STAFF & OPERATIONS", ("moderator-only", "bot-commands")),
)
# Existing duplicate names are deliberately preserved. Only move a uniquely
# identifiable text channel; ambiguous matches require manual owner review.
# Channels not named here, including voice, remain untouched.
TARGET_NAME = "XYZ.HUB"


def plan(guild):
    categories = {c.name.casefold(): c for c in guild.categories}
    assignments = []
    warnings = []
    for cat_name, names in LAYOUT:
        category = categories.get(cat_name.casefold())
        for name in names:
            matches = [ch for ch in guild.text_channels if ch.name == name]
            if len(matches) > 1:
                warnings.append(f"Duplicate #{name} ({len(matches)}): left unchanged")
            elif len(matches) == 1:
                ch = matches[0]
                if ch.category_id != (category.id if category else None):
                    assignments.append((cat_name, ch))
            else:
                warnings.append(f"Missing #{name}: not created")
    return assignments, warnings


def render_preview(guild):
    moves, warnings = plan(guild)
    existing = {c.name.casefold() for c in guild.categories}
    creates = [name for name, _ in LAYOUT if name.casefold() not in existing]
    lines = [
        f"Server: {guild.name} -> {TARGET_NAME}",
        f"Categories to create: {', '.join(creates) if creates else 'none'}",
        f"Existing channels to move: {len(moves)}",
        *[f"#{ch.name} -> {cat}" for cat, ch in moves[:22]],
        f"Ambiguities/missing channels: {len(warnings)}",
        *warnings[:8],
        "No channels/messages deleted. No roles/overwrites changed.",
    ]
    return "\n".join(lines)[:1850]


def register_server_overhaul(tree):
    @tree.command(name="server_setup", description="Owner-only XYZ.HUB channel overhaul: preview or apply")
    @app_commands.describe(mode="preview shows changes; apply reorganizes channels and renames server")
    @app_commands.choices(mode=[
        app_commands.Choice(name="preview", value="preview"),
        app_commands.Choice(name="apply", value="apply"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def server_setup(interaction: discord.Interaction, mode: app_commands.Choice[str]):
        guild = interaction.guild
        if guild is None or interaction.user.id != guild.owner_id:
            return await interaction.response.send_message("Only the server owner can run this inside the server.", ephemeral=True)
        member = guild.get_member(interaction.user.id)
        me = guild.me
        if not member or not member.guild_permissions.administrator:
            return await interaction.response.send_message("Administrator permission required.", ephemeral=True)
        if mode.value == "preview":
            return await interaction.response.send_message(render_preview(guild), ephemeral=True)
        if not me or not (me.guild_permissions.manage_channels and me.guild_permissions.manage_guild):
            return await interaction.response.send_message("Bot requires Manage Channels and Manage Server. No changes made.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        successes, errors = [], []
        # Build/reuse categories first; never synchronize channel permissions.
        target_categories = {}
        for index, (name, _) in enumerate(LAYOUT):
            cat = discord.utils.get(guild.categories, name=name)
            try:
                if cat is None:
                    cat = await guild.create_category(name, reason="Owner-approved XYZ.HUB overhaul")
                await cat.edit(position=index, reason="Owner-approved XYZ.HUB category order")
                target_categories[name] = cat
            except (discord.Forbidden, discord.HTTPException) as exc:
                errors.append(f"Category {name}: {type(exc).__name__}")
        moves, warnings = plan(guild)
        for name, channel in moves:
            cat = target_categories.get(name)
            if not cat:
                continue
            try:
                await channel.edit(category=cat, sync_permissions=False, reason="Owner-approved XYZ.HUB overhaul")
                successes.append(f"#{channel.name}")
            except (discord.Forbidden, discord.HTTPException) as exc:
                errors.append(f"#{channel.name}: {type(exc).__name__}")
        try:
            if guild.name != TARGET_NAME:
                await guild.edit(name=TARGET_NAME, reason="Owner-approved server rename")
                successes.append("server renamed XYZ.HUB")
        except (discord.Forbidden, discord.HTTPException) as exc:
            errors.append(f"Server rename: {type(exc).__name__}")
        message = (f"Overhaul complete: {len(successes)} updates; {len(errors)} errors.\n"
                   + "\n".join(errors[:8]) + f"\nPreserved duplicates: {sum('Duplicate' in w for w in warnings)}."
                   + "\nReview permissions and category order manually before inviting members.")
        await interaction.followup.send(message[:1900], ephemeral=True)
