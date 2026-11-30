# Batch 2 wiring instructions

## Files added
- `roles_applications.py` — get-your-roles panel, application modals, staff review, owner setup

## Integrate into `bot.py`

Near the other onboarding imports:

```python
from roles_applications import register_roles_commands
```

After `register_onboarding_commands(...)` (or near other register_* calls):

```python
_roles_store, GetYourRolesView, StaffReviewView = register_roles_commands(tree, DATA_DIR)
```

In `setup_hook` (persistent views):

```python
bot.add_view(GetYourRolesView(_roles_store))
# StaffReviewView is reconstructed per message with app_id; for full restart recovery
# prefer storing app_id in custom_id or re-attaching on message load.
```

**Note:** `StaffReviewView` is created per application with a specific `app_id`. For restart survival of in-flight review buttons, either:
1. Encode `app_id` in the button `custom_id` (preferred for production), or
2. Re-scan staff channels on ready and re-attach views.

The current implementation is functional for the live session; production hardening of persistent staff buttons is a follow-up.

## Owner runbook
1. Ensure native Rules Screening is ON.
2. `/roles-audit`
3. `/roles-setup` (creates Hub Member, Affiliate, Prop Firm roles + channels if missing)
4. `/roles-publish` (posts the panel in #get-your-roles)
5. Staff use Approve / Reject / Request info in the private application channels.

## Security
- Member / Hub Member are **never** granted from the public panel buttons.
- Affiliate / Prop Firm are granted only after staff Approve, and only if the role is non-privileged and assignable.
- Applications require Rules Accepted first.
