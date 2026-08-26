# ADR-007

Decision: Incident History and Backtest are not part of Quantivis Core
or the Knowledge Library.

- **Incident History** is per-organisation data (an organisation's own
  past incidents are not industry-generic) and lives with the Assessment
  Module's organisation-scoped data, not the shared Knowledge Library.
- **Backtest** is a model-credibility capability — comparing Core's
  simulated loss distribution against an organisation's actual Incident
  History — not a Core calculation feature. It lives under Decision
  Analytics (or Analyst Mode), reading from Core's historical results
  and from Incident History, rather than being a toggle on the
  simulation path itself.

Reason: Cascade rules and correlation (ADR-004/005) are simulation
complexity hidden from the default user. Incident History and Backtest
solve a different problem — evidence the model can be trusted, which a
board or examiner asks about directly. Bundling both under "things a
CISO shouldn't see by default" would blur two distinct concerns:
math the user doesn't need to understand, versus proof the math is
right. Kept architecturally separate even though both are hidden from
the default (non-Analyst) view.
