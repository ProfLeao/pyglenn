# Compatibility Contract — pyglenn 0.2.0

**Date:** 2026-08-22
**Basis:** Glenn.jl v0.4.0 → pyglenn audit (`PYGLENN_PARITY_PLAN.md` / `PLANO_PARIDADE_PYGLENN.md`)

This document records the **Stage 0** decisions (compatibility contract). It is
authoritative over the subsequent stages: any implementation that contradicts a
decision here must be treated as a bug.

---

## D1. Typed API — BREAKING (G1)

Public methods now return **dataclasses** (`src/pyglenn/models.py`) instead of
`dict`. There will be no compatibility layer that keeps `dict` as the default
return type.

| Current method | New return type |
|---|---|
| `ThermochemicalCalculator.calculate_properties` | `ThermoProperties` |
| `ThermochemicalCalculator.calculate_properties_range` (new) | `list[ThermoProperties]` |
| `ThermochemicalCalculator.get_properties_range` | `dict[float, ThermoProperties]` |
| `ThermochemicalCalculator.get_available_species` | `list[SpeciesInfo]` |
| `ThermoDBQuery.find_species` | `list[SpeciesInfo]` |
| `ThermoDBQuery.get_species_data` | `SpeciesData` (species + `list[IntervalData]`) |
| `ThermoDBQuery.get_species_info` (new) | `SpeciesInfo | None` |
| `ThermoDBQuery.get_species_for_temperature` | `IntervalData | None` |
| `ThermoDBQuery.list_species_page` | `tuple[list[SpeciesInfo], int]` |
| `ThermoDBQuery.list_all_species` (new) | `list[SpeciesInfo]` |
| `ThermoDBQuery.get_statistics` | `DatabaseStats` |

- Frozen dataclasses with precise optional types for nullable fields (`formula`,
  `molecular_weight`, `heat_of_formation_298K`, `h_298_to_0`).
- Nullable fields remain `None`; they never silently become `0.0`.
- `dataclasses.asdict()` is the documented mechanism for JSON/serialization.
- Coefficient **inputs** (e.g. `calculate_cp/h/s`) keep accepting either
  `dict` **or** `NASACoefficients` — only the **return** type changes.

## D2. Compatibility policy for dict results

- `dict` results are **removed** from public methods; there is no dual-return
  deprecation period.
- Consumers migrate via `CHANGELOG` + a migration guide in the documentation
  (before/after examples with `dict` and with dataclass).
- `dict` continues to exist only as an accepted **input** format (coefficients).

## D3. Metadata migration — AUTOMATIC on connect (G2/G6)

- `ThermoDBQuery.connect()` detects a legacy database (without the `metadata`
  table) and applies the migration **automatically**, writing the canonical keys.
- Write scope: **only** the additive `metadata` table. It never changes
  `species`, `temperature_intervals`, or `coefficients`.
- The fallback to `R_UNIVERSAL` now happens **only** when the `gas_constant_ref`
  value is missing, invalid, or implausible — no longer because the table is
  absent.
- `migrate_metadata()` remains public and idempotent (automation calls it).
- **Impact on existing tests:** `test_reference_gas_constant_legacy_fallback_and_migration`
  must be updated (the legacy fallback for a missing table no longer exists).

## D4. Cross-language numerical tolerances

| Quantity | Tolerance |
|---|---|
| Cp, S (J/(mol·K)) | `rel_tol=1e-9`, `abs_tol=1e-6` |
| H (J/mol) | `rel_tol=1e-9`, `abs_tol=1e-6` |
| ΔH°f of O2 (= 0) | `abs_tol=1.0` J/mol |

- Comparisons use `math.isclose(..., rel_tol=..., abs_tol=...)`; they never
  compare rounded display output.
- `rel_tol=1e-9` is loose enough for evaluation-order differences between Julia
  and Python, and strict enough to detect the ~5.7 ppm bias (5.7e-6).

## D5. Canonical value of the reference constant

- The `gas_constant_ref` key must be written with the literal string **`'8.314510'`**
  (not `str(R_GLENN)`, which would produce `'8.31451'`).
- `gas_constant_ref_source = 'NASA Glenn/CEA thermo.inp (CODATA 1986)'`.
- `R_GLENN = 8.314510` (float) remains the numeric value used in calculations;
  this decision concerns only the **persisted textual representation**.

## 0.6.x target contract

These are approved requirements for the candidate release. They supplement
D1–D5 and do not describe availability in 0.5.3. See the
[implementation sequence](FUTURE_IMPROVEMENTS.md) for verification steps.

### Public API and migration

- Export `fit_nasa9` and `fit_nasa9_multi`. Keep `fit_nasa7` and
  `fit_nasa7_multi` as deprecated aliases for the same nine coefficients.
  Preserve calls without an explicit fitting mode during migration.
  Support `relative` and `absolute`. The latter requires both physical
  anchors, H and S. Propagate them across intervals of the same phase.
- `discrepancy(species_id, temperature) -> DiscrepancyResult` compares
  properties against an identified reference valid at the requested T.
  Report unavailable data and the reason if no such reference exists.
- `uncertainty(species_id, temperature, *, model=...)` distinguishes omission
  via an internal sentinel. As a narrow exception to D2, omitted model
  preserves the historical dict or None. Explicit None requests a documented
  database model. A supplied model records an external assumption. Both
  explicit paths return a typed UncertaintyResult with status and reason
  when evidence is insufficient. Never assign a distribution to the legacy
  summary or infer covariance from discrepancies between catalogs.
- Emit DeprecationWarning with migration guidance for old fitting names,
  omitted fitting mode and the legacy uncertainty call. Preserve these
  paths throughout 0.6.x. Announce removal in advance with a migration guide.
- Keep frozen typed records and the PEP 561 marker. Link phase and transition
  records to species with stable identifiers, conditions, source and
  verification status. Preserve original records and legacy tables through
  additive, versioned, transactional migrations. Record covariance parameter
  order and units. D3 does not authorize other implicit schema changes.

### Physical and numerical boundaries

- For documented coexistence under common conditions, report ΔH, ΔS and
  ΔG = ΔH − T ΔS. Compare |ΔG| with atol + rtol × max(|ΔH|, |T ΔS|)
  using calibrated parameters. Preserve the original coefficients.
- `mixture_coefficients(mixture, *, breakpoints=None, strict=False, tolerances=None)`
  returns a frozen MixtureCoefficients record. The optional partition includes
  both endpoints, unlike the internal breakpoints of the multi-interval fitter.
  Intersect domains of positive fractions, preserve composition, and use the
  union of required interior boundaries. Combine all nine coefficients
  including b1 and b2 on a molar basis. Additional subdivisions remain exact.
- Keep ideal gas entropy corrections separate from the reference polynomials.
  Add −R Σ xᵢ ln xᵢ and −R ln(P/P°) only in the physical layer, with
  P° = 1 bar, P positive and zero contribution for xᵢ = 0. Do not apply
  gas corrections to condensed phases.
- Select `exact` by default. Removing a required fit boundary permits
  `refit` only if physically valid and strict is false. Never bridge a
  physical transition by smoothing. Require finite results and
  |fit − reference| ≤ atol + rtol × |reference| at every validation point
  for each of Cp, H and S. Document calibrated defaults and allow overrides.
  D4 cross-language tolerances serve a different purpose.
- Use an independent Chebyshev–Lobatto grid, both sides of boundaries,
  endpoints, adaptive refinement and stationary points where applicable.
  Document stopping rules, near-zero absolute errors and the limits of
  sampled maxima. Warn on every accepted refit. Report method, is_exact,
  temperature_intervals, references, effective tolerances, verification grid,
  maximum absolute and applicable relative errors and RMSE per property.
- For UQ-1, document joint input assumptions and provenance. At fixed T
  propagate covariance as J Σ Jᵀ. For conventional Monte Carlo, support
  fixed budgets and adaptive batches, per-estimator precision targets,
  sample limits, seeds and independent replicates. Record settings and
  diagnostics. Flag adaptive exhaustion without convergence. Distinguish
  sampling error from propagated uncertainty.

## Versioning

- Pre-1.0: a return-type change is **breaking** → minor bump: `0.1.13 → 0.2.0`.
- `pyproject.toml` (dynamic via `__init__.__version__`), `conda.recipe/meta.yaml`,
  and generated distributions are bumped together.

## Contract acceptance criteria

1. Public methods return the dataclasses listed in D1.
2. `dataclasses.asdict()` reconstructs the old equivalent `dict` (same keys).
3. `connect()` automatically migrates a legacy database without touching
   thermochemical data.
4. D4 tolerances are applied in cross-language tests.
5. `gas_constant_ref` is persisted as `'8.314510'`.
