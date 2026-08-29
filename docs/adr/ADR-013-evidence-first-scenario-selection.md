# ADR-013

Decision: Scenario selection for the Knowledge Base is evidence-first,
not target-driven. The MVP ships with the 8 originally-confirmed
scenarios. The informal "~10 scenarios" target from earlier planning
(`QUAN-10`) is explicitly abandoned rather than force-filled — per
Oluleke: "we don't need ten scenarios; we need defensible scenarios."

Reason: two candidate scenarios were researched to the same evidentiary
standard as the FAIR mapping rules (`ADR-011`) and neither cleared the
bar, for different reasons — demonstrating the principle rather than
just stating it:

- **AI-enhanced fraud (deepfake/voice-clone CEO fraud)**: real,
  documented loss-magnitude evidence (e.g. a $25M single-incident
  case) and strong qualitative consensus on effective controls
  (out-of-band callback verification, dual authorization) — but no
  absolute TEF base rate (only relative growth percentages from
  vendors with a commercial interest in the threat looking large) and
  zero quantified control-effectiveness figure found anywhere.
  Documented as an AI-enhanced aggravating factor under the existing
  Business Email Compromise / Payment Fraud scenario instead of a
  standalone calibration rule.

- **Shadow AI / Generative AI Data Leakage**: real, large-sample
  exposure-frequency data existed (a directly-computable 2.6%
  sensitive-exposure rate across 22.4M real enterprise AI prompts) and
  a verified loss-magnitude anchor (IBM's $670K breach-cost premium
  when shadow AI is a contributing factor) — but no defensible way to
  translate raw exposure volume into a FAIR TEF figure without either
  (a) treating every sensitive prompt as a "distinct threat event,"
  which produces ~289,000 events/year for a 500-employee org — 578x
  the existing model's own TEF ceiling and past the engine's own
  hard-validation threshold, the same "SOC alert volume mistaken for
  TEF" failure mode the engine was already hardened against — or
  (b) scaling a real breach-prevalence figure against a baseline
  breach-frequency number that itself has no solid primary source.
  Deferred (`QUAN-36`) rather than seeded with an invented conversion
  factor.

Consequence: the 2 unfilled scenario slots stay open, not force-filled,
until a candidate scenario clears the same evidence bar the other 8
meet — real absolute TEF, real loss magnitude, real (even if
qualitative) control-effect evidence. `QUAN-36`'s stated revisit
trigger: once Quantivis has real customer Incident History data
(`ADR-007`) to calibrate frequency against directly, rather than
relying on external benchmarks that don't translate cleanly into this
model's event definition.
