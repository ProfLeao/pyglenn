# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the versioning follows [SemVer](https://semver.org/).

## [0.6.2] - Unreleased

### Added

- `get_available_species` and `find_species` accept `case_sensitive=True`
  for exact and substring searches. Combine it with `exact_match=True`
  and `phase_detail='gas'` to select cobalt (`Co`) without matching
  carbon monoxide (`CO`). Searches still ignore case by default.
  [Issue #11](https://github.com/ProfLeao/pyglenn/issues/11)

## [0.6.1] - 2027-01-01

### Added

- Three notebooks cover covariance propagation, catalog reconstruction and
  the command line. The four existing tutorials now cover more properties,
  gas mixtures and both NASA-9 fitting modes.
- The release audit reports the Monte Carlo standard error of each estimated
  standard deviation relative to its analytical value.

### Changed

- Updated the Zenodo paper and quick reference. Changes to example notebooks
  now trigger a documentation build and deployment on the main branch.

### Fixed

- Normal Monte Carlo sampling now uses the principal square root of the
  correlation matrix. Seeded samples can differ from 0.6.0, but eigenvector
  signs and rotations within repeated eigenspaces cancel up to roundoff.

## [0.6.0] - 2026-12-22

### Added

- Phase provenance, transition evidence and Gibbs residuals where documented.
- NASA-9 fitting with explicit relative and absolute modes.
- Exact fixed-composition coefficients, validated refits and separate
  ideal-gas mixing entropy and pressure terms.
- Signed Shomate differences by temperature for 18 species.
- Fixed-temperature joint covariance propagation and seeded Monte Carlo
  with fixed or adaptive budgets. The bundled data contain no covariance models.

### Changed

- Rebuilt the SQLite catalog with source blocks and 40 reference ranges.
  Existing species identifiers and all 3795 coefficient sets are unchanged.

### Deprecated

- Fitting names containing `nasa7`, omitted fitting mode and calls to
  `uncertainty` without `model` remain supported throughout 0.6.x.

### Fixed

- Read the reference enthalpy offset from the fixed-width source field.
- Use an ASCII conversion banner on Windows terminals.

## [0.5.3] - 2026-12-21

### Added

- `ACCESSIBILITY.md` statement.
- `RELEASE_CHECKLIST.md` with the actions and checks per type of change.

### Changed

- PyPI publication now runs when a GitHub Release is published, and skips
  versions already present on PyPI.
- Documentation for `uncertainty` and `phase_detail` added to the usage guide,
  the homepage feature list, the database page, and the cheat sheet.
- README: added the `species_uncertainty` table, a PyPI version badge, and a
  link to the paper PDF.
- Zenodo paper updated to describe 0.5.3, the eighteen validated species, and
  the per-species error budget; its PDF was regenerated.

### Fixed

- The avoid-ai-writing audit script no longer flags Markdown table separators
  as ASCII art.

## [0.5.2] - 2026-12-21

### Added

- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1).
- `SECURITY.md` with a supported-versions table and a private reporting path.
- Issue templates for bug reports and feature requests.
- Pull request template listing the project checks.

## [0.5.1] - 2026-11-27

### Added

- `CONTRIBUTING.md` guide covering development setup, checks, tests,
  documentation, the database rebuild, and the release process.

### Changed

- Release blog restructured: English only, with posts inlined on the page
  (newest first) and a permalink per post.

### Removed

- Python 3.9 support (end of life). The minimum supported version is now 3.10.

## [0.5.0] - 2026-11-25

### Added

- `ThermochemicalCalculator.uncertainty(species_id, temperature)`: per-species
  thermochemical error budget (Cp/H/S) validated against NIST-JANAF tables,
  backed by a `species_uncertainty` SQLite table populated by
  `scripts/populate_uncertainty.py`.
- `phase_detail` field (`gas`, `liquid`, `solid`) on `SpeciesInfo` and
  `SpeciesData`, derived from the raw `thermo.inp` phase code.
- `phase_detail=` filter on `get_available_species`, `find_species` and
  `list_all_species`.
- Trilingual release blog (pt/en/es) and extended example notebooks covering
  `uncertainty` and `phase_detail`.

### Changed

- Rebuilt the bundled `thermo.db` with `phase_detail` populated for all 2 035
  species (1 266 gas, 296 liquid, 473 solid).

## [0.4.0] - 2026-11-14

### Added

- Bundled dataset rebuilt with merged phase-transition records: 3,779 → 3,795
  temperature intervals (e.g. `Cr(cr)` now spans 200–2130 K).

### Removed

- `get_properties_range` — use `calculate_properties_range` instead.

## [0.3.1] - 2026-11-14

### Added

- `ThermoDBBuilder.parse_and_load(..., merge_duplicates=True)` — opt-in merging
  of repeated species records (phase transitions), recovering the truncated
  high-temperature ranges of condensed species (e.g. `Cr(cr)`). Off by default.

## [0.3.0] - 2026-10-31

### Added

- `h_sensible_to(species_id, temperature, t_ref=298.15)` — sensible enthalpy.
- `dcp_dt(species_id, temperature)` — analytical derivative of Cp.
- `gamma(species_id, temperature)` — Cp/Cv ratio (ideal gas).
- `Mixture` and `MixedProperties` dataclasses plus
  `ThermochemicalCalculator.mixture_properties(...)` — mole-fraction-weighted
  mixture properties (molar and mass basis) for a fixed composition.
- `CompositionError` (subclass of `ThermoCalcError`) for invalid mixture
  compositions.
- `fit_nasa7(temperatures, cp_values, ...)` — least-squares fitting of NASA-7
  coefficients to tabulated Cp(T) data, honoring the
  `H°(t_ref) = h_ref` convention (`b1`, not `a6`).
- `fit_nasa7_multi(temperatures, cp_values, breakpoints, ...)` — multi-interval
  NASA-7 fit with continuity of Cp and its first derivative at each breakpoint.
- `NOTICE` of attribution (Glenn.jl lineage) and `py.typed` for type
  consumers.

### Changed

- Docstrings of `h_relative`/`calculate_enthalpy_change` clarify the NASA-7
  convention: `H°(298.15 K) = ΔH°f(298.15 K)` (integration constant `b1`).
- NumPy (`numpy>=1.21`) added as the first runtime dependency (used by
  `fit_nasa7`).

### Deprecated

- `get_properties_range` — use `calculate_properties_range`. Removal in 0.4.0.

## [0.2.0] - 2026-08-22

### Added

- Typed public API (dataclasses: `ThermoProperties`, `SpeciesInfo`,
  `NASACoefficients`, `IntervalData`, `SpeciesData`, `DatabaseStats`).
- Dataset reference constant `R_GLENN = 8.314510` (CODATA 1986) and the
  `metadata` table; automatic migration in `connect()`.
- State-based parser with validation; dataset rebuild (2,035 species,
  3,779 intervals).
- `validate_database()` and the `validate`/`migrate-metadata` CLI commands.
- Compatibility contract (`docs/COMPATIBILITY_CONTRACT.md`).

### Fixed

- `heat_of_formation_298K` extraction (columns 65–80 of RECORD 2).
