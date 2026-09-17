# Quantivis Product Roadmap

**Documentation Version:** 1.0  
**Status:** Current  
**Last Updated:** September 2026

This roadmap describes product direction above individual engineering tickets. Linear remains authoritative for implementation status, sequencing, dependencies and delivery evidence.

## Product North Star

> **Quantivis should measure the financial value of cybersecurity as a programme.**

Quantivis is evolving from a cyber risk calculation tool into a financial decision-support platform for cybersecurity leadership.

```text
Cyber Risk → Financial Exposure → Security Programme → Programme Value
→ Control Contribution → Investment Decision → Executive Evidence
```

## Current Product Position

Quantivis now connects four core capabilities:

1. **Risk Quantification** — FAIR-based inherent and residual risk modelling using the authoritative Monte Carlo engine.
2. **Programme Value** — baseline versus residual financial exposure compared with actual annualised security investment.
3. **Control Contribution** — marginal analysis of relative contribution while preserving non-additive programme interaction.
4. **Prospective Investment Analysis** — proposed control changes, prospective cost, net benefit, cost effectiveness and budget impact.

The platform also includes deterministic golden regression contracts, analytical provenance/versioning, runtime protection and executive reporting.

## Commercial MVP Direction

The core customer journey is:

```text
Understand the organisation
        ↓
Assess cyber risk
        ↓
Review and approve assumptions
        ↓
Measure inherent and residual exposure
        ↓
Show what the security programme achieved
        ↓
Show programme contribution
        ↓
Evaluate future investments
        ↓
Produce executive evidence
```

The MVP should remain focused on this journey before adding breadth that does not materially improve customer value.

## Product Priorities

### 1. Commercial usability

Strengthen the real-customer experience around assessment profile and budget, Review Gate, Programme Value, Control Contribution, prospective What-If/Investment Analysis, and board-ready reporting/export.

### 2. Analytical trust

Continue strengthening methodology documentation, Knowledge Base versioning, calibration traceability, deterministic regression, analytical provenance, reproducibility, explicit epistemic boundaries and evidence-backed assumptions.

### 3. Operational robustness

Continue hardening tenant isolation, authentication/authorisation, rate limiting, concurrency protection, bounded runtime resources, deployment verification, migration discipline and observable failure behaviour.

### 4. Decision depth

Expand Decision Analytics where it improves investment decisions rather than simply increasing feature count. Potential future areas include richer portfolio analysis, prioritisation, historical backtesting, calibration improvement from incident evidence, and evidence-backed scenario/control-library expansion.

## Longer-Term Direction

### Evidence-driven learning

```text
Incident History → Backtest → Calibration / Model Improvement → Future Assessments
```

Backtesting remains distinct from normal runtime simulation.

### Platform integration

Future integrations may provide stronger security, vulnerability, financial and governance evidence. Integrations should improve the analytical state rather than introduce competing calculations.

### AI-assisted experience

AI may eventually assist with explanation, exploration and narrative generation. It remains downstream of the authoritative analytical model and must not silently change, invent or reinterpret risk or financial calculations.

## Deliberate Boundaries

Quantivis is deliberately not pursuing, at this stage:

- a second risk engine;
- a premature microservice split;
- automatic conversion of prospective costs into actual accounting records;
- unsupported causal claims about individual controls;
- treating vulnerability counts as financial loss without appropriate FAIR context;
- an insurance/net-of-insurance financial model in the MVP;
- an optimisation engine before the decision-analysis foundation demonstrates a need for one.

## Roadmap Governance

This document is strategic/product guidance, not the implementation backlog.

- **Linear:** implementation plan, sequencing and delivery status.
- **ADR records:** architectural decisions.
- **METHODOLOGY.md:** methodology.
- **DATA_MODEL.md:** current data model.
- **ARCHITECTURE.md:** current architecture synthesis.
- **Golden regression contracts:** numerical regression anchors.
- **docs/versions/:** historical documentation snapshots; never current guidance.
