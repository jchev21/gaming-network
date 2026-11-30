# XYZ.HUB Discord launch publisher

Production code deployed from the \`review/discord-overhaul-live-1107\` branch. This module does **not** create/move/delete channels or grant roles. It requires the actual server owner's slash-command invocation and resolves each \`coming-soon\` only within the expected category.

## Commands

- \`/launch preview\`: read-only channel and media preflight; use first.
- \`/launch upload slot:<key> full:<file> short:<file> [promo:<file>]\`: upload original MP4 recordings into the persistent Railway /data volume; use one invocation per category.
- \`/launch import_zip bundle:<file>\`: import one of the four supplied small upload ZIP parts (all verified MP4s, mapped to the correct category) into the Railway volume. Recommended instead of individual video uploads.
- \`/launch status\`: show channel/media readiness and records.
- \`/launch publish\`: **only when all eight slots have full+short MP4**; publishes up to one announcement per category, each with MP4 attachments, journaling IDs after each successful send.
- \`/launch refresh\`: update only the bot's recorded launch embed text; leave attachments unchanged.
- \`/launch rollback\`: delete only recorded, marker-verified launch posts. Never touch unrelated messages.
- \`/launch convert slot:<key>\`: explicit owner request to attempt converting one existing text channel into an Announcement channel. Discord may reject this; no channel is recreated.

Category keys: \`start\`, \`hub\`, \`games\`, \`academy\`, \`trading\`, \`manager\`, \`affiliate\`, \`firms\`.

## Video mapping

| Slot | Full + short media | Optional promo |
| --- | --- | --- |
| start | 01_start_here_network | 01_full_network_promo, or 02_join_as_player |
| hub | 02_hub_command_center | — |
| games | 03_games_competitions | — |
| academy | 04_academy_algo_lab | — |
| trading | 05_trading_ai_journals | — |
| manager | 06_manager_team_control | — |
| affiliate | 07_affiliate_creator_studio | 04_request_affiliate_partnership |
| firms | 08_prop_firm_command_center | 03_invite_prop_firms |

The full and short files are under \`videos/full\` and \`videos/shorts\` in the exported pack; the four promos are under \`videos/promos\`. Maximum media per file is 20MB. All files must be MP4, and Discord's own attachment limits may be lower.

The bot does not have access to local ChatGPT sandbox files. Import the four numbered ZIP upload parts through `/launch import_zip` to transfer all 20 MP4s safely into Railway. The importer recognizes only the 20 expected media paths and rejects unexpected ZIP entries. **Until then, posting is blocked.** This is intentional.

## Operational safeguards

- Guild pinned to XYZ.HUB ID.
- Only the real server owner can use these commands.
- Resolves category name + channel name at runtime, never a duplicate bare channel name.
- Refuses when an existing published channel has moved.
- Does not publish without both full and short video files for each category.
- No external mentions allowed.
- Media stored under \`DATA_DIR/launch_publisher/media\`, state at \`DATA_DIR/launch_publisher/state.json\`.
- Publishing skips recorded posts and journals each success; a partial failure can be resumed safely.
- Uploaded and published video footage is labeled **concept preview with simulated data**, not live integrations.

The offline suite covers binding, duplicate rejection, ownership, media completeness and embed markers. Discord-side publishing remains untested until an owner executes the commands.
