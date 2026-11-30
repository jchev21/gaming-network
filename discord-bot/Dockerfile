FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt
# Production Hub bot + change-bridge + Member grant (#78)
COPY xyz_brand_icons.py test_xyz_brand_icons.py bot.py challenge_commands.py render.py \
     dashboard_refresh.py server_overhaul.py server_cleanup.py server_consolidation.py server_requested_layout.py server_finalize.py test_server_finalize.py test_server_requested_layout.py test_server_consolidation.py test_server_cleanup.py test_server_overhaul.py native_hub_feeds.py community_onboarding.py onboarding_roles.py onboarding_refresh.py test_onboarding_refresh.py change_commands.py \
     owner_api.py member_grant_api.py member_grant_wire.py member_grant_private_server.py member_status_api.py launch_publisher.py launch_content.json test_launch_publisher.py roles_applications.py roles_bootstrap.py test_roles_applications.py test_roles_safety.py /app/
COPY discord_bot_change_bridge /app/discord_bot_change_bridge
COPY tests /app/tests
COPY community-content /app/community-content
# Member route is integrated in committed bot.py but requires BOTH explicit
# owner-controlled environment flags. Never inject a permissive route at build.
RUN python - <<'PY'
from pathlib import Path
t = Path("bot.py").read_text()
private = Path("member_grant_private_server.py").read_text()
assert 'GN_MEMBER_GRANT_ROUTE_ENABLED' in private
assert 'GN_MEMBER_GRANT_ENABLED' in private
assert 'GN_MEMBER_GRANT_HMAC_SECRET' in private
assert "serve_private_member_grant" in t
assert 'attach_member_grant(app, bot, DATA_DIR)' not in t
import ast
ast.parse(t)
ast.parse(Path('launch_publisher.py').read_text())
print("Member-grant route doubly gated in committed bot.py")
PY
# Offline unit tests (no Discord token, no live guild, no role grants)
RUN python -m unittest test_onboarding_refresh test_launch_publisher test_xyz_brand_icons test_server_overhaul test_server_cleanup test_server_consolidation test_server_requested_layout test_server_finalize \
 && python -m unittest tests.test_change_bridge tests.test_batch_a_commands tests.test_batch_b_publish tests.test_batches_c_h tests.test_async_apply_replay_guard tests.test_change_owner_permissions tests.test_read_only_preflight tests.test_overhaul_onboarding tests.test_community_content_pack tests.test_member_grant_api tests.test_member_grant_private_server tests.test_member_status_api tests.test_role_map_api tests.test_onboarding_verify_link -v \
 && python test_roles_applications.py \
 && python -m unittest test_roles_safety -v \
 && python -c "import bot; print('roles module in runtime bot imported')" \
 && python -c "import ast; ast.parse(open('bot.py').read()); print('bot.py parse ok')" \
 && python -c "import member_grant_api, member_grant_wire, member_status_api; print('member_grant and status imports ok')" \
 && python -c "from pathlib import Path; t=Path('bot.py').read_text(); assert 'serve_private_member_grant' in t; assert 'attach_member_grant(app, bot, DATA_DIR)' not in t; print('private grant hook present')"
CMD ["python", "-u", "bot.py"]
