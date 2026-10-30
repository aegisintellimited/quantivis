# Gateway Operations

The shared public gateway is `aeg8-portal-caddy-1`. It owns ports 80 and
443 and routes by hostname. This document covers the operational procedures
for making configuration changes and recovering from failures.

## Current routing

| Hostname                    | Upstream                  | Network          |
|-----------------------------|---------------------------|------------------|
| `quantivis.aegisintel.ca`   | `backend:8000`, `frontend:80` | `aeg8-portal_default` |
| `play.baitcheck.io`         | `baitquest-runtime:8000`  | `baitquest-net`  |
| `https://:443` (unmatched)  | — (404)                   | —                |

## Configuration change procedure

```bash
# 1. Edit Caddyfile in this repository
vi Caddyfile

# 2. Validate before applying
docker exec aeg8-portal-caddy-1 caddy validate --config /etc/caddy/Caddyfile

# 3. Reload without restart (atomic; zero downtime)
docker exec aeg8-portal-caddy-1 caddy reload --config /etc/caddy/Caddyfile

# 4. Verify
curl -sk https://quantivis.aegisintel.ca/ -o /dev/null -w "%{http_code}\n"
curl -sk https://play.baitcheck.io/health | python3 -m json.tool
```

## Adding a new service

1. Add the service's Docker network to `docker-compose.yml` as an
   `external` network declaration, and to `networks:` on the `caddy`
   service (retain `default`).
2. Add a site block to `Caddyfile`.
3. Commit both files on a feature branch.
4. After merge: `docker network connect <network> aeg8-portal-caddy-1`
   to attach immediately without recreating, then `caddy reload`.
   The compose file persists the attachment for future recreations.

## Backup and rollback files

`/home/oluleke/baitquest-backups/gateway-20261030-144731/`

Contents:
- `Caddyfile.before` — Caddyfile immediately before the BaitQuest
  gateway migration (Quantivis-only config)
- `docker-compose.yml.before` — Compose file before network changes
- `ROLLBACK.md` — step-by-step rollback procedure

## Emergency rollback (remove BaitQuest routing only)

```bash
BACKUP=/home/oluleke/baitquest-backups/gateway-20261030-144731

# 1. Validate the rollback config first
docker exec aeg8-portal-caddy-1 caddy validate \
  --config /etc/caddy/Caddyfile \
  --adapter caddyfile 2>/dev/null || true

# Pre-check: confirm Quantivis is currently healthy
curl -sk https://quantivis.aegisintel.ca/ -o /dev/null -w "Quantivis pre-rollback: %{http_code}\n"

# 2. Restore original Caddyfile
cp "$BACKUP/Caddyfile.before" /home/oluleke/aeg8-portal/Caddyfile

# 3. Reload (no restart needed)
docker exec aeg8-portal-caddy-1 caddy reload --config /etc/caddy/Caddyfile

# 4. Verify
curl -sk https://quantivis.aegisintel.ca/ -o /dev/null -w "Quantivis post-rollback: %{http_code}\n"

# 5. Disconnect from baitquest-net (optional; harmless if left)
docker network disconnect baitquest-net aeg8-portal-caddy-1 2>/dev/null || true

# 6. Restore compose (so next `docker compose up` doesn't reconnect)
cp "$BACKUP/docker-compose.yml.before" /home/oluleke/aeg8-portal/docker-compose.yml
```

## HSTS policy

HSTS (`Strict-Transport-Security`) is **not yet set** in the BaitQuest
site block. The legacy HTTP path on port 8080 is still active; HSTS is
host-scoped (not port-scoped) and would cause browsers to rewrite
`http://play.baitcheck.io:8080` to `https://...:8080`, where nothing
listens.

**Enablement steps (after port 8080 is retired):**

1. Remove the HSTS comment from the `play.baitcheck.io` site block.
2. Add `Strict-Transport-Security "max-age=300"` (5 minutes) initially.
3. After one week of healthy operation, increase to `max-age=604800` (1 week).
4. After one month, increase to `max-age=31536000` (1 year).
5. Do not add `includeSubDomains` or `preload` without a separate review.

**Rollback warning:** A cached HSTS policy cannot be undone server-side.
Users who visited during the policy window will have HTTPS enforced in
their browser until the `max-age` expires. For this reason, start with a
short `max-age` and do not rush the increase.

## Administrative access to BaitQuest

Operator and admin endpoints (`/api/operator*`, `/api/admin*`) are restricted
to a source-IP allow-list using `remote_ip` (TCP peer address). This
cannot be spoofed by header manipulation.

Default allow-list: loopback + this host's public address + Docker bridge gateways.

To add office/VPN CIDRs, append them to the `remote_ip` line in the
`@admin_trusted` matcher in the BaitQuest site block, then reload.

## Caddy admin API

The Caddy admin API (`:2019`) is not published. Do not publish it.
