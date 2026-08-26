# ADR-006

Decision: A visible human review step sits between the Calibration
Engine and Quantivis Core. Calibrated assumptions (including any
cascade/correlation overrides from ADR-004) are displayed for review and
edit before a simulation runs — never passed straight from questionnaire
answers to the Monte Carlo engine without a checkpoint a person can see.

Reason: This is the one place a Risk Analyst or CISO catches a bad
calibration before it becomes a confident, precise, board-ready number
that is wrong. Without a visible gate, this step is the most likely
thing to be silently skipped under delivery pressure. Progressive
disclosure (hiding FAIR variables from an Executive view) is a UI
decision; removing the checkpoint entirely is a governance failure.

Consequence: the Assessment → Calibration → Core pipeline is not a
single automatic pass. It pauses at one explicit review screen, for
every role that can trigger a simulation.
