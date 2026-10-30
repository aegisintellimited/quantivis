# ADR-021

Decision: The single Caddy instance in `aeg8-portal` (`aeg8-portal-caddy-1`) is
promoted to a shared public gateway that routes by hostname. Additional
AegisIntel Product Lab services are added as site blocks in the same
Caddyfile; each service keeps its own runtime, database, volumes and
release cadence — only ingress is shared.

Reason: Port 80 and 443 can only have one owner per host. Running a
competing Caddy for each new service would require either non-standard
ports (poor UX) or a port proxy layer (added complexity). Hostname
routing in a single gateway is the simplest architecture that supports
multiple HTTPS services on a shared IP address.

Consequence: The Caddyfile in this repository now serves as the
canonical gateway configuration for all Product Lab services, not just
Quantivis. Services are isolated at the network layer: each has its own
Docker network and the gateway attaches to each network with an
`external` network declaration. The Quantivis site block is unchanged.
New services must declare `baitquest-net` (or their own named network)
externally and attach the gateway by adding the network to
`docker-compose.yml`; they must never recreate or remove the gateway
container as part of their own deployment.

Rollback: Remove the service's site block from the Caddyfile, detach
its network from the caddy service, and reload Caddy without restart.
Quantivis routing is unaffected. See `docs/GATEWAY_OPERATIONS.md`.
