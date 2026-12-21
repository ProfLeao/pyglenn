---
title: 'pyglenn: A lightweight Python library for NASA Glenn thermochemical properties'
tags:
  - Python
  - thermochemistry
  - thermodynamics
  - NASA polynomials
  - combustion
  - SQLite
authors:
  - name: Reginaldo G. Leão Jr.
    orcid: 0000-0002-3596-2256
    corresponding: true
    affiliation: 1
affiliations:
  - name: Instituto Federal de Educação, Ciência e Tecnologia de Minas Gerais (IFMG), Arcos, Brazil
    index: 1
    ror: 0553w5c95
date: 21 December 2026
bibliography: paper.bib
---

# Summary

`pyglenn` (version 0.5.3) is an open-source Python package, distributed under the MIT license, for computing constant-pressure heat capacity ($C_p$), enthalpy ($H^\circ$), and entropy ($S^\circ$) from 7-term NASA polynomial coefficients (NASA-7). It converts legacy fixed-column FORTRAN `thermo.inp` files into a normalized SQLite3 relational database, exposes a statically typed Python API, and provides a command-line interface (`pyglenn`).

Unlike libraries that require compiling C/C++ extensions or configuring full reaction mechanisms, `pyglenn` depends only on NumPy (`numpy>=1.21`) at runtime and ships with a pre-built, validated database (`thermo.db`) containing 2,035 chemical species (1,266 gas, 296 liquid, and 473 solid) across 3,795 temperature intervals. Beyond scalar and batch property evaluation, the package computes sensible enthalpy, the analytical derivative $\mathrm{d}C_p/\mathrm{d}T$, the heat capacity ratio $\gamma = C_p/C_v$, fixed-composition mixture properties (on both molar and mass bases), and per-species uncertainty estimates audited against NIST-JANAF tables. It also includes least-squares fitting of NASA-7 coefficients with continuity constraints.

# Statement of need

Reliable thermochemical data are required for modeling reactive flows, combustion, aerospace propulsion, and chemical equilibrium. The NASA polynomial format, popularized by the Chemical Equilibrium with Applications (CEA) code from the NASA Glenn Research Center [@Gordon1994; @McBride2002], has become a standard representation for temperature-dependent thermodynamic properties over wide thermal ranges.

Working directly with `thermo.inp` files in Python poses two practical difficulties. The files use a rigid fixed-column FORTRAN layout, with `D` exponential notation instead of `E` and repeated records for phase transitions, so ad-hoc parsers break easily or silently accept corrupted values when columns shift or records are truncated. NASA Glenn/CEA polynomials also store dimensionless quantities ($C_p^\circ/R$, $H^\circ/RT$, and $S^\circ/R$) originally fitted with the CODATA 1986 gas constant ($R_{\text{GLENN}} = 8.314510\ \text{J/(mol}\cdot\text{K)}$); denormalizing them with the modern CODATA 2018/2022 value ($R_{\text{UNIVERSAL}} = 8.31446261815324\ \text{J/(mol}\cdot\text{K)}$) introduces a systematic bias of approximately $-5.7\ \text{ppm}$ in all dimensional outputs. `pyglenn` serves researchers, engineers, and educators in thermochemistry, chemical engineering, and combustion who need reproducible, typed access to NASA-7 catalogs from Python scripts or the command line without heavy chemical-kinetics suites.

# State of the field

Several established Python libraries address thermodynamic and thermochemical calculations. The original NASA CEA program [@Gordon1994] remains a reference for chemical equilibrium but works through FORTRAN text files without a native Python API. Cantera [@Goodwin2025] supports NASA-7 and NASA-9 polynomials for kinetics, flames, and reacting flows, but as a large C++ suite aimed at full reaction mechanisms it adds complexity for simple property queries, non-reacting mixtures, or coefficient fitting. CoolProp [@Bell2014] targets pure fluids and real-fluid mixtures via Helmholtz-energy equations of state, not catalogs of more than 2,000 high-temperature gas and condensed species. PYroMat [@Martin2022] focuses on education and cycle analysis, without transactional ingestion of `thermo.inp`, metadata tracking of $R_{\text{ref}}$, or multi-interval fitting with derivative continuity. Thermo [@Bell2016thermo] addresses process engineering, group-contribution methods, and phase equilibria through a broader dependency tree.

Extending these tools would not satisfy the need for a minimal library (NumPy as the only runtime dependency, paired with the standard-library SQLite3) that parses `thermo.inp` under strict validation, tracks $R_{\text{GLENN}}$ in metadata, returns immutable dataclasses, and includes constrained NASA-7 fitting; `pyglenn` fills that gap.

# Software design

`pyglenn` is organized into six modules (`models.py`, `builder.py`, `database.py`, `calculator.py`, `fitting.py`, and `cli.py`). The parser in `builder.py` uses dedicated line classifiers and a single SQLite transaction (`BEGIN`/`COMMIT`/`ROLLBACK`) rather than permissive regular expressions, rejects malformed blocks without silent recovery, and optionally merges repeated phase-transition records (`merge_duplicates=True`), recovering for example the 200–2,130 K range of `Cr(cr)`. The `database.py` schema stores `species`, `temperature_intervals`, `coefficients`, `file_metadata`, `metadata`, and `species_uncertainty` tables, matching the NASA-7 data model and SQLite schema of the companion Julia package `Glenn.jl` [@GlennJl]; the reference gas constant (`R_GLENN` or `R_UNIVERSAL`) is recorded in `metadata` and selected on connection, with non-destructive automatic migration for older databases, and `validate_database()` checks foreign keys, interval-to-coefficient mapping, ordered bounds, and data consistency.

Public methods on `ThermochemicalCalculator` return frozen dataclasses (`ThermoProperties`, `SpeciesInfo`, `SpeciesData`, `NASACoefficients`, `DatabaseStats`, `Mixture`, and `MixedProperties`) with a `py.typed` marker (PEP 561), and errors raise subclasses of `ThermoCalcError`. The calculator also provides `calculate_properties_range` (loading intervals once for long sweeps), `h_sensible_to`, `dcp_dt`, `gamma`, and `mixture_properties` (mole-fraction weighting with a mass basis via mean molar mass), while `fit_nasa7` and `fit_nasa7_multi` provide single- and multi-interval coefficient fitting with continuity of $C_p$ and $\mathrm{d}C_p/\mathrm{d}T$. The command-line tool exposes `pyglenn build`, `query`, `migrate-metadata`, and `validate`. Cross-validation against NIST-JANAF tables [@Chase1998] from 300 to 3,000 K shows sub-percent agreement for $C_p$ and $S^\circ$ (Table 1), populating the `species_uncertainty` table queried by `calc.uncertainty(species_id, temperature)`. The codebase is verified by 116 tests, `ruff`, and `mypy`.

Because `thermo.db` is bundled with the package, evaluating species properties requires no external files or manual database setup:

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    co2 = calc.get_available_species("CO2", exact_match=True)[0]
    props = calc.calculate_properties(co2.id, 1000.0)
```

![Figure 1: (a) Cp, H and S for a group of high-performance gases, (b) mixture properties of dry air, and (c) per-species Cp bias against NIST-JANAF.](figures/figure1.pdf)

Table 1: Mean relative error of pyglenn vs NIST-JANAF (Chase, 1998).

| Species | Mean Cp error (%) | Mean S° error (%) |
|---------|-------------------|-------------------|
| CO2     | −0.025            | −0.002            |
| N2      | −0.001            | +0.000            |
| CO      | +0.025            | +0.002            |
| H2O     | +0.845            | +0.053            |
| O2      | +0.101            | +0.008            |
| NH3     | −0.631            | −0.117            |
| SO2     | −0.463            | −0.067            |

# Research impact statement

`pyglenn` has been developed iteratively across public releases from `v0.1.0` to `v0.5.3`, introducing the typed dataclass API and `R_GLENN` metadata tracking (`v0.2.0`), mixture calculations and `fit_nasa7` (`v0.3.0`), merged phase-transition intervals (`v0.4.0`), and NIST-JANAF per-species uncertainty budgets with `phase_detail` filtering (`v0.5.0`). The package is published on PyPI (`pip install pyglenn`), includes a `conda` recipe, Sphinx documentation with four example notebooks (basic usage, fuel comparison, mixture properties, and coefficient fitting), the companion [pyglenn Labbook, Thermochemical Worked Examples](https://profleao.github.io/pyglenn-notebooks/), and an archival Zenodo release [@goncalves_leao_junior_2026_23917294].

Outside the project, `pyglenn` is integrated as an optional dependency (`difflow[pyglenn]`) in the Differentiable Flowsheets (`difflow`) framework developed by the Kitchin Research Group at Carnegie Mellon University [@KitchinDifflow]. Through `difflow.pyglenn_import`, `difflow` imports molar masses, enthalpies of formation, and $C_p(T)$ samples from the NASA Glenn/CEA database into JAX-differentiable `SpeciesData` structures for chemical process flowsheet simulation and optimization.

# AI usage disclosure

Generative artificial intelligence tools assisted with documentation review, test organization, and initial manuscript drafting. All architectural decisions, scientific implementations, numerical validations against NIST-JANAF data, and the final review of the code and manuscript were performed by the author.

# Acknowledgements

The author thanks the open-source scientific software community and the maintainers of the NASA Glenn/CEA and NIST-JANAF reference databases for making these thermochemical datasets publicly available.

# References
