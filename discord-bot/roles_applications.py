"""Batch 2 — START HERE / get-your-roles panel + partner applications.

Security contract (issue #97):
- Never self-assign privileged roles or grant Member from a button alone.
- Rules Accepted remains native Discord screening + existing onboarding_roles path.
- Hub Member eligibility is checked server-side (identity + Rules Accepted);
  actual grant still goes through the signed member-grant path when enabled.
- Affiliate and Prop Firm are application-only; staff must approve in private channels.
- All mutations are audited. Fail closed on missing config or hierarchy.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Optional

import discord
from discord import app_commands

from onboarding_roles import (
    RULES_ROLE_NAME,
    MEMBER_ROLE_NAME,
    get_unique_role,
    roles_named,
    can_assign,
    dangerous_member_role,
    member_passed_rules,
    screening_enabled,
)
from discord_bot_change_bridge.preflight import TARGET_GUILD_ID

# ---------------------------------------------------------------------------
# Role names (exact)
# ---------------------------------------------------------------------------
HUB_MEMBER_ROLE_NAME = "Hub Member"          # product name; may alias Member
AFFILIATE_ROLE_NAME = "Affiliate"
PROP_FIRM_ROLE_NAME = "Prop Firm"

START_CATEGORY_HINTS = ("start here", "gaming network — start here")
STAFF_CATEGORY_HINTS = ("staff & operations", "staff and operations")
GET_ROLES_CHANNEL = "get-your-roles"
AFFILIATE_APP_CHANNEL = "affiliate-applications"
PROP_APP_CHANNEL = "prop-firm-applications"

APPLICATION_TYPES = ("affiliate", "prop_firm")
APP_STATUSES = ("pending", "approved", "rejected", "info_requested")

MARKER = "XYZ.HUB:ROLES-PANEL-2026-11-08"


def _owner_authorized(interaction: discord.Interaction) -> bool:
    if interaction.guild is None or int(interaction.guild.id) != TARGET_GUILD_ID:
        return False
    if int(interaction.user.id) != int(getattr(interaction.guild, "owner_id", 0)):
        return False
    allowlist = {
        int(x.strip())
        for x in (os.getenv("CHANGE_BRIDGE_OWNER_IDS", "") or "").split(",")
        if x.strip().isdigit()
    }
    return int(interaction.user.id) in allowlist


def _staff_authorized(interaction: discord.Interaction) -> bool:
    """Owner or members with Manage Roles (staff)."""
    if interaction.guild is None or int(interaction.guild.id) != TARGET_GUILD_ID:
        return False
    if _owner_authorized(interaction):
        return True
    perms = getattr(interaction.user, "guild_permissions", None)
    return bool(perms and getattr(perms, "manage_roles", False))


def _find_category(guild: discord.Guild, hints: tuple[str, ...]) -> Optional[discord.CategoryChannel]:
    matches = [
        c for c in guild.categories
        if c.name.strip().casefold() in hints
    ]
    return matches[0] if len(matches) == 1 else None


def _find_text(guild: discord.Guild, name: str, category: Optional[discord.CategoryChannel] = None) -> Optional[discord.TextChannel]:
    channels = [
        c for c in guild.text_channels
        if c.name.strip().casefold() == name.casefold()
        and (category is None or c.category_id == category.id)
    ]
    return channels[0] if len(channels) == 1 else None


def private_queue_safe(guild: discord.Guild, channel: Optional[discord.TextChannel]) -> bool:
    """Only explicitly private channels may receive application details."""
    return bool(channel and channel.overwrites_for(guild.default_role).view_channel is False)


# ---------------------------------------------------------------------------
# Durable application store (file-backed, fail-closed if unwritable)
# ---------------------------------------------------------------------------

@dataclass
class ApplicationRecord:
    id: str
    type: str                  # affiliate | prop_firm
    applicant_id: str
    applicant_tag: str
    status: str
    answers: dict
    created_at: float
    updated_at: float
    staff_note: str = ""
    reviewed_by: str = ""
    message_id: str = ""       # staff channel message


class ApplicationStore:
    def __init__(self, path: Path):
        self.path = path
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = {str(k): v for k, v in raw.items() if isinstance(v, dict)}
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise RuntimeError("Application store invalid: refusing to overwrite previous data") from exc

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def create(self, rec: ApplicationRecord) -> None:
        self._data[rec.id] = asdict(rec)
        self._persist()

    def get(self, app_id: str) -> Optional[ApplicationRecord]:
        row = self._data.get(app_id)
        if not row:
            return None
        return ApplicationRecord(**{k: row.get(k) for k in ApplicationRecord.__dataclass_fields__})

    def update_status(self, app_id: str, status: str, *, staff_id: str, note: str = "") -> Optional[ApplicationRecord]:
        rec = self.get(app_id)
        if not rec:
            return None
        rec.status = status
        rec.updated_at = time.time()
        rec.reviewed_by = staff_id
        rec.staff_note = (note or "")[:500]
        self._data[app_id] = asdict(rec)
        self._persist()
        return rec

    def list_active(self) -> list[ApplicationRecord]:
        return [self.get(key) for key in self._data if self.get(key) and self.get(key).status in ("pending", "info_requested")]

    def list_for_user(self, user_id: str) -> list[ApplicationRecord]:
        out = []
        for row in self._data.values():
            if str(row.get("applicant_id")) == str(user_id):
                out.append(ApplicationRecord(**{k: row.get(k) for k in ApplicationRecord.__dataclass_fields__}))
        return sorted(out, key=lambda r: r.created_at, reverse=True)


# ---------------------------------------------------------------------------
# Role readiness audit
# ---------------------------------------------------------------------------

def roles_audit(guild: discord.Guild) -> dict[str, Any]:
    rules = get_unique_role(guild, RULES_ROLE_NAME)
    member = get_unique_role(guild, MEMBER_ROLE_NAME)
    hub = get_unique_role(guild, HUB_MEMBER_ROLE_NAME)
    affiliate = get_unique_role(guild, AFFILIATE_ROLE_NAME)
    prop = get_unique_role(guild, PROP_FIRM_ROLE_NAME)
    start = _find_category(guild, START_CATEGORY_HINTS)
    staff = _find_category(guild, STAFF_CATEGORY_HINTS)
    return {
        "screening_enabled": screening_enabled(guild),
        "rules_role": str(rules.id) if rules else None,
        "member_role": str(member.id) if member else None,
        "hub_member_role": str(hub.id) if hub else None,
        "affiliate_role": str(affiliate.id) if affiliate else None,
        "prop_firm_role": str(prop.id) if prop else None,
        "member_role_safe": member is not None and not dangerous_member_role(member),
        "hub_assignable": can_assign(guild, hub) if hub else False,
        "affiliate_assignable": can_assign(guild, affiliate) if affiliate else False,
        "prop_assignable": can_assign(guild, prop) if prop else False,
        "start_category": str(start.id) if start else None,
        "staff_category": str(staff.id) if staff else None,
        "get_your_roles_channel": bool(_find_text(guild, GET_ROLES_CHANNEL, start)),
        "affiliate_app_channel": bool(_find_text(guild, AFFILIATE_APP_CHANNEL, staff)),
        "prop_app_channel": bool(_find_text(guild, PROP_APP_CHANNEL, staff)),
        "note": "Member / Hub Member never granted from a public button alone.",
    }


# ---------------------------------------------------------------------------
# Persistent get-your-roles panel
# ---------------------------------------------------------------------------

def _panel_embed() -> discord.Embed:
    e = discord.Embed(
        title="🎭 XYZ.HUB | Get Your Roles",
        description=(
            "**Roles unlock channels and features. None are self-granted from this panel alone.**\n\n"
            "### 1. Rules Accepted\n"
            "Complete Discord’s native Rules Screening, then use the button in #rules.\n"
            "This is required before any other access.\n\n"
            "### 2. Hub Member\n"
            "Requires Rules Accepted + verified website / X / Discord identity.\n"
            "Grant is performed only by the secure server-to-server path after checks pass.\n"
            "A public button here **cannot** give you Member.\n\n"
            "### 3. Affiliate\n"
            "Apply below. Staff review applications in a private channel.\n\n"
            "### 4. Prop Firm\n"
            "Apply below. Staff review applications in a private channel.\n\n"
            "🔒 Never share passwords, tokens, or private codes. "
            "Demo rewards and partner offers are not active prizes until officially announced."
        ),
        color=discord.Color(0xA78BFA),
    )
    e.set_footer(text=MARKER)
    return e


class GetYourRolesView(discord.ui.View):
    def __init__(self, store: ApplicationStore):
        super().__init__(timeout=None)
        self.store = store
        self.add_item(discord.ui.Button(
            label="Website account", style=discord.ButtonStyle.link,
            url="https://gaming-network-web-production.up.railway.app/account"
        ))
        self.add_item(discord.ui.Button(
            label="Verify X + Discord", style=discord.ButtonStyle.link,
            url="https://x-game-intake-production.up.railway.app/auth/x/start?next=%2Fauth%2Fdiscord%2Fstart"
        ))

    @discord.ui.button(
        label="Check my status",
        custom_id="xyz:roles:status:v1",
        style=discord.ButtonStyle.secondary,
    )
    async def status(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.guild is None or int(interaction.guild.id) != TARGET_GUILD_ID:
            return await interaction.response.send_message("Wrong server.", ephemeral=True)
        try:
            member = await interaction.guild.fetch_member(int(interaction.user.id))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message(
                "Could not verify your membership status.", ephemeral=True
            )
        rules = get_unique_role(interaction.guild, RULES_ROLE_NAME)
        member_role = get_unique_role(interaction.guild, MEMBER_ROLE_NAME)
        hub = get_unique_role(interaction.guild, HUB_MEMBER_ROLE_NAME)
        affiliate = get_unique_role(interaction.guild, AFFILIATE_ROLE_NAME)
        prop = get_unique_role(interaction.guild, PROP_FIRM_ROLE_NAME)

        lines = [
            f"**Rules screening:** {'accepted' if member_passed_rules(member) else 'incomplete'}",
            f"**Rules Accepted role:** {'yes' if rules and rules in member.roles else 'no'}",
            f"**Member role:** {'yes' if member_role and member_role in member.roles else 'no'}",
            f"**Hub Member role:** {'yes' if hub and hub in member.roles else 'no'}",
            f"**Affiliate role:** {'yes' if affiliate and affiliate in member.roles else 'no'}",
            f"**Prop Firm role:** {'yes' if prop and prop in member.roles else 'no'}",
        ]
        apps = self.store.list_for_user(str(interaction.user.id))
        if apps:
            lines.append("\n**Your applications:**")
            for a in apps[:5]:
                lines.append(f"• `{a.type}` — **{a.status}** (id `{a.id[:8]}…`)")
        else:
            lines.append("\nNo partner applications on file.")
        lines.append(
            "\nMember / Hub Member are never granted from this button. "
            "Complete identity linking when available; staff handle partner roles."
        )
        await interaction.response.send_message(
            "\n".join(lines)[:1900], ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @discord.ui.button(
        label="Apply · Affiliate",
        custom_id="xyz:roles:apply-affiliate:v1",
        style=discord.ButtonStyle.primary,
    )
    async def apply_affiliate(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._open_application(interaction, "affiliate")

    @discord.ui.button(
        label="Apply · Prop Firm",
        custom_id="xyz:roles:apply-prop:v1",
        style=discord.ButtonStyle.primary,
    )
    async def apply_prop(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._open_application(interaction, "prop_firm")

    async def _open_application(self, interaction: discord.Interaction, app_type: str):
        if interaction.guild is None or int(interaction.guild.id) != TARGET_GUILD_ID:
            return await interaction.response.send_message("Wrong server.", ephemeral=True)
        try:
            member = await interaction.guild.fetch_member(int(interaction.user.id))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message(
                "Could not verify your membership.", ephemeral=True
            )
        rules_role = get_unique_role(interaction.guild, RULES_ROLE_NAME)
        if not member_passed_rules(member) or rules_role is None or rules_role not in member.roles:
            return await interaction.response.send_message(
                "Complete Discord Rules Screening and receive **Rules Accepted** before applying.",
                ephemeral=True,
            )
        # One pending application per type
        pending = [
            a for a in self.store.list_for_user(str(interaction.user.id))
            if a.type == app_type and a.status == "pending"
        ]
        if pending:
            return await interaction.response.send_message(
                f"You already have a **{app_type}** application in review (status: `{pending[0].status}`).",
                ephemeral=True,
            )
        modal = ApplicationModal(app_type=app_type, store=self.store)
        await interaction.response.send_modal(modal)


class ApplicationModal(discord.ui.Modal):
    def __init__(self, *, app_type: str, store: ApplicationStore):
        title = "Affiliate Application" if app_type == "affiliate" else "Prop Firm Application"
        super().__init__(title=title)
        self.app_type = app_type
        self.store = store
        self.q1 = discord.ui.TextInput(
            label="Company / handle / website",
            placeholder="Official name or public profile URL",
            max_length=120,
            required=True,
        )
        self.q2 = discord.ui.TextInput(
            label="What are you offering / looking for?",
            style=discord.TextStyle.paragraph,
            max_length=800,
            required=True,
        )
        self.q3 = discord.ui.TextInput(
            label="Contact email (optional)",
            required=False,
            max_length=120,
        )
        self.add_item(self.q1)
        self.add_item(self.q2)
        self.add_item(self.q3)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None or int(interaction.guild.id) != TARGET_GUILD_ID:
            return await interaction.response.send_message("Wrong server.", ephemeral=True)

        try:
            member = await interaction.guild.fetch_member(int(interaction.user.id))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message("Could not verify membership.", ephemeral=True)
        rules_role = get_unique_role(interaction.guild, RULES_ROLE_NAME)
        if not member_passed_rules(member) or rules_role is None or rules_role not in member.roles:
            return await interaction.response.send_message("Rules Accepted is required.", ephemeral=True)
        if any(a.type == self.app_type and a.status == "pending" for a in self.store.list_for_user(str(interaction.user.id))):
            return await interaction.response.send_message("An application is already pending.", ephemeral=True)

        staff_cat = _find_category(interaction.guild, STAFF_CATEGORY_HINTS)
        channel_name = AFFILIATE_APP_CHANNEL if self.app_type == "affiliate" else PROP_APP_CHANNEL
        review_ch = _find_text(interaction.guild, channel_name, staff_cat)
        if not private_queue_safe(interaction.guild, review_ch):
            return await interaction.response.send_message(
                "Private staff review channel is not securely configured. Contact an admin.",
                ephemeral=True,
            )

        app_id = f"{self.app_type}-{time.time_ns()}-{interaction.user.id}"
        answers = {
            "company_or_handle": str(self.q1.value).strip()[:120],
            "offering": str(self.q2.value).strip()[:800],
            "contact_email": str(self.q3.value or "").strip()[:120],
        }
        rec = ApplicationRecord(
            id=app_id,
            type=self.app_type,
            applicant_id=str(interaction.user.id),
            applicant_tag=str(getattr(interaction.user, "display_name", interaction.user.name))[:80],
            status="pending",
            answers=answers,
            created_at=time.time(),
            updated_at=time.time(),
        )
        try:
            self.store.create(rec)
        except OSError:
            return await interaction.response.send_message(
                "Could not save application (storage error). Try again later.",
                ephemeral=True,
            )

        embed = discord.Embed(
            title=f"{'Affiliate' if self.app_type == 'affiliate' else 'Prop Firm'} application",
            color=discord.Color(0xA78BFA),
            description=(
                f"**Applicant:** <@{interaction.user.id}> (`{interaction.user.id}`)\n"
                f"**Status:** pending\n"
                f"**ID:** `{app_id}`"
            ),
        )
        embed.add_field(name="Company / handle", value=answers["company_or_handle"] or "—", inline=False)
        embed.add_field(name="Offering / request", value=answers["offering"][:1000] or "—", inline=False)
        if answers["contact_email"]:
            embed.add_field(name="Contact", value=answers["contact_email"], inline=False)
        embed.set_footer(text=f"app:{app_id}")

        view = StaffReviewView(app_id=app_id, store=self.store)
        try:
            msg = await review_ch.send(
                content=f"New **{self.app_type}** application — staff action required.",
                embed=embed,
                view=view,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            rec.message_id = str(msg.id)
            self.store._data[app_id] = asdict(rec)
            self.store._persist()
        except (discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message(
                "Application saved but staff channel post failed. Staff will still see it in the store.",
                ephemeral=True,
            )

        await interaction.response.send_message(
            f"✅ Your **{self.app_type}** application was submitted.\n"
            f"ID: `{app_id}`\n"
            "Staff will review it privately. You can check status from the roles panel.",
            ephemeral=True,
        )


class StaffReviewView(discord.ui.View):
    def __init__(self, *, app_id: str, store: ApplicationStore):
        super().__init__(timeout=None)
        self.app_id = app_id
        self.store = store
        # Unique persistent custom IDs allow safe dispatch after process restarts.
        self.approve.custom_id = f"xyz:app:approve:v1:{app_id}"
        self.reject.custom_id = f"xyz:app:reject:v1:{app_id}"
        self.info.custom_id = f"xyz:app:info:v1:{app_id}"

    async def _act(self, interaction: discord.Interaction, status: str):
        if not _staff_authorized(interaction):
            return await interaction.response.send_message("Staff only.", ephemeral=True)
        rec = self.store.get(self.app_id)
        if not rec:
            return await interaction.response.send_message("Application not found.", ephemeral=True)
        if rec.status not in ("pending", "info_requested"):
            return await interaction.response.send_message(
                f"Already closed (`{rec.status}`).", ephemeral=True
            )

        if status == "approved":
            if os.getenv("GN_MEMBER_GRANT_ENABLED", "false").lower() != "true":
                return await interaction.response.send_message(
                    "Partner role approvals are temporarily held while verified website/X/Discord linking is disabled. "
                    "Application remains pending for staff review.", ephemeral=True
                )
            try:
                applicant = await interaction.guild.fetch_member(int(rec.applicant_id))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return await interaction.response.send_message("Applicant membership cannot be verified.", ephemeral=True)
            rules = get_unique_role(interaction.guild, RULES_ROLE_NAME)
            hub = get_unique_role(interaction.guild, HUB_MEMBER_ROLE_NAME)
            if (not member_passed_rules(applicant) or rules is None or rules not in applicant.roles
                    or hub is None or hub not in applicant.roles):
                return await interaction.response.send_message(
                    "Approval locked: applicant needs verified Rules Accepted + Hub Member. "
                    "The application remains pending until identity linking is complete.", ephemeral=True
                )
        updated = self.store.update_status(
            self.app_id, status,
            staff_id=str(interaction.user.id),
        )
        if not updated:
            return await interaction.response.send_message("Update failed.", ephemeral=True)

        # Role assignment only on approval, only for Affiliate / Prop Firm,
        # and only if the role is safe and assignable. Never Member / Hub Member here.
        granted = False
        grant_msg = ""
        if status == "approved":
            role_name = AFFILIATE_ROLE_NAME if rec.type == "affiliate" else PROP_FIRM_ROLE_NAME
            role = get_unique_role(interaction.guild, role_name)
            if role is None:
                grant_msg = f"Role `{role_name}` missing — mark approved in records only."
            elif dangerous_member_role(role):
                grant_msg = f"Role `{role_name}` has elevated permissions — refused."
            elif not can_assign(interaction.guild, role):
                grant_msg = f"Bot cannot assign `{role_name}` (hierarchy/permissions)."
            else:
                try:
                    member = await interaction.guild.fetch_member(int(rec.applicant_id))
                    if role not in member.roles:
                        await member.add_roles(
                            role,
                            reason=f"Staff approved {rec.type} application {rec.id}",
                        )
                        granted = True
                        grant_msg = f"Granted `{role_name}`."
                    else:
                        grant_msg = f"User already had `{role_name}`."
                except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                    grant_msg = f"Discord role add failed: {type(exc).__name__}"

        # Update the staff message embed if possible
        try:
            if interaction.message and interaction.message.embeds:
                emb = interaction.message.embeds[0]
                emb.color = (
                    discord.Color.green() if status == "approved"
                    else discord.Color.red() if status == "rejected"
                    else discord.Color.gold()
                )
                emb.description = (
                    (emb.description or "")
                    + f"\n\n**Decision:** `{status}` by <@{interaction.user.id}>"
                    + (f"\n{grant_msg}" if grant_msg else "")
                )
                await interaction.message.edit(embed=emb, view=self if status == "info_requested" else None)
        except (discord.Forbidden, discord.HTTPException):
            pass

        await interaction.response.send_message(
            f"Application `{self.app_id}` → **{status}**. {grant_msg}",
            ephemeral=True,
        )

        # Best-effort DM to applicant
        try:
            user = await interaction.client.fetch_user(int(rec.applicant_id))
            await user.send(
                f"Your XYZ.HUB **{rec.type}** application (`{rec.id}`) was **{status}**."
                + ("\nPlease submit updated information using #get-your-roles." if status == "info_requested" else "")
                + (f"\n{grant_msg}" if grant_msg else ""),
            )
        except Exception:
            pass

    @discord.ui.button(label="Approve", custom_id="xyz:app:approve:v1", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._act(interaction, "approved")

    @discord.ui.button(label="Reject", custom_id="xyz:app:reject:v1", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._act(interaction, "rejected")

    @discord.ui.button(label="Request info", custom_id="xyz:app:info:v1", style=discord.ButtonStyle.secondary)
    async def info(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._act(interaction, "info_requested")


# ---------------------------------------------------------------------------
# Owner setup commands
# ---------------------------------------------------------------------------

def register_roles_commands(tree: app_commands.CommandTree, data_dir: Path):
    store = ApplicationStore(Path(data_dir) / "partner_applications.json")

    @tree.command(name="roles-audit", description="Owner: audit role and application channel readiness")
    async def roles_audit_cmd(interaction: discord.Interaction):
        if not _owner_authorized(interaction):
            return await interaction.response.send_message("Owner-only.", ephemeral=True)
        state = roles_audit(interaction.guild)
        lines = ["**XYZ.HUB roles / applications audit**"]
        lines.extend(f"`{k}`: `{v}`" for k, v in state.items())
        await interaction.response.send_message(
            "\n".join(lines)[:1900], ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @tree.command(
        name="roles-setup",
        description="Owner: create Hub Member / Affiliate / Prop Firm roles + staff review channels",
    )
    async def roles_setup(interaction: discord.Interaction):
        if not _owner_authorized(interaction):
            return await interaction.response.send_message("Owner-only.", ephemeral=True)
        guild = interaction.guild
        if not screening_enabled(guild):
            return await interaction.response.send_message(
                "Enable native Rules Screening first. No changes made.", ephemeral=True
            )
        bot = guild.me
        perms = getattr(bot, "guild_permissions", None)
        if not perms or not perms.manage_roles or not perms.manage_channels:
            return await interaction.response.send_message(
                "Bot needs Manage Roles and Manage Channels.", ephemeral=True
            )

        for name in (HUB_MEMBER_ROLE_NAME, AFFILIATE_ROLE_NAME, PROP_FIRM_ROLE_NAME):
            same = roles_named(guild, name)
            if len(same) > 1 or (same and dangerous_member_role(same[0])):
                return await interaction.response.send_message(
                    f"Duplicate or privileged {name} role found; refusing partial setup.", ephemeral=True
                )
        if not _find_category(guild, START_CATEGORY_HINTS) or not _find_category(guild, STAFF_CATEGORY_HINTS):
            return await interaction.response.send_message(
                "Required existing START HERE or STAFF & OPERATIONS category is missing/ambiguous.", ephemeral=True
            )
        await interaction.response.defer(ephemeral=True, thinking=True)
        changes: list[str] = []

        # Safe, zero-permission roles
        for name in (HUB_MEMBER_ROLE_NAME, AFFILIATE_ROLE_NAME, PROP_FIRM_ROLE_NAME):
            existing = get_unique_role(guild, name)
            if existing is None:
                role = await guild.create_role(
                    name=name,
                    permissions=discord.Permissions.none(),
                    hoist=False,
                    mentionable=False,
                    reason="Owner Batch 2 roles setup",
                )
                changes.append(f"Created role `{name}` ({role.id})")
            else:
                if dangerous_member_role(existing):
                    changes.append(f"REFUSED: `{name}` has elevated permissions")
                else:
                    changes.append(f"Kept existing role `{name}`")

        start = _find_category(guild, START_CATEGORY_HINTS)
        staff = _find_category(guild, STAFF_CATEGORY_HINTS)
        if start is None:
            changes.append("Start Here category missing — create it manually")
        if staff is None:
            changes.append("STAFF & OPERATIONS category missing — create it manually")

        # get-your-roles under Start Here
        if start:
            ch = _find_text(guild, GET_ROLES_CHANNEL, start)
            if ch is None:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        view_channel=True, send_messages=False, add_reactions=False
                    ),
                    bot: discord.PermissionOverwrite(
                        view_channel=True, send_messages=True, embed_links=True,
                        manage_messages=True, read_message_history=True,
                    ),
                }
                ch = await guild.create_text_channel(
                    GET_ROLES_CHANNEL,
                    category=start,
                    overwrites=overwrites,
                    topic="Role status and partner applications. Member is never self-granted here.",
                    reason="Owner Batch 2 get-your-roles",
                )
                changes.append(f"Created #{GET_ROLES_CHANNEL}")
            else:
                changes.append(f"Kept #{GET_ROLES_CHANNEL}")

        # Private staff review channels
        if staff:
            for name in (AFFILIATE_APP_CHANNEL, PROP_APP_CHANNEL):
                ch = _find_text(guild, name, staff)
                if ch is None:
                    overwrites = {
                        guild.default_role: discord.PermissionOverwrite(view_channel=False),
                        bot: discord.PermissionOverwrite(
                            view_channel=True, send_messages=True, embed_links=True,
                            manage_messages=True, read_message_history=True,
                        ),
                    }
                    # Allow anyone with Manage Roles to see the queue
                    for role in guild.roles:
                        if role.permissions.manage_roles and not role.is_default():
                            overwrites[role] = discord.PermissionOverwrite(
                                view_channel=True, send_messages=True, read_message_history=True
                            )
                    await guild.create_text_channel(
                        name,
                        category=staff,
                        overwrites=overwrites,
                        topic="Private application review queue. Staff only.",
                        reason="Owner Batch 2 application queue",
                    )
                    changes.append(f"Created #{name} (private)")
                elif not private_queue_safe(guild, ch):
                    changes.append(f"REFUSED: #{name} is not private; fix channel permissions before accepting applications")
                else:
                    changes.append(f"Kept #{name}")

        await interaction.followup.send(
            "Roles setup complete:\n- " + "\n- ".join(changes)
            + "\n\nNo roles were granted to members. "
              "Publish the panel with `/roles-publish`.",
            ephemeral=True,
        )

    @tree.command(name="roles-publish", description="Owner: post the persistent Get Your Roles panel")
    async def roles_publish(interaction: discord.Interaction):
        if not _owner_authorized(interaction):
            return await interaction.response.send_message("Owner-only.", ephemeral=True)
        guild = interaction.guild
        start = _find_category(guild, START_CATEGORY_HINTS)
        ch = _find_text(guild, GET_ROLES_CHANNEL, start) if start else None
        if ch is None:
            return await interaction.response.send_message(
                f"#{GET_ROLES_CHANNEL} missing. Run /roles-setup first.", ephemeral=True
            )
        # Idempotent: edit existing panel or post new
        view = GetYourRolesView(store)
        recent = [m async for m in ch.history(limit=30)]
        existing = next(
            (m for m in recent
             if m.author.id == guild.me.id
             and any((e.footer and e.footer.text) == MARKER for e in m.embeds)),
            None,
        )
        if existing:
            await existing.edit(embed=_panel_embed(), view=view)
            msg = existing
        else:
            msg = await ch.send(embed=_panel_embed(), view=view,
                                allowed_mentions=discord.AllowedMentions.none())
        await interaction.response.send_message(
            f"Get Your Roles panel published in {ch.mention} (message `{msg.id}`).",
            ephemeral=True,
        )

    # Register persistent views so buttons survive restarts
    # Caller must also add the view instances to the bot.
    return store, GetYourRolesView, StaffReviewView
