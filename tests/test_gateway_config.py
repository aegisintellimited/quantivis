"""Structural validation tests for the shared AegisIntel Product Lab gateway Caddyfile.

These tests check the effective routing behaviour, not just line presence:
handler ordering, matcher type, and structural position within each site block.
A deliberate removal or ordering regression must fail at least one test here.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

CADDYFILE = Path(__file__).parent.parent / "Caddyfile"


def _read_caddyfile() -> str:
    return CADDYFILE.read_text(encoding="utf-8")


def _extract_site_block(content: str, site_name: str) -> str:
    """Extract the body of a named site block.

    Finds the opening brace of `site_name {` and returns everything inside,
    up to the closing brace at the same nesting depth.
    """
    pattern = re.compile(
        r"^" + re.escape(site_name) + r"\s*\{",
        re.MULTILINE,
    )
    match = pattern.search(content)
    if not match:
        return ""
    start = match.end()
    depth = 1
    i = start
    while i < len(content) and depth > 0:
        if content[i] == "{":
            depth += 1
        elif content[i] == "}":
            depth -= 1
        i += 1
    return content[start : i - 1]


def _handler_positions(block: str) -> dict[str, int]:
    """Return the character offset of key directive patterns within a site block."""
    positions: dict[str, int] = {}
    for name, pattern in {
        "admin_trusted_matcher": r"@admin_trusted\s*\{",
        "admin_trusted_handle": r"handle\s+@admin_trusted\s*\{",
        "admin_paths_matcher": r"@admin_paths\s+path\b",
        "admin_paths_handle": r"handle\s+@admin_paths\s*\{",
        "general_handle": r"\bhandle\s*\{",
    }.items():
        m = re.search(pattern, block)
        positions[name] = m.start() if m else -1
    return positions


class GatewayCaddyfileExistsTests(unittest.TestCase):
    """Basic structural existence checks."""

    def setUp(self) -> None:
        self.content = _read_caddyfile()

    def test_caddyfile_is_non_empty(self) -> None:
        self.assertGreater(len(self.content), 0, "Caddyfile is empty")

    def test_quantivis_site_block_present(self) -> None:
        self.assertIn("quantivis.aegisintel.ca", self.content)

    def test_baitquest_site_block_present(self) -> None:
        self.assertIn("play.baitcheck.io", self.content)

    def test_unmatched_host_catch_all_present(self) -> None:
        self.assertIn("https://:443", self.content)

    def test_catch_all_returns_404(self) -> None:
        catch_all = _extract_site_block(self.content, "https://:443")
        self.assertIn("respond 404", catch_all, "Catch-all must respond 404")


class QuantivisRoutingTests(unittest.TestCase):
    """Quantivis site block must be unchanged from the pre-gateway configuration."""

    def setUp(self) -> None:
        content = _read_caddyfile()
        self.block = _extract_site_block(content, "quantivis.aegisintel.ca")

    def test_quantivis_block_is_non_empty(self) -> None:
        self.assertGreater(len(self.block), 0, "Quantivis site block not found")

    def test_api_routes_to_backend(self) -> None:
        self.assertIn("reverse_proxy backend:8000", self.block)

    def test_frontend_catch_all_route(self) -> None:
        self.assertIn("reverse_proxy frontend:80", self.block)

    def test_quantivis_has_no_operator_restriction(self) -> None:
        self.assertNotIn("@admin_trusted", self.block)
        self.assertNotIn("remote_ip", self.block)

    def test_quantivis_has_no_hsts(self) -> None:
        self.assertNotIn("Strict-Transport-Security", self.block)


class BaitQuestAdminRestrictionTests(unittest.TestCase):
    """Effective routing behaviour of admin/operator access control.

    These tests enforce that:
    1. The restriction uses TCP peer address (remote_ip), not headers.
    2. Both the allow-list handler and the reject handler precede the general handler.
    3. The order is: trusted → reject → public (a handler appearing before a broader
       handler shadows it; this ordering ensures untrusted requests never reach the
       proxy on those paths).
    4. Removing or reordering the restriction blocks fails at least one test.
    """

    def setUp(self) -> None:
        content = _read_caddyfile()
        self.block = _extract_site_block(content, "play.baitcheck.io")
        self.pos = _handler_positions(self.block)

    def test_baitquest_block_present(self) -> None:
        self.assertGreater(len(self.block), 0, "BaitQuest site block not found")

    def test_admin_trusted_matcher_uses_remote_ip(self) -> None:
        """@admin_trusted must use remote_ip — the TCP peer address — not headers."""
        trusted_matcher_start = self.pos["admin_trusted_matcher"]
        self.assertNotEqual(trusted_matcher_start, -1, "@admin_trusted matcher not found")
        # Find the full @admin_trusted { ... } block
        m = re.search(r"@admin_trusted\s*\{", self.block)
        self.assertIsNotNone(m)
        start = m.end()  # type: ignore[union-attr]
        depth = 1
        i = start
        while i < len(self.block) and depth > 0:
            if self.block[i] == "{":
                depth += 1
            elif self.block[i] == "}":
                depth -= 1
            i += 1
        matcher_body = self.block[start : i - 1]
        self.assertIn("remote_ip", matcher_body, "@admin_trusted must use remote_ip")
        for header_based in ("X-Forwarded-For", "X-Real-IP", "header "):
            self.assertNotIn(
                header_based,
                matcher_body,
                f"@admin_trusted must not use header-based matching ({header_based})",
            )

    def test_admin_trusted_matcher_has_allow_list_cidrs(self) -> None:
        """@admin_trusted must specify at least one CIDR, not an open allow."""
        m = re.search(r"@admin_trusted\s*\{([^}]+)\}", self.block)
        self.assertIsNotNone(m, "@admin_trusted block not found")
        body = m.group(1)  # type: ignore[union-attr]
        cidr_pattern = re.compile(r"\d+\.\d+\.\d+\.\d+/\d+|::1/128")
        self.assertTrue(
            cidr_pattern.search(body),
            "@admin_trusted allow-list must contain at least one CIDR",
        )

    def test_admin_restriction_not_derived_from_host_header(self) -> None:
        """The access restriction must not rely on the user-supplied Host header."""
        # The @admin_trusted block should use remote_ip, not any of the following:
        for forbidden in ("not header", "header Host", "header_regexp Host"):
            self.assertNotIn(
                forbidden,
                self.block,
                f"Admin restriction must not use header-based access control: {forbidden}",
            )

    def test_admin_trusted_handler_before_general_handler(self) -> None:
        """handle @admin_trusted must appear before the general handle block.

        If a broad handle appears first, it would match all requests — including
        admin paths from untrusted sources — before the restriction is evaluated.
        """
        trusted = self.pos["admin_trusted_handle"]
        general = self.pos["general_handle"]
        self.assertNotEqual(trusted, -1, "handle @admin_trusted not found in BaitQuest block")
        self.assertNotEqual(general, -1, "general handle block not found in BaitQuest block")
        self.assertLess(
            trusted,
            general,
            "handle @admin_trusted must precede the general handle block "
            f"(trusted at offset {trusted}, general at {general})",
        )

    def test_admin_paths_rejection_before_general_handler(self) -> None:
        """handle @admin_paths (404 reject) must appear before the general handle block.

        Without this ordering, an untrusted request to /api/operator* would fall
        through to the general proxy once the trusted handler didn't match.
        """
        reject = self.pos["admin_paths_handle"]
        general = self.pos["general_handle"]
        self.assertNotEqual(reject, -1, "handle @admin_paths not found in BaitQuest block")
        self.assertNotEqual(general, -1, "general handle block not found in BaitQuest block")
        self.assertLess(
            reject,
            general,
            "handle @admin_paths must precede the general handle block "
            f"(reject at offset {reject}, general at {general})",
        )

    def test_admin_trusted_handler_before_admin_rejection(self) -> None:
        """handle @admin_trusted must precede handle @admin_paths.

        If the rejection came first, trusted-source requests would be rejected
        instead of routed to the upstream.
        """
        trusted = self.pos["admin_trusted_handle"]
        reject = self.pos["admin_paths_handle"]
        self.assertNotEqual(trusted, -1, "handle @admin_trusted not found")
        self.assertNotEqual(reject, -1, "handle @admin_paths not found")
        self.assertLess(
            trusted,
            reject,
            "handle @admin_trusted must precede handle @admin_paths "
            f"(trusted at offset {trusted}, reject at {reject})",
        )

    def test_admin_paths_matcher_covers_both_prefixes(self) -> None:
        """Both /api/operator* and /api/admin* must be in the admin_paths matcher."""
        self.assertIn("/api/operator*", self.block)
        self.assertIn("/api/admin*", self.block)

    def test_admin_rejection_returns_404_not_401_or_403(self) -> None:
        """Untrusted admin requests must return 404 to avoid confirming route existence."""
        reject_m = re.search(r"handle\s+@admin_paths\s*\{([^}]+)\}", self.block)
        self.assertIsNotNone(reject_m, "handle @admin_paths block not found")
        reject_body = reject_m.group(1)  # type: ignore[union-attr]
        self.assertIn("respond 404", reject_body)
        self.assertNotIn("respond 401", reject_body)
        self.assertNotIn("respond 403", reject_body)

    def test_public_listener_has_no_hsts_while_http_fallback_exists(self) -> None:
        """HSTS must not be set until the HTTP fallback on :8080 is retired.

        'Strict-Transport-Security' may appear in comments (explaining why it is
        absent); this test checks for the directive form that actually sets the
        header: `Strict-Transport-Security "<value>"`.
        """
        hsts_directive = re.search(
            r'^\s*Strict-Transport-Security\s+"',
            self.block,
            re.MULTILINE,
        )
        self.assertIsNone(
            hsts_directive,
            "HSTS Strict-Transport-Security directive must not be set while the "
            ":8080 cleartext path is still active",
        )

    def test_security_headers_present(self) -> None:
        for header in (
            'X-Content-Type-Options "nosniff"',
            'X-Frame-Options "DENY"',
            "Referrer-Policy",
            "Content-Security-Policy",
            "-Server",
        ):
            self.assertIn(header, self.block, f"Security header missing: {header}")

    def test_proxy_target_is_baitquest_runtime_not_host_port(self) -> None:
        """BaitQuest upstream must be the container name, not a published host port."""
        self.assertIn("baitquest-runtime:8000", self.block)
        self.assertNotIn("host.docker.internal", self.block)
        # Must not reference a localhost port (which would be a published port)
        self.assertNotRegex(
            self.block,
            r"127\.0\.0\.1:\d+",
            "BaitQuest proxy must use container name, not a host-published port",
        )


class BroadProxyBeforeRestrictionRegressionTests(unittest.TestCase):
    """Detect ordering regressions: a broad proxy before the restriction makes it ineffective.

    These tests exist to catch the specific regression described in AEG-398:
    a future edit that places a catch-all `handle { reverse_proxy ... }` before
    the admin matchers, rendering the restriction dead code.
    """

    def setUp(self) -> None:
        content = _read_caddyfile()
        self.block = _extract_site_block(content, "play.baitcheck.io")
        self.pos = _handler_positions(self.block)

    def test_no_unconditional_proxy_before_admin_matchers(self) -> None:
        """There must be no unconditional reverse_proxy before the admin matchers.

        An unconditional `reverse_proxy` at the top of the block would match all
        requests, routing admin paths to the upstream before any restriction fires.
        """
        trusted_matcher = self.pos["admin_trusted_matcher"]
        self.assertNotEqual(trusted_matcher, -1)
        before_matchers = self.block[:trusted_matcher]
        # `reverse_proxy` outside of a nested handler block is unconditional
        # We check that no `reverse_proxy` directive appears in the text before
        # the first admin matcher at depth=0 (i.e. not inside a handle block)
        depth = 0
        lines_before = before_matchers.split("\n")
        for line in lines_before:
            stripped = line.strip()
            depth += stripped.count("{") - stripped.count("}")
            if depth == 0 and stripped.startswith("reverse_proxy"):
                self.fail(
                    f"Unconditional reverse_proxy before admin matchers: {stripped!r}\n"
                    "This would route admin paths to the upstream before any restriction."
                )

    def test_general_handle_comes_after_all_admin_blocks(self) -> None:
        """The general handle block must be the last handler in the site block.

        Any handle block after the general `handle { }` is dead code; any
        handler before the restriction renders it ineffective for paths it covers.
        """
        positions = [
            ("admin_trusted_handle", self.pos["admin_trusted_handle"]),
            ("admin_paths_handle", self.pos["admin_paths_handle"]),
            ("general_handle", self.pos["general_handle"]),
        ]
        self.assertTrue(
            all(p != -1 for _, p in positions),
            f"One or more required handlers not found: {positions}",
        )
        general = self.pos["general_handle"]
        for name, pos in positions[:-1]:
            self.assertLess(
                pos,
                general,
                f"{name} at offset {pos} must precede general_handle at offset {general}",
            )


if __name__ == "__main__":
    unittest.main()
