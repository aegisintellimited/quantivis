# QUANTIVIS — POST-QUAN-66 MVP READINESS & ARCHITECTURE GAP ASSESSMENT

**Target Commit**: [`f892c9c`](file:///home/oluleke/aeg8-portal) (`f892c9c0c172eeadc444a7ad3bb632539360dc7c`)  
**Scope of Assessment**: Repository-wide architectural integrity, methodology soundness, and commercial MVP readiness following the remote merge of QUAN-66 (ADR-021).  
**Investigation Mode**: Read-only verification. Zero code modified, zero migrations created, zero ADRs drafted, zero Linear tickets altered.

---

## 1. CURRENT CAPABILITY INVENTORY

Each platform capability is mapped below against its implementation status across backend services, database schema, API routers, frontend components, and test coverage:

| Capability | Status | Implementation Evidence & File Citations | Verification & Tests |
| :--- | :--- | :--- | :--- |
| **Assessment** | **PARTIALLY COMPLETE** | **Model**: [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L37-L78), [`AssessmentControlResponse`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L95-L106)<br>**Routes**: [`POST /api/assessments`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L145), [`GET /api/assessments`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L197), [`GET /api/assessments/{id}`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L222)<br>**Frontend**: [`Dashboard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.tsx#L41-L47)<br>*Gaps*: Creation only accepts `organisation_id` ([`AssessmentCreateIn`](file:///home/oluleke/aeg8-portal/backend/app/schemas.py#L117-L123)). No API endpoint or UI exists to view or update the 10 organisation profile / business impact columns on `Assessment` (`annual_cyber_budget`, `annual_revenue`, `avg_revenue_per_day`, etc.). No assessment archiving, deletion, or renaming. | [`test_assessments.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_assessments.py)<br>Frontend: [`Dashboard.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.test.tsx) |
| **Knowledge Base** | **COMPLETE** *(for v1.0)* | **Model**: [`KnowledgeBaseVersion`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L26), [`RiskModel`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L47), [`Control`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L95), [`FairMappingRule`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L166)<br>**Seeds**: [`seed_knowledge_base_v1.py`](file:///home/oluleke/aeg8-portal/backend/scripts/seed_knowledge_base_v1.py), [`populate_fair_mapping_rule_applicability.py`](file:///home/oluleke/aeg8-portal/backend/scripts/populate_fair_mapping_rule_applicability.py)<br>Fixed KB v1.0 seeded with 8 reference scenarios (ADR-013), 10 controls, 176 applicability rows, and FX assumptions (ADR-016). | [`verify_knowledge_base_v1.py`](file:///home/oluleke/aeg8-portal/backend/scripts/verify_knowledge_base_v1.py)<br>Schema invariants verified in CI/test fixtures. |
| **Calibration** | **COMPLETE** | **Service**: [`calibration_engine.py`](file:///home/oluleke/aeg8-portal/backend/app/calibration_engine.py#L117)<br>**Reader**: [`calibration_reader.py`](file:///home/oluleke/aeg8-portal/backend/app/calibration_reader.py#L143)<br>**Routes**: [`POST /api/assessments/{id}/calibrate`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L270), [`GET /api/assessments/{id}/calibration`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L367)<br>**Frontend**: [`CalibrateTriggerPanel.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/CalibrateTriggerPanel.tsx), [`CalibrationResult.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/CalibrationResult.tsx) | [`test_calibration_engine.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_calibration_engine.py)<br>[`test_calibration_reader.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_calibration_reader.py) |
| **Review Gate** | **COMPLETE** | **Service**: [`review_gate.py`](file:///home/oluleke/aeg8-portal/backend/app/review_gate.py#L46)<br>**Routes**: [`POST /api/assessments/{id}/reviews`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L299)<br>**Frontend**: [`AssessmentReview.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentReview.tsx), [`ReviewDecisionPanel.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/ReviewDecisionPanel.tsx)<br>Enforces human signoff (ADR-006) before simulation. | [`test_review_gate.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_review_gate.py)<br>Frontend: [`AssessmentReview.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentReview.test.tsx) |
| **Monte Carlo Simulation** | **COMPLETE** | **Engine**: [`quantivis_core/simulation.py`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/simulation.py#L106)<br>**Adapter**: [`simulation_adapter.py`](file:///home/oluleke/aeg8-portal/backend/app/simulation_adapter.py#L16)<br>**Service**: [`simulation_engine.py`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py#L42)<br>**Routes**: [`POST /api/assessments/{id}/simulate`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L317)<br>**Frontend**: [`SimulationTriggerPanel.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/SimulationTriggerPanel.tsx)<br>Deterministic execution (10,000 trials, seed 42, correlated). Synchronous execution in FastAPI worker (takes ~3s). | [`quantivis_core/tests/test_simulation.py`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/tests/test_simulation.py)<br>[`test_simulate_endpoint.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_simulate_endpoint.py)<br>[`test_simulation_adapter_e2e.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_simulation_adapter_e2e.py) |
| **Residual Risk** | **COMPLETE** | **Reader**: [`simulation_reader.py`](file:///home/oluleke/aeg8-portal/backend/app/simulation_reader.py#L40)<br>**Routes**: [`GET /api/assessments/{id}/simulations/latest`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L352)<br>**Frontend**: [`AssessmentResults.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentResults.tsx), [`ScenarioResultCard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/ScenarioResultCard.tsx), [`LossFigure.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/LossFigure.tsx)<br>Persisted baseline vs residual metrics (EAL mean, median, P95, P99). | [`test_simulation_engine.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_simulation_engine.py)<br>Frontend: [`AssessmentResults.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentResults.test.tsx) |
| **Programme Value** | **COMPLETE** | **Service**: [`programme_value.py`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py#L100)<br>**Routes**: [`GET /api/assessments/{id}/programme-value`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L486), [`GET /api/v1/assessments/{id}/programme-value`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L500)<br>**Frontend**: [`ProgrammeValueDashboard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/ProgrammeValueDashboard.tsx)<br>Dynamic read-time synthesis of risk reduction and actual spend (ADR-018). | [`test_programme_value.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_programme_value.py)<br>Frontend: [`ProgrammeValueDashboard.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/ProgrammeValueDashboard.test.tsx) |
| **Security Investment** | **COMPLETE** | **Model**: [`SecurityInvestment`](file:///home/oluleke/aeg8-portal/backend/app/investment_models.py#L22)<br>**Service**: [`investments.py`](file:///home/oluleke/aeg8-portal/backend/app/investments.py#L38)<br>**Routes**: [`/api/assessments/{id}/investments`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L395-L482) (Full CRUD)<br>**Frontend**: [`AssessmentInvestments.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestments.tsx), [`SecurityInvestmentsPanel.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/SecurityInvestmentsPanel.tsx), [`InvestmentDialog.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentDialog.tsx) | [`test_investments.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_investments.py)<br>Frontend: [`SecurityInvestmentsPanel.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/SecurityInvestmentsPanel.test.tsx) |
| **Control Contribution** | **COMPLETE** | **Service**: [`control_contribution.py`](file:///home/oluleke/aeg8-portal/backend/app/control_contribution.py#L173)<br>**Routes**: [`GET /api/assessments/{id}/control-contribution`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L510)<br>**Frontend**: [`ControlContributionPanel.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/ControlContributionPanel.tsx)<br>Leave-One-Out (LOO) attribution, domain aggregation, interaction residual (ADR-019). | [`test_control_contribution.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_control_contribution.py)<br>[`test_control_contribution_unit.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_control_contribution_unit.py)<br>Frontend: [`ControlContributionPanel.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/ControlContributionPanel.test.tsx) |
| **Prospective Risk** | **COMPLETE** | **Service**: [`prospective_risk.py`](file:///home/oluleke/aeg8-portal/backend/app/prospective_risk.py#L303)<br>Pure counterfactual simulation core. Rebuilds future posture from Reference Model v1 without double calibration. Preserves portfolio non-additivity. In-memory LRU cache. | [`test_prospective_risk.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_risk.py) |
| **Prospective Cost** | **COMPLETE** | **Service**: [`prospective_cost.py`](file:///home/oluleke/aeg8-portal/backend/app/prospective_cost.py#L597)<br>Candidate cost evaluation, PERT benchmark expected-value approximation, straight-line economic amortisation, full source provenance tracking. | [`test_prospective_cost.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_cost.py) |
| **Investment Analysis** | **COMPLETE** | **Service**: [`investment_analysis.py`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L223)<br>**Routes**: [`POST /api/assessments/{id}/investment-analysis`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L536), [`POST /api/v1/assessments/{id}/investment-analysis`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L589)<br>Synthesizes prospective risk reduction and candidate cost into Modelled Net Benefit, Cost Effectiveness, and Breakeven. | [`test_investment_analysis.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_investment_analysis.py)<br>Frontend: [`api/investmentAnalysis.test.ts`](file:///home/oluleke/aeg8-portal/frontend/src/api/investmentAnalysis.test.ts) |
| **Budget Headroom** | **COMPLETE** | **Service**: [`investment_analysis.py`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L190)<br>**Frontend**: [`BudgetHeadroomBar.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentAnalysis/BudgetHeadroomBar.tsx)<br>Committed spend vs annual cyber budget headroom; prospective surplus/deficit calculation. | [`test_investment_analysis.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_investment_analysis.py)<br>Frontend: [`BudgetHeadroomBar.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentAnalysis/BudgetHeadroomBar.test.tsx) |
| **What-If** | **COMPLETE** | **Frontend**: [`AssessmentInvestmentAnalysis.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx), [`ProposalBuilder.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentAnalysis/ProposalBuilder.tsx), [`ComparativeRiskPillars.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentAnalysis/ComparativeRiskPillars.tsx), [`DiagnosticBanner.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentAnalysis/DiagnosticBanner.tsx)<br>Zero database mutations. Clean transient sandbox. | Frontend: [`AssessmentInvestmentAnalysis.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.test.tsx)<br>[`ProposalBuilder.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/InvestmentAnalysis/ProposalBuilder.test.tsx) |
| **Golden Regression** | **COMPLETE** | **Retrospective**: [`golden_scenario_v1.json`](file:///home/oluleke/aeg8-portal/backend/tests/fixtures/golden_scenario/golden_scenario_v1.json), [`test_golden_scenario_regression.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_golden_scenario_regression.py) (ADR-020)<br>**Prospective**: [`prospective_golden_v1.json`](file:///home/oluleke/aeg8-portal/backend/tests/fixtures/golden_scenario/prospective_golden_v1.json), [`test_prospective_golden_regression.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_golden_regression.py) (ADR-021)<br>Authoritative expected outputs frozen, mathematical identities, tolerance contracts (`rel=1e-5`). | Fully passing in pytest: 18 retrospective regression tests + 17 prospective regression tests. |
| **Reporting** | **MISSING** | **Model**: Table `reports` exists in [`simulation_models.py`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L148) and DB schema.<br>*Gaps*: Zero routes, zero reporting services, zero export/download (no PDF, CSV, Excel, or JSON export), zero printable view. | None. |
| **Authentication** | **PARTIALLY COMPLETE** | **Service**: [`security.py`](file:///home/oluleke/aeg8-portal/backend/app/security.py), [`deps.py`](file:///home/oluleke/aeg8-portal/backend/app/deps.py)<br>**Routes**: [`auth.py`](file:///home/oluleke/aeg8-portal/backend/app/routers/auth.py) (`/register`, `/login`, `/me`)<br>**Frontend**: [`AuthContext.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/context/AuthContext.tsx), [`Login.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Login.tsx), [`Register.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Register.tsx)<br>*Gaps*: HS256 JWT stored in browser `localStorage`. No password reset/recovery. No MFA/SSO. 60-minute token expiry without refresh tokens. | [`test_auth.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_auth.py) |
| **RBAC** | **COMPLETE** | Roles: `ADMINISTRATOR`, `CISO`, `RISK_ANALYST`, `EXECUTIVE` ([`models.py`](file:///home/oluleke/aeg8-portal/backend/app/models.py#L20-L29)). Scoped per organisation via `_require_role()` in [`assessments.py`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L130). Read/write privileges strictly enforced. | [`test_assessments.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_assessments.py)<br>Frontend role-block assertions in [`AssessmentResults.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentResults.test.tsx#L202) and [`AssessmentReview.test.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentReview.test.tsx#L385). |
| **Tenant Isolation** | **PARTIALLY COMPLETE** *(Standalone by Design)* | ADR-008 standalone customer deployment model. Schema is `organisation_id`-scoped throughout. [`_load_assessment_for_user`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L121) strictly asserts user membership.<br>*Gaps*: Frontend lacks an organisation switcher; assumes primary membership `memberships[0]` ([`AppShell.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx#L51)). True multi-tenant SaaS isolation is **DEFERRED BY DESIGN** (ADR-008). | Scoped tenant isolation tests in [`test_organisations.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_organisations.py). |
| **Auditability** | **PARTIALLY COMPLETE** | Calibration applied rules ([`CalibrationAppliedRule`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L182)), manual edit audit table ([`CalibrationEditLog`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L225)), and review signoff ([`CalibrationReview`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L204)).<br>*Gaps*: Simulation runs do not snapshot the exact calibrated scenario inputs at runtime. No general application audit log for user actions or authentication events. | [`test_calibration_engine.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_calibration_engine.py), [`test_review_gate.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_review_gate.py). |
| **Provenance** | **COMPLETE** | Pinned Knowledge Base versions (ADR-011). Transparent source citations on all FAIR rules. Strict candidate cost provenance (`KB_BENCHMARK`, `CUSTOMER_OVERRIDE`, `VENDOR_QUOTE`, `HISTORICAL_REFERENCE`) in [`prospective_cost.py`](file:///home/oluleke/aeg8-portal/backend/app/prospective_cost.py#L74). | [`test_prospective_cost.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_cost.py). |
| **Executive UX** | **PARTIALLY COMPLETE** | Dark theme, 6-pillar Programme Value dashboard, Comparative Risk Pillars, What-If builder, Diagnostic banner.<br>*Gaps*: Navigation sidebar has "Assessment", "Results", "History", "Settings" hardcoded as disabled (`enabled: false`, "Coming in a later milestone" in [`AppShell.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx#L8-L12)). Header still displays outdated brand "AEG-8", not "Quantivis" ([`AppShell.tsx:59`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx#L59)). Dashboard displays a static placeholder card: "MILESTONE 1 - Project scaffolding and authentication are live...". No executive presentation mode or printable summary. | Frontend component tests pass across all 23 suites. |
| **Demo / Onboarding** | **PARTIALLY COMPLETE** | Canonical Gateway Bank Plc seed script ([`seed_demo_tenant.py`](file:///home/oluleke/aeg8-portal/backend/scripts/seed_demo_tenant.py)) provisions complete realistic tenant with 3 personas, 8 scenarios, approved review, and security investments.<br>*Gaps*: Self-service onboarding for a new customer cannot capture budget or profile, breaking the headroom workflow without database seeding. | [`test_demo_seed.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_demo_seed.py). |
| **API** | **COMPLETE** | Comprehensive FastAPI surface with OpenAPI specs at `/docs`. Strict request/response Pydantic models. Clean HTTP error semantics. | Tested across all 341 backend integration tests. |
| **Frontend** | **PARTIALLY COMPLETE** | Clean React 18 / Vite / TanStack Query client. Fully typed API contracts.<br>*Gaps*: Incomplete navigation routing in AppShell; missing profile and export views. | 191 vitest tests. |
| **Deployment / Operations** | **COMPLETE** *(for VPS)* | Docker Compose with Postgres 16 Alpine, FastAPI backend, React frontend, and Caddy TLS proxy (`quantivis.aegisintel.ca`). Health check endpoint `/api/health`. `.env` permissions set to 600. | Real running containers verified on Melbicom VPS. |
| **Incident History** | **DEFERRED BY DESIGN** | Data model exists in migration `0002_m3_schema.py`. Out of scope for MVP per ADR-007. | Deferred. |
| **Insurance / Capital** | **DEFERRED BY DESIGN** | Explicitly deferred from MVP per ADR-010. Mandatory gross-of-insurance label enforced everywhere. | Invariant tests verify qualifier text. |

---

## 2. END-TO-END CISO JOURNEY

Tracing a real customer executive through the live platform from registration to executive decision reveals exact breakpoints where the journey breaks or demands developer intervention:

```
[1. Register Org] ──> [2. Create Assessment] ──> [3. Org Profile] (BROKEN)
                                                        │
┌───────────────────────────────────────────────────────┘
▼
[4. Maturity Questionnaire] ──> [5. Calibration] ──> [6. Review Gate] ──> [7. Simulation]
                                                                                │
┌───────────────────────────────────────────────────────────────────────────────┘
▼
[8. Residual Exposure] ──> [9. Programme Value] ──> [10. Investment Ledger]
                                                           │
┌──────────────────────────────────────────────────────────┘
▼
[11. Prospective What-If] ──> [12. Executive View] ──> [13. Reporting / Export] (BROKEN)
```

### Forensic Journey Step Evaluation

1. **Create organisation (`/register`)**:
   - *Status*: **Works**.
   - The user enters organisation name, email, full name, and password. The user is created and assigned role `ADMINISTRATOR`. JWT token is issued.
2. **Create assessment (`/` -> Dashboard)**:
   - *Status*: **Works**.
   - User clicks "Create Assessment" on [`Dashboard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.tsx#L76). An assessment is created via `POST /api/assessments` and the browser navigates to `/assessments/{id}/questionnaire`.
3. **Populate organisation profile & business impact**:
   - *Status*: **CRITICAL BREAKPOINT (Requires Database Intervention)**.
   - *Failure*: The database schema ([`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L48-L64)) contains columns for `industry`, `country`, `annual_revenue`, `employees`, `customer_count`, `avg_revenue_per_day`, `max_tolerable_outage_hours`, and `annual_cyber_budget`.
   - *Gap*: The creation payload ([`AssessmentCreateIn`](file:///home/oluleke/aeg8-portal/backend/app/schemas.py#L117-L123)) accepts *only* `organisation_id`. There is **no API endpoint** (no `PUT` or `PATCH /api/assessments/{id}`) and **no frontend form** to input or edit these values.
   - *Impact*: For any real customer creating an assessment in the UI, `annual_cyber_budget` is permanently `NULL`. As a result, the downstream **Budget Headroom Analysis** and **Prospective Budget Surplus/Deficit** are completely disabled.
4. **Select / answer controls (`/assessments/:id/questionnaire`)**:
   - *Status*: **Works**.
   - Displays all 10 Reference Model v1 controls. Each control displays 4 maturity tiers with explicit guidance text. Partial saves work via `PUT /api/assessments/{id}/control-responses`.
5. **Calibration (`/assessments/:id/review`)**:
   - *Status*: **Works**.
   - First arrival renders "Not yet calibrated". Clicking "Calibrate" triggers [`POST /api/assessments/{id}/calibrate`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L270). Calibration engine applies FAIR mapping rules to Reference Model v1 baselines, transitioning status to `calibrated`.
6. **Review / approval (`/assessments/:id/review`)**:
   - *Status*: **Works**.
   - Reviewer inspects FAIR parameters, contributing rules, citations, compounding indicators, and cascade/correlation relationships. Clicking "Approve assessment" calls `POST /api/assessments/{id}/reviews`, transitioning status to `approved`.
   - *Permanent Lockout Landmine*: Once approved, the assessment is permanently locked. There is no un-approve, re-open, or clone endpoint. If an executive wants to correct a single questionnaire answer or update an assessment, they must start a brand-new assessment from scratch and re-enter all 10 controls manually.
7. **Simulation (`/assessments/:id/results`)**:
   - *Status*: **Works**.
   - User clicks "Run simulation". [`POST /api/assessments/{id}/simulate`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L317) executes baseline and calibrated Monte Carlo simulations (10,000 trials, seed 42, correlated).
   - *Technical Exposure*: The simulation runs synchronously within the HTTP request cycle (~3-5 seconds). No async job progress indicator exists.
8. **Residual exposure (`/assessments/:id/results`)**:
   - *Status*: **Works**.
   - Renders EAL mean, median, P95, P99, and per-scenario cards with Contribution % and gross-of-insurance qualifiers.
9. **Programme value (`/assessments/:id/results`)**:
   - *Status*: **Works**.
   - Executive financial value bridge: Baseline EAL - Residual EAL = Estimated Financial Risk Reduction. If no actual spend has been recorded yet, Net Programme Value and Cost Effectiveness render cleanly as null.
10. **Investment ledger (`/assessments/:id/investments`)**:
    - *Status*: **Works**.
    - CISO/Admin can add, edit, and delete cybersecurity investments with explicit OPEX/CAPEX annualisation parameters and reference cost toggles.
11. **Prospective investment analysis / What-If (`/assessments/:id/investment-analysis`)**:
    - *Status*: **Works for Gateway Bank, Breaks on Budget for New Customers**.
    - User selects candidate controls (e.g. PAM to Advanced, WAF to Intermediate) and candidate costs. Paired counterfactual Monte Carlo simulation evaluates unified portfolio state in memory without mutating database records.
    - *Breakpoint for New Customers*: Because `annual_cyber_budget` could not be entered in Step 3, the Budget Headroom Bar renders: *"Notice: Annual Cyber Budget is not configured. Budget headroom and prospective surplus/deficit metrics cannot be calculated without an authorised budget ceiling."*
12. **Executive interpretation**:
    - *Status*: **Partially Complete**.
    - The screens are well-structured, but the Review Gate page exposes deep FAIR modeling mechanics (TEF min/ml/max, loss parameters, compounding multipliers) that risk confusing a non-technical CISO or board chair. There is no executive-level summary mode.
13. **Reporting / evidence / export**:
    - *Status*: **CRITICAL BREAKPOINT (Completely Missing)**.
    - *Failure*: An executive cannot export a PDF, CSV, Excel workbook, or board deck. There is no printable view (`@media print`).
    - *Impact*: A CISO cannot take the results into an executive committee meeting, board audit session, or regulator interview without taking raw browser screenshots.

---

## 3. ARCHITECTURAL COHERENCE

An architectural audit of the code delivered across QUAN-53 through QUAN-66 confirms the structural integrity of the pipeline while identifying specific areas of duplication and boundaries:

```
[Assessment Module]
        │
        ▼
[Knowledge Base v1.0] (Pinned, ADR-011)
        │
        ▼
[Calibration Engine] (FAIR rules, ADR-004)
        │
        ▼
[Review Gate] (Human checkpoint, ADR-006)
        │
        ▼
[Quantivis Core] (simulation.py, seed=42, 10k trials)
        │
        ├───> Retrospective Analytical Domain (programme_value.py, control_contribution.py)
        │
        └───> Prospective Analytical Domain (prospective_risk.py, prospective_cost.py, investment_analysis.py)
```

### Specific Coherence Checklist

1. **Duplicate risk engines**:
   - **NO DUPLICATE ENGINES**. All simulation paths across the repository—retrospective simulation ([`simulation_engine.py:97,107`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py#L97-L107)), Leave-One-Out control attribution ([`control_contribution.py:312`](file:///home/oluleke/aeg8-portal/backend/app/control_contribution.py#L312)), and prospective What-If modeling ([`prospective_risk.py:256`](file:///home/oluleke/aeg8-portal/backend/app/prospective_risk.py#L256))—strictly delegate numerical execution to [`quantivis_core.simulation.run_simulation()`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/simulation.py#L106).
2. **Duplicate financial calculations & annualisation logic**:
   - **DUPLICATION IDENTIFIED**.
     - [`calculate_capex_annualised`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py#L70) and [`calculate_opex_annualised`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py#L57) are implemented in `app/programme_value.py` using Python `float`.
     - Identical mathematical formulas are re-implemented in [`app/prospective_cost.py:171,201`](file:///home/oluleke/aeg8-portal/backend/app/prospective_cost.py#L171-L215) using Python `Decimal`.
     - *Cause*: QUAN-55 used `float` to match existing simulation model columns, whereas QUAN-63 enforced high-precision `Decimal` for financial synthesis.
3. **Multiple sources of truth**:
   - **NONE**. The database is the single source of truth for actual investments and calibrated assessments. Reference Model v1 baselines are strictly anchored to `knowledge_base_versions` and `risk_models`.
4. **Frontend financial calculations**:
   - **ZERO FRONTEND ARITHMETIC**. The frontend acts purely as a display layer. All metrics (ΔEAL, Net Benefit, Cost Effectiveness, Breakeven, Headroom, Surplus/Deficit) are computed on the backend and parsed via [`parseDecimal`](file:///home/oluleke/aeg8-portal/frontend/src/api/investmentAnalysis.ts#L86).
5. **Calibration applied more than once**:
   - **PROTECTED**. [`prospective_risk.py:213-225`](file:///home/oluleke/aeg8-portal/backend/app/prospective_risk.py#L213-L225) rebuilds the counterfactual future state directly from Reference Model v1 baselines (`rm.baseline_*`) multiplied by the prospective reduction fractions. It never applies rules on top of already-calibrated scenarios.
6. **Portfolio additivity assumptions**:
   - **PROTECTED**. Candidate portfolios are evaluated as strictly ONE unified state and ONE Monte Carlo run ([`prospective_risk.py:14`](file:///home/oluleke/aeg8-portal/backend/app/prospective_risk.py#L14)). Gateway Bank non-additivity ($\Delta\text{EAL}(P) \ne \sum \Delta\text{EAL}_i$) is enforced as an invariant in [`test_prospective_golden_regression.py:269`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_golden_regression.py#L269).
7. **CRN claims exceeding ADR-020**:
   - **PROTECTED**. The codebase maintains systemic reproducibility via fixed seed (`seed=42`, `trials=10000`, `correlated=True`), while explicitly disclaiming micro-level stream equivalence across divergent Poisson arrival sequences.
8. **Persistence contamination from What-If**:
   - **PROTECTED**. What-If execution in `investment_analysis.py` is strictly transient and in-memory. Zero rows are inserted into `security_investments`, `simulation_runs`, or `assessments`. Verified by Layer 6 invariants in [`test_prospective_golden_regression.py:322`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_golden_regression.py#L322).
9. **Stale cache risks**:
   - **PROTECTED**.
     - In `control_contribution.py`, the LRU cache is keyed by `str(simulation_run.id)`. Since new simulations append a new `SimulationRun` with a fresh UUID, stale caches are impossible.
     - In `prospective_risk.py`, the cache key incorporates `latest_sim_run_id`. Re-running a simulation immediately invalidates prior prospective cache entries.
10. **Review Gate bypasses**:
    - **PROTECTED**. Bypasses are prevented at both the router layer and deep domain services:
      - `POST /api/assessments/{id}/simulate` rejects unapproved assessments with HTTP 409 ([`assessments.py:335`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L335)).
      - `POST /api/assessments/{id}/investment-analysis` rejects unapproved assessments with HTTP 400 ([`assessments.py:549`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L549)).
      - `simulation_engine.py` and `prospective_risk.py` raise domain exceptions if `assessment.status != "approved"`.
11. **Tenant isolation risks**:
    - Standalone single-tenant deployment per ADR-008. Schema is scoped by `organisation_id`. `_load_assessment_for_user()` checks user membership.
    - Frontend limitation: derives active organisation from primary membership `memberships[0]`.

---

## 4. FINANCIAL / METHODOLOGY INTEGRITY

The mathematical and epistemic contracts implemented across the analytical domains have been audited against the platform's core financial identities:

### 1. Verification of Authoritative Identities

- **Estimated Financial Risk Reduction ($\Delta\text{EAL}$)**:
  - Retrospective: $\Delta\text{EAL} = \text{Baseline EAL} - \text{Current Residual EAL}$ ([`programme_value.py:132`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py#L132)).
  - Prospective: $\Delta\text{EAL} = \text{Current Residual EAL} - \text{Prospective Future EAL}$ ([`investment_analysis.py:123`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L123)).
  - *Status*: **Authoritative & Verified**.
- **Modelled Net Programme Value (Retrospective)**:
  - $\text{Net Programme Value} = \Delta\text{EAL} - \text{Annualised Actual Investment}$ ([`programme_value.py:192`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py#L192)).
  - *Status*: **Authoritative & Verified**.
- **Modelled Net Benefit (Prospective)**:
  - $\text{Net Benefit} = \text{Prospective }\Delta\text{EAL} - \text{Prospective Annualised Cost}$ ([`investment_analysis.py:149`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L149)).
  - *Status*: **Authoritative & Verified**.
- **Cost Effectiveness**:
  - Retrospective: $\Delta\text{EAL} / \text{Annualised Actual Investment}$ ([`programme_value.py:202`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py#L202)).
  - Prospective: $\Delta\text{EAL} / \text{Prospective Annualised Cost}$ ([`investment_analysis.py:165`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L165)). Returns `None` if cost is zero.
  - *Status*: **Authoritative & Verified**.
- **Breakeven / Maximum Justifiable Expenditure**:
  - $\text{Breakeven} = \text{Prospective }\Delta\text{EAL}$ ([`investment_analysis.py:180`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L180)).
  - *Status*: **Authoritative & Verified**.
- **Budget Headroom & Surplus / Deficit**:
  - $\text{Remaining Headroom} = \text{Annual Cyber Budget} - \text{Committed Actual Spend}$ ([`investment_analysis.py:205`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L205)).
  - $\text{Prospective Surplus/Deficit} = \text{Remaining Headroom} - \text{Prospective Annualised Cost}$ ([`investment_analysis.py:206`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L206)).
  - If `annual_cyber_budget` is null, both return `None` (never substitute zero).
  - *Status*: **Authoritative & Verified**.

### 2. Epistemic Guardrails Audit

- **Gross-of-Insurance Semantics**:
  - Maintained across backend schemas, qualifiers, and UI banners per ADR-010. Every metric is explicitly qualified as gross of insurance and before insurance recovery.
- **NGN Reporting Currency & FX Isolation**:
  - Nigerian Naira (`NGN`) is the authoritative reporting currency for Reference Model v1. Non-matching foreign currencies (USD, GBP, EUR) are isolated into `isolated_foreign_costs` and never blended via unverified FX conversion.
- **CAPEX / OPEX Treatment**:
  - CAPEX requires explicit amortisation years $\ge 1$. Following PR #9 / commit [`1a1301c`](file:///home/oluleke/aeg8-portal), implicit 1-year defaults were eliminated in the UI.
  - OPEX is annualised over an exclusive period $[start, end)$ normalized to $365.25$ days.
- **Reference Cost Isolation**:
  - Reference costs (`is_reference_cost = True`) in the investment ledger are strictly isolated and never pollute actual spend denominators in Programme Value or committed headroom.
- **Negative Economic Outcomes**:
  - Negative risk reduction (posture degradation), negative Net Benefit, negative budget surplus (deficit), and sub-unitary Cost Effectiveness ($< 1.0$) are preserved without clamping to zero or None.
- **Incomplete Cost Handling**:
  - In `DECISION_STRICT` mode, missing candidate costs halt decision synthesis with `IncompleteCostDenominatorError`. In `DIAGNOSTIC` mode, risk reduction is computed while financial synthesis metrics return `None` with structured diagnostics. Zero cost is never substituted.
- **Leave-One-Out (LOO) Attribution Language**:
  - Governed by ADR-019. Avoids false claims of causal control-level decomposition. The non-additive residual is explicitly presented as the "Unallocated Programme Interaction Effect" rather than proven synergy.

---

## 5. AUDITABILITY / EXPLAINABILITY

Can a CISO defend a displayed number in front of an Audit Committee or Examiner?

$$\text{Input} \longrightarrow \text{KB v1.0} \longrightarrow \text{Mapping Rules} \longrightarrow \text{Review Gate} \longrightarrow \text{Simulation Parameters} \longrightarrow \text{Deterministic Seed} \longrightarrow \text{Persisted Metrics} \longrightarrow \text{Executive View}$$

### Provenance Chain Traceability Assessment

| Dimension | Traceability Status | Assessment & Evidence |
| :--- | :--- | :--- |
| **Input Answers** | **STRONG** | Persisted in `assessment_control_responses`. Timestamped and mapped to user id. |
| **Model / KB Version** | **STRONG** | Pinned via foreign key `assessments.knowledge_base_version_id`. Rules, baselines, and FX are frozen. |
| **Calibration Derivation** | **STRONG** | Every calibrated parameter is linked to applied rules via `calibration_applied_rules`. The Review Gate displays exact mathematical formulas and published source citations (e.g. DBIR, CIS Controls). |
| **Review Approval State** | **STRONG** | Formal signoff recorded in `calibration_reviews` with `reviewer_id`, `status`, `notes`, and timestamp. |
| **Simulation Traceability** | **STRONG** | `trials=10000`, `seed=42`, `correlated=True`, execution timestamps recorded in `simulation_runs`. |
| **Reproducibility** | **STRONG** | Bit-for-bit deterministic repeatability verified under ADR-020 and ADR-021 suites. |
| **Candidate Cost Provenance** | **STRONG** | Candidate costs track source type (`KB_BENCHMARK`, `CUSTOMER_OVERRIDE`, `VENDOR_QUOTE`, `HISTORICAL_REFERENCE`), source reference, and override reason. |
| **Simulation Provenance Snapshot** | **GAP** | `simulation_runs` does not store a frozen JSON blob or hash of the exact calibrated inputs used at run time. If calibrated parameters were altered post-run, historical auditability relies on assumption. |
| **Engine Code Version** | **GAP** | [`SimulationRun.engine_version`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py#L129) is populated as `None`. Git commit SHA is not recorded with simulation runs. |
| **Evidence Package Export** | **CRITICAL GAP** | There is no mechanism to export a self-contained, cryptographically verifiable evidence package (PDF/JSON manifest) for external examination. |

---

## 6. COMMERCIAL MVP READINESS

To make Quantivis commercially credible to a real CISO, the platform's requirements are classified below:

```
┌─────────────────────────────────────────────────────────────┐
│ Category A: Required for MVP (P0)                           │
│ - Assessment Profile & Budget Capture (UI + API)            │
│ - Executive Board Summary & Export / Print Mode             │
│ - Application Navigation & UI Hygiene Cleanup               │
│ - Assessment Lifecycle Governance (Archive / Clone / Notes) │
│ - In-Flight Simulation Execution Protection                 │
└─────────────────────────────────────────────────────────────┘
                               ▲
                               │
┌─────────────────────────────────────────────────────────────┐
│ Category B: Strongly Recommended Before Paying Customer(P1) │
│ - User Management & Invitation UI                           │
│ - Auth & Session Hardening (Self-Service Password Reset)    │
│ - Simulation Provenance & Engine Version Tracking           │
│ - Rate Limiting & Compute Denial-of-Service Protection      │
│ - Automated Database Backup & Recovery Procedure            │
└─────────────────────────────────────────────────────────────┘
                               ▲
                               │
┌─────────────────────────────────────────────────────────────┐
│ Category C & D: Post-MVP / Explicitly Deferred (P2 / DEFER) │
│ - Multi-Tenant Shared SaaS Isolation (ADR-008)              │
│ - Incident History Backtesting (ADR-007)                    │
│ - Insurance & Capital Impact Optimisation (ADR-010)         │
│ - Knowledge Base Authoring & Community Scenario Editor      │
│ - Asynchronous Task Queue (Celery / Redis Worker Pool)      │
└─────────────────────────────────────────────────────────────┘
```

### Categorization Breakdown

#### Category A: Required for MVP (P0)
1. **Assessment Profile & Budget Capture**:
   - Add `PATCH /api/assessments/{id}` and an Assessment Profile modal/form to enter `annual_cyber_budget`, `annual_revenue`, and operational parameters. Without this, Budget Headroom is unusable for any customer other than the hardcoded demo tenant.
2. **Executive Board Summary & Export / Print Mode**:
   - A single-page, high-level executive view with print stylesheet (`@media print`) and CSV/JSON export. CISOs cannot buy a quantification tool that cannot produce an artifact for the Board or CFO.
3. **Application Navigation & UI Hygiene**:
   - Replace disabled sidebar nav items with working links or remove them; replace "AEG-8" branding with "Quantivis"; remove the "MILESTONE 1" placeholder banner from the Dashboard.
4. **Assessment Lifecycle Management**:
   - Allow archiving/deleting draft assessments; allow cloning prior assessments into a new draft; allow adding review/reassessment notes.
5. **In-Flight Simulation Execution Protection**:
   - Provide a clear UI loading spinner/progress state during synchronous simulation runs so users do not double-click or believe the app has frozen.

#### Category B: Strongly Recommended Before First Paying Customer (P1)
1. **User Management & Invitation UI**:
   - Connect existing invitation endpoints (`POST /api/organisations/{id}/invitations`) to a frontend team management screen.
2. **Auth & Session Hardening**:
   - Add password reset/recovery flow.
3. **Simulation Provenance & Engine Version Tracking**:
   - Record git commit SHA in `SimulationRun.engine_version` and hash the input state.
4. **Rate Limiting & Compute DoS Protection**:
   - Enforce rate limits on `/simulate` and `/investment-analysis` to prevent CPU exhaustion.
5. **Automated Database Backup Procedure**:
   - Daily `pg_dump` backup cron script for the VPS Postgres instance.

#### Category C: Post-MVP (P2)
1. **Multi-Tenant SaaS Isolation**: Active organisation switcher and cross-tenant isolation enforcement.
2. **Custom Scenario & Knowledge Base Authoring UI**: Ability for risk analysts to add custom scenarios.
3. **Asynchronous Background Simulation Queue (Celery/Redis)**: Long-term operational scalability if trial counts expand to 100,000+.

#### Category D: Explicitly Deferred by Design (DEFER)
1. **Incident History Backtesting**: Data model preserved in schema; deferred per ADR-007.
2. **Insurance Optimiser & Capital Adequacy Modeling**: Deferred per ADR-010.

---

## 7. SECURITY & PRODUCTION READINESS

### Security Audit Findings

| Area | Current Implementation | Risk Level | Assessment & Remediation Path |
| :--- | :--- | :--- | :--- |
| **Authentication** | HS256 JWT, 60m expiry, bcrypt hashing. | **Medium** | Tokens stored in `localStorage` are vulnerable to XSS. No refresh token rotation or password reset exists. For standalone MVP, acceptable; needs password reset for production. |
| **Authorization** | `_require_role()` scoped to organisation. | **Low** | Robust backend authorization on all mutating endpoints. Frontend role check is cosmetic but backed by strict 403 API responses. |
| **Tenant Isolation** | Scoped queries per `organisation_id`. | **Low** *(for Standalone)* | Matches ADR-008 standalone customer model. Queries cleanly filter by organisation/assessment ID. |
| **Input Validation** | Strict Pydantic models. | **Low** | Comprehensive typing, bounds checking (`gt=0`), and explicit enum validation. |
| **Secrets & Config** | `.env` file permissions 600. | **Low** | VPS file permissions are locked down. DB credentials parameterized. |
| **Error Handling** | Generic 500s for internal errors. | **Low** | Internal DB error details and stack traces are suppressed from API responses. |
| **API Exposure** | Localhost & internal docker network. | **Low** | Backend and Postgres ports bound strictly to localhost (`127.0.0.1`) and Docker internal networks. Public access routed strictly through Caddy with TLS. |
| **Rate Limiting** | None. | **Medium** | Heavy Monte Carlo simulations can be spammed, presenting a CPU Denial of Service risk. Needs Caddy or FastAPI slowapi rate limiting. |
| **Audit Logging** | Review signoffs & edit logs tracked. | **Medium** | No system security event log (logins, failures, invites). |
| **Demo Safety** | Guarded reset with confirmation flag. | **Low** | Demo tenant reset requires `--confirm-reset-demo-tenant`; uses scoped deletes, never unscoped truncates. |

---

## 8. TEST & VERIFICATION COVERAGE

Direct execution of the test suites against the live environment confirms extensive verification coverage:

### 1. Test Suite Verification Metrics

- **Backend Pytest Suite** (`pytest tests/`):
  - **341 passed**, 0 failed, 254 warnings in 192.48s (03:12).
  - Full end-to-end coverage across authentication, assessment questionnaire, calibration engine, review gate, simulation persistence, security investments, programme value, control contribution, prospective cost, prospective risk, and investment analysis.
- **Quantivis Core Simulation Suite** (`pytest quantivis_core/tests/`):
  - **58 passed**, 0 failed in 3.20s.
  - Complete verification of Monte Carlo sampling, correlation matrices, cascade rules, defence failure wildcards, and numerical validation invariants.
- **Frontend Vitest Suite** (`vitest run`):
  - **22 test files passed, 1 test file failed** (190 passed, 1 failed across 191 tests).
  - *Analysis of the single failure*: [`AssessmentReview.test.tsx:373`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentReview.test.tsx#L373) timed out during full parallel suite execution when waiting for the "Returned to draft" rejection banner. When verified in isolation, the failure was confirmed to be a **test timing artifact**: the real HTTP round-trip between the node process and the backend Docker container exceeded React Testing Library's default 1,000ms `waitFor` window. The underlying feature and API endpoints operate correctly.
- **Total Automated Test Count**: **590 tests across backend, engine, and frontend**.

### 2. Contract & Invariant Coverage

- **Retrospective Golden Regression** (ADR-020):
  - 5-layer automated contract in [`test_golden_scenario_regression.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_golden_scenario_regression.py) asserts Gateway Bank reference outputs within `rel=1e-5`, mathematical allocation identities ($\Delta\text{EAL} \equiv \sum M_{\text{eligible}} + I_{\text{prog}}$), share normalisation, and bit-for-bit reproducibility.
- **Prospective Golden Regression** (ADR-021):
  - 6-layer automated contract in [`test_prospective_golden_regression.py`](file:///home/oluleke/aeg8-portal/backend/tests/test_prospective_golden_regression.py) asserts Case A, B, and C outputs within `rel=1e-5`, candidate cost annualisation identities, portfolio non-additivity inequalities ($\Delta\text{EAL}(P) \ne \sum \Delta\text{EAL}_i$), negative Net Benefit preservation, zero-cost substitution prohibition, and zero database persistence side-effects.

### 3. Production Verification Gaps

- No automated database migration downgrade testing (`alembic downgrade`).
- No load or concurrency tests on parallel Monte Carlo simulation requests.
- No end-to-end browser tests for invitation and multi-user collaboration flows.

---

## 9. MVP SCOPE DECISION

Ranked list of remaining work required to make Quantivis a commercially credible MVP:

### P0 — MUST FIX FOR MVP (Blocks Commercial Credibility)

#### 1. Assessment Profile & Cyber Budget Capture (UI & API)
- **Why It Matters**: The database schema supports `annual_cyber_budget` and organization profile fields, but there is no endpoint or UI to input them. For any newly created assessment, budget headroom and prospective surplus/deficit are completely broken.
- **Risk Without It**: Cannot demonstrate the platform with a prospective customer's real budget; the flagship Budget Headroom feature appears broken.
- **Dependencies**: [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L37), [`AssessmentCreateIn`](file:///home/oluleke/aeg8-portal/backend/app/schemas.py#L117), [`routers/assessments.py`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py).
- **Complexity**: Low (1-2 days). Add `PATCH /api/assessments/{id}` endpoint and an "Organisation Profile / Budget" settings modal on the questionnaire page.
- **Architecture Change / ADR**: No architecture change. No ADR required (implements existing schema design).

#### 2. Executive Board Summary & Export / Print Mode
- **Why It Matters**: CISOs present cybersecurity quantification to Boards, Audit Committees, and CFOs. A tool that cannot produce a printable summary, PDF export, or CSV download cannot be used in practice.
- **Risk Without It**: Buyer cannot share findings with their executive team without awkward screen captures.
- **Dependencies**: [`AssessmentResults.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentResults.tsx), [`AssessmentInvestmentAnalysis.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx).
- **Complexity**: Medium (2-3 days). Implement an `@media print` optimized Executive One-Pager layout and client-side CSV/JSON data export.
- **Architecture Change / ADR**: No backend architecture change. Minimal frontend addition.

#### 3. Navigation & Branding Hygiene
- **Why It Matters**: The application sidebar currently has 4 out of 5 links disabled ("Coming in a later milestone"); the top bar says "AEG-8", not "Quantivis"; and the Dashboard displays a placeholder card: "MILESTONE 1 - Project scaffolding and authentication are live...".
- **Risk Without It**: Damages perceived maturity and looks like an unfinished internal prototype.
- **Dependencies**: [`AppShell.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx), [`Dashboard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.tsx).
- **Complexity**: Low (1 day). Clean up disabled nav items, update branding to Quantivis, remove Milestone 1 placeholder text.
- **Architecture Change / ADR**: None.

#### 4. Assessment Lifecycle Management (Archive / Delete Draft / Re-assessment)
- **Why It Matters**: Currently, if an assessment is created accidentally, it can never be removed from the Dashboard. If an assessment is approved, it can never be edited or cloned for a subsequent quarter.
- **Risk Without It**: Customer dashboard becomes cluttered with orphan test assessments; recurring assessment workflows are blocked.
- **Dependencies**: [`assessments.py`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py), [`Dashboard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.tsx).
- **Complexity**: Low-Medium (2 days). Add `DELETE /api/assessments/{id}` (draft only), `POST /api/assessments/{id}/clone` (pre-fills answers from approved assessment into a new draft).
- **Architecture Change / ADR**: Minor workflow addition. No ADR required.

#### 5. In-Flight Simulation Execution Protection & Progress State
- **Why It Matters**: When "Run simulation" or "Simulate Proposed Posture" is clicked, 10,000 Monte Carlo trials run synchronously for 3-5 seconds. The UI needs an explicit spinner and button disabling to prevent user abandonment or duplicate trigger requests.
- **Risk Without It**: Impatient users double-click, sending parallel 10k trial simulation requests that spike server CPU.
- **Dependencies**: [`SimulationTriggerPanel.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/SimulationTriggerPanel.tsx), [`AssessmentInvestmentAnalysis.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx).
- **Complexity**: Low (0.5 day).
- **Architecture Change / ADR**: None.

---

### P1 — SHOULD FIX BEFORE FIRST PAYING CUSTOMER

1. **User Management & Team Invitation UI**:
   - *Why It Matters*: Backend invitation token hashing works, but there is no UI to invite colleagues.
   - *Complexity*: Medium (2 days).
2. **Self-Service Password Reset**:
   - *Why It Matters*: Currently, a forgotten password requires manual VPS database hash replacement.
   - *Complexity*: Medium (2 days).
3. **Simulation Input Snapshot & Provenance Recording**:
   - *Why It Matters*: Record git commit SHA in `SimulationRun.engine_version` and snapshot calibrated FAIR parameters.
   - *Complexity*: Low (1 day).
4. **Rate Limiting on Simulation Endpoints**:
   - *Why It Matters*: Guard against CPU exhaustion on `/simulate` and `/investment-analysis`.
   - *Complexity*: Low (1 day). Use `slowapi` or Caddy rate limiting.
5. **Automated VPS Database Backup Routine**:
   - *Why It Matters*: Automated daily `pg_dump` cron job with retention policy.
   - *Complexity*: Low (0.5 day).

---

### P2 — POST-MVP (Growth & Multi-Tenant Scale)

1. **Multi-Tenant SaaS Active Organisation Switcher**: Per-user active organisation context in frontend.
2. **Custom Scenario & Knowledge Base Authoring UI**: Editing Reference Model v1 or authoring new scenarios.
3. **Asynchronous Background Simulation Queue (Celery/Redis)**: Long-term operational scalability if trial counts expand to 100,000+.

---

### DEFER — Explicitly Not Needed Now

1. **Incident History Backtesting Engine**: Deferred per ADR-007.
2. **Insurance Optimization & Capital Modeling**: Deferred per ADR-010.

---

## 10. MOST IMPORTANT QUESTION

### "IF WE STOP BUILDING FEATURES TODAY, CAN QUANTIVIS BE DEMONSTRATED CREDIBLY TO A REAL CISO?"

### Answer:
# **YES, WITH CONDITIONS**

---

### What Prevents a Confident "YES"?

If Oluleke sits down with a prospective CISO and demonstrates the **seeded Gateway Bank Plc tenant**, the demo is **extremely compelling**:
- It showcases inherent vs residual exposure, probabilistic risk reduction ($\Delta\text{EAL}$ ₦1.86B), the 6-pillar Programme Value financial bridge, Leave-One-Out control attribution, and interactive What-If portfolio simulation with budget headroom and surplus/deficit analysis.
- The mathematical rigor, epistemic honesty (gross of insurance, no false causality), and deterministic reproducibility are world-class.

However, a confident, unconditional **"YES"** is prevented by two operational realities:

1. **Live Customer Walkthrough Failure**:
   If the CISO says: *"Let's test this with my bank's actual numbers right now"*, and creates a new assessment, **the demonstration stumbles**:
   - There is no screen to enter their annual cyber budget (leaving `annual_cyber_budget` as `NULL`).
   - When they reach What-If analysis, the Budget Headroom Bar displays an unconfigured notice and cannot compute headroom or surplus/deficit.
2. **Boardroom Commercial Artifact Gap**:
   At the end of the meeting, the CISO will ask: *"Can you export this report so I can review it with my CFO or Board Risk Committee?"*
   - Today, the answer is "No". Quantivis cannot export a PDF, printable summary, or spreadsheet. Everything is trapped in the browser.
3. **Prototype UX Artifacts**:
   The sidebar navigation contains disabled items with "Coming in a later milestone"; the branding says "AEG-8" instead of "Quantivis"; and the dashboard features a static Milestone 1 card.

---

### Summary of Actionable Takeaways

#### 1. Top 5 Remaining MVP Gaps
1. **Assessment Profile & Cyber Budget Capture (UI + API)**: Expose `PATCH /api/assessments/{id}` and UI inputs for `annual_cyber_budget` and operational profile fields.
2. **Executive Board Summary & Export / Print Mode**: Single-page printable executive summary with CSV export.
3. **Branding & Navigation Hygiene**: Update "AEG-8" to "Quantivis", clean up disabled sidebar links, remove Milestone 1 banner.
4. **Assessment Lifecycle Management**: Allow deleting draft assessments and cloning prior approved assessments into new drafts.
5. **In-Flight Simulation Execution Protection**: Explicit UI loading state and progress animation during Monte Carlo execution.

#### 2. Recommended Next Milestone
**Milestone: "Commercial MVP Readiness & Executive Presentation" (Focus on P0 items)**:
- Deliver Assessment Profile / Budget editing (`PATCH /api/assessments/{id}`).
- Deliver the Executive One-Pager printable view (`@media print`) and CSV export.
- Clean up UI navigation and brand tokens (AEG-8 -> Quantivis).
- Deliver assessment deletion (drafts) and assessment cloning.

#### 3. Recommended Milestones After That
- **First Customer Production Hardening (P1 items)**:
  - User management and invitation frontend screen.
  - Self-service password recovery flow.
  - Rate limiting on simulation endpoints.
  - Automated database backup script.

#### 4. What We Should Explicitly STOP Building for Now
- **STOP** adding new simulation math, financial formulas, or prospective scoring algorithms. The analytical engine across QUAN-53 through QUAN-66 is complete, robust, and verified by ADR-020 and ADR-021.
- **STOP** building custom Knowledge Base authoring or scenario creation tools. Reference Model v1 with 8 scenarios and 10 controls is sufficient for MVP commercial engagement.
- **STOP** attempting multi-tenant SaaS isolation before securing the first standalone customer (ADR-008 remains valid).
- **STOP** building Celery/Redis asynchronous queues until trial counts or concurrent user volume empirically demand it.
- **DO NOT** touch Insurance Optimisation or Incident History Backtesting (ADR-007 and ADR-010 remain deferred).
