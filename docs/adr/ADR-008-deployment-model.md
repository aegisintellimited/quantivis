# ADR-008

Decision: Quantivis ships as a standalone deployment per customer for
now — one installation, one organisation, no shared infrastructure
between customers. The data model is kept multi-tenant-ready
(every table scoped by `organisation_id`, no assumptions baked in that
only one organisation will ever exist in a given database) so that a
future move to a shared multi-org SaaS instance is a deployment change,
not a schema rewrite.

Reason: There is no committed timeline for shared multi-tenant hosting,
and building tenant isolation (row-level security, per-tenant
provisioning, cross-tenant data-leak defences) now would be solving a
problem that doesn't exist yet — the opposite of Principle 8
("build the simplest architecture that can comfortably support the next
five years, not the next fifty"). At the same time, retrofitting
`organisation_id` scoping onto a schema that never had it is far more
disruptive than including it from day one and simply not enforcing
cross-tenant isolation yet, since only one organisation's data will ever
be present in a given deployment.

Consequence: strict multi-tenant guarantees (row-level security,
tenant-scoped query enforcement, shared-infra provisioning) are
explicitly out of scope until a second customer is being onboarded onto
shared infrastructure. Until then, "organisation-scoped" means "the one
organisation this installation serves," not an enforced isolation
boundary.
