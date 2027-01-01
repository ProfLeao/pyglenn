---
title: "pyglenn: A Python Toolkit for Thermochemical Properties Calculation from NASA Polynomials"
author: "Dr. Reginaldo G. Leão Jr."
date: "December 2026"
abstract: >
  pyglenn 0.6.0 evaluates standard molar heat capacity, enthalpy and
  entropy from NASA-9 polynomials. The Python package connects 3,795
  temperature intervals for 2,035 species to the original NASA Glenn
  records in a SQLite catalog. It supports calculations at fixed
  composition and fits polynomial coefficients to heat capacity data.
  Reference correlations for 18 species allow comparisons at specified
  temperatures. Users can supply coefficient covariance matrices to
  propagate uncertainty at fixed temperature.

---

# 1. Introduction

A combustion calculation may require the enthalpy of a gas at several
thousand kelvin and its heat capacity near room temperature. The NASA
Glenn tables used by the Chemical Equilibrium with Applications (CEA)
program represent these properties with different polynomials over
successive temperature intervals [1, 2]. Reproducing a tabulated value
requires the coefficients for the appropriate phase and interval, together
with the gas constant used to scale the original data.

pyglenn 0.6.0 converts the fixed-width records in `thermo.inp` into a SQLite
catalog. A user can trace an interval back to its source record, evaluate
a pure species or a mixture of specified composition, and fit NASA-9
coefficients to tabulated heat capacities. The caller supplies the
composition throughout a temperature sweep. Chemical equilibrium
calculations lie outside the scope of the package.

Verification of the evaluator compares its output with an independent
evaluation of the same polynomial. Comparison with a Shomate correlation
also includes differences between the two fits. Propagating coefficient
uncertainty requires additional information about the fitted parameters.

The MIT-licensed package is available from PyPI (`pip install pyglenn`).
It includes the catalog and requires Python 3.10 or later and NumPy.

# 2. Theoretical Background

## 2.1 NASA-9 representation

For each interval, seven coefficients $a_1$ through $a_7$ specify the
standard molar heat capacity. Integration introduces two constants,
$b_1$ for enthalpy and $b_2$ for entropy [1]. With $T$ expressed in
kelvin, the three dimensionless functions are

$$
\frac{C_p^\circ}{R} = \frac{a_1}{T^2} + \frac{a_2}{T} + a_3
+ a_4 T + a_5 T^2 + a_6 T^3 + a_7 T^4
\tag{1}
$$

$$
\frac{H^\circ}{RT} = -\frac{a_1}{T^2} + a_2 \frac{\ln T}{T} + a_3
+ \frac{a_4}{2} T + \frac{a_5}{3} T^2 + \frac{a_6}{4} T^3
+ \frac{a_7}{5} T^4 + \frac{b_1}{T}
\tag{2}
$$

$$
\frac{S^\circ}{R} = -\frac{a_1}{2 T^2} - \frac{a_2}{T} + a_3 \ln T
+ a_4 T + \frac{a_5}{2} T^2 + \frac{a_6}{3} T^3 + \frac{a_7}{4} T^4 + b_2
\tag{3}
$$

For a species whose reference phase is defined at 298.15 K, the Glenn
enthalpy convention sets $H^\circ(298.15\,\mathrm{K})$ to the standard
enthalpy of formation of that phase, within the precision of the fit.
A phase with no valid interval at 298.15 K cannot be evaluated there
by extrapolating the nearest fit through pyglenn.

When fitting new data, the user chooses the integration constants through
the reference conditions. An absolute fit requires both $H^\circ$ and
$S^\circ$ at the reference temperature. A relative fit sets both to zero
there and returns increments from that temperature.

Let $f_C$, $f_H$ and $f_S$ denote the right-hand sides of equations
(1) through (3). The calculator reads $R_{\mathrm{ref}}$ from the catalog
and converts these functions to molar SI units.

$$
C_p^\circ = R_{\mathrm{ref}} f_C, \qquad
H^\circ = R_{\mathrm{ref}} T f_H, \qquad
S^\circ = R_{\mathrm{ref}} f_S.
\tag{4}
$$

The bundled catalog records the Glenn value of $R$ (Table 1). For fixed
coefficients and temperature, replacing it with the universal value
multiplies each result by $R_{\mathrm{universal}}/R_{\mathrm{Glenn}}$.
The change in scale is approximately $-5.70$ parts per million. This
ratio describes the effect of the unit conversion alone.

| Symbol | Value in J/(mol K) | Use |
|:-------------------|-------------------:|:------------------------------------|
| `R_GLENN` | 8.314510 | Glenn catalog reference |
| `R_UNIVERSAL` | 8.31446261815324 | Universal gas constant |

: Gas constants in pyglenn.

## 2.2 Reading fixed-width records

The source file follows the layout in Appendix C of the NASA Glenn
report [1]. Two records identify a species block. Each temperature
interval then occupies three records, as shown in Table 2.

| Record | Fields used by the reader |
|:----------|:------------------------------------------------------------|
| 1 | Species name and comments |
| 2 | Interval count, reference code, composition, phase, molecular weight and formation enthalpy |
| 3 | Temperature limits and enthalpy offset |
| 4 | Coefficients $a_1$ through $a_5$ |
| 5 | Coefficients $a_6$, $a_7$, $b_1$ and $b_2$ |

: Records 3 through 5 repeat for each interval.

The reader accepts Fortran exponents such as `1.234567890D+05`.
In record 3, columns 1 through 11 and 12 through 22 give the lower and
upper temperature limits. Version 0.6.0 corrects the extraction of the
enthalpy offset $H^\circ(298.15\,\mathrm{K})-H^\circ(0\,\mathrm{K})$
from columns 66 through 80. The catalog stores this quantity in
`h_298_to_0`. It is distinct from the integration constant $b_1$ in
equation (2).

# 3. Architecture and data model

`ThermoDBBuilder` reads the source blocks and writes the SQLite catalog.
`ThermoDBQuery` retrieves species records and evaluates the dimensionless
functions. `ThermochemicalCalculator` selects the interval for a requested
temperature and applies equation (4). The fitting module solves the
inverse problem of estimating coefficients from heat capacity data.

The bundled database contains 2,035 species, including 1,266 gases,
296 liquids and 473 solids. Each of its 3,795 temperature intervals
has one coefficient vector. The twelve application tables in Table 3
preserve both the species index and the original organization of the
source file.

| Tables | Contents |
|:----------------------------------|:--------------------------------------------|
| `species` | Identity, phase, molecular weight and formation enthalpy |
| `temperature_intervals`, `coefficients` | Temperature bounds, enthalpy offsets and NASA-9 vectors |
| `file_metadata`, `metadata` | File header and dataset constants |
| `phase_schema`, `phase_records` | Schema version, source lines and original blocks |
| `phase_intervals`, `phase_transitions` | Interval links, candidate boundaries and evidence |
| `shomate_v1` | Reference ranges for comparison |
| `coefficient_covariances` | Optional covariance matrices by source interval |
| `species_uncertainty` | Legacy summaries by species |

: SQLite tables distributed with pyglenn 0.6.0.

A species name can occur in more than one source block. Keeping the
2,085 blocks separately allows the reader to recover the provenance
of intervals grouped under the same name. The catalog records 423
candidate pairs of adjacent phase records. A shared temperature boundary
alone does not establish a physical transition.

The 40 Shomate ranges cover 18 species. The legacy summaries cover all
2,035 species, including extrapolated entries. Neither dataset supplies
a covariance matrix for the NASA-9 coefficients. The covariance table
in the distributed catalog is empty.

# 4. Python API

The primary interface is the `ThermochemicalCalculator` class, which supports
the context-manager protocol for automatic resource management:

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    species = calc.get_available_species("CO2", exact_match=True)
    props = calc.calculate_properties(species[0].id, 1000.0)
    print(f"Cp = {props.cp:.2f} J/(mol·K)")
    print(f"H° = {props.h_relative:.1f} J/mol")
    print(f"S° = {props.s:.3f} J/(mol·K)")
```

No explicit database path is required; the package ships with a pre-built,
integrity-validated `thermo.db`. Users may supply a custom database file, and
legacy databases without the `metadata` table are migrated automatically on
connection (the additive metadata table is created; thermochemical rows are
never modified).

Key methods include:

- `calculate_properties(species_id, T) -> ThermoProperties`, scalar
  evaluation at a single temperature;
- `calculate_properties_range(species_id, temps, strict=False) ->
  list[ThermoProperties]`, bulk evaluation that loads the species intervals
  once and evaluates all temperatures in memory (preserving input order);
- `uncertainty(species_id, T) -> dict`, the per-species error budget with the
  mean Cp bias, its two-sigma spread, and the data source (`nist-janaf` or
  `extrapolated`);
- `h_sensible_to(species_id, T, t_ref=298.15)`,
  `dcp_dt(species_id, T)` (analytical derivative of Cp), and
  `gamma(species_id, T)` (Cp/Cv ratio);
- `mixture_properties(mixture, T, strict=True) -> MixedProperties`,
  mole-fraction-weighted properties of a fixed-composition mixture, on both
  molar and mass basis;
- `calculate_formation_enthalpy(species_id)` and
  `calculate_enthalpy_change(species_id, T1, T2)`;
- `get_available_species(pattern, exact_match=False, phase_detail=None)`,
  `find_species(...)`,
  and `list_all_species(phase_detail=None)` for species searches.
  Use `get_species_info()`, `get_species_data()`, and `get_statistics()` for
  database introspection, with `phase_detail` accepting `gas`, `liquid`, or
  `solid`;
- `validate_database()`, integrity checks (foreign keys, one coefficient set
  per interval, no orphan rows, ordered bounds, `num_intervals` agreement,
  semantic guards), used by the rebuild toolchain and the CLI.

Coefficient fitting is provided by the module-level functions
`fit_nasa7(...)` (single interval) and `fit_nasa7_multi(...)` (multiple
intervals with Cp and derivative continuity at each breakpoint).

Errors are reported through a formal exception hierarchy:
`ThermoCalcError` (base), `DatabaseNotConnectedError`,
`CompositionError` (invalid mixture composition),
`SpeciesNotFoundError` (carrying the requested `species_id`), and
`TemperatureOutOfRangeError` (carrying the requested temperature, species
name, and the valid interval bounds).

# 5. Command-Line Interface

pyglenn ships a CLI for rapid inspection and maintenance:

```bash
# Build or rebuild the database from thermo.inp
pyglenn build -i thermo.inp -o thermo.db

# Query a species
pyglenn query -s O2

# Ensure an existing database carries the canonical dataset metadata
pyglenn migrate-metadata -d thermo.db

# Run read-only integrity checks
pyglenn validate -d thermo.db
```

The `build` subcommand is needed only when users modify the source
`thermo.inp` or wish to regenerate a database. A reproducible rebuild script
(`scripts/rebuild_database.py`) rebuilds into a temporary file, validates it,
and atomically replaces the bundled asset only after every release gate passes.

# 6. Validation

## 6.1 NIST-JANAF Cross-Validation

The calculated properties were cross-validated against NIST-JANAF reference
tables (Chase, 1998), evaluated via the Shomate equation [3], for eighteen
species over their valid temperature ranges. Table 4 shows a representative
subset. Heat capacity and entropy agree within a fraction of a percent across
all species; the enthalpy column reflects relative errors on sensible
enthalpy, which diverge near 298.15 K as the reference value approaches zero.
The full per-species statistics feed the `uncertainty` API, which returns the
mean bias, the two-sigma spread, and the source for every species in the
database.

| Species | Mean Cp error (%) | Mean S° error (%) |
|---------|-------------------|-------------------|
| CO2     | −0.025            | −0.002            |
| N2      | −0.001            | +0.000            |
| CO      | +0.025            | +0.002            |
| H2O     | +0.845            | +0.053            |
| O2      | +0.101            | +0.008            |
| NH3     | −0.631            | −0.117            |
| SO2     | −0.463            | −0.067            |

: Mean relative error of pyglenn vs. NIST-JANAF (Chase, 1998), a
representative subset of the eighteen validated species.

## 6.2 Database Integrity

`validate_database()` and the `pyglenn validate` command verify foreign keys,
the one-to-one interval–coefficient relationship, the absence of orphan rows,
finite and ordered temperature bounds, agreement between the declared and
actual interval counts, and semantic guards (no coefficient-like species
names, finite positive molecular weights). The bundled database passes all
checks, and the rebuild script runs the same validation before replacing the
asset.

# 7. Conclusion

pyglenn links each set of NASA-9 coefficients to the temperature interval
and source record from which it was read. This link allows a user to
check the selected phase, reproduce the dimensional conversion and
compare the result with a reference correlation where one is available.
A quantitative uncertainty estimate for a new fit requires a model
of its coefficient errors.

---

## References

[1] B. J. McBride, M. J. Zehe, and S. Gordon, "NASA Glenn Coefficients for
Calculating Thermodynamic Properties of Individual Species," NASA/TP-2002-211556,
NASA Glenn Research Center, Cleveland, OH, September 2002.

[2] S. Gordon and B. J. McBride, "Computer Program for Calculation of Complex
Chemical Equilibrium Compositions and Applications," NASA RP-1311, NASA Lewis
Research Center, Cleveland, OH, October 1994.

[3] M. W. Chase, Jr., "NIST-JANAF Thermochemical Tables," 4th ed., J. Phys.
Chem. Ref. Data, Monograph 9, 1998.
