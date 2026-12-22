---
title: 'pyglenn: A Python library for thermochemical property evaluation and NASA-9 polynomial fitting'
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
date: 22 December 2026
bibliography: paper.bib
---

# Summary

The 0.6.0 candidate of `pyglenn` evaluates molar heat capacity, enthalpy and entropy using NASA-9 polynomials [@McBride2002]. Seven coefficients describe the temperature dependence of heat capacity. Two integration constants set the enthalpy and entropy references. The package pairs a SQLite catalog of 2,035 species and 3,795 intervals with a Python interface for evaluating and fitting these functions. NumPy is the sole required numerical dependency.

For example, a researcher fitting heat capacity data for a combustion product can supply an enthalpy and an entropy at one reference temperature. The resulting polynomial then supports energy balances in the same reference convention. When only heat capacity is known, relative mode makes the missing information explicit.

# Statement of need

Reliable thermochemical data are required for modeling reactive flows, combustion, aerospace propulsion, and chemical equilibrium. The NASA polynomial format, popularized by the Chemical Equilibrium with Applications (CEA) code from the NASA Glenn Research Center [@Gordon1994; @McBride2002], has become a standard representation for temperature-dependent thermodynamic properties over wide thermal ranges.

Working directly with `thermo.inp` files in Python poses two practical difficulties. The files use a rigid fixed-column FORTRAN layout, with `D` exponential notation instead of `E` and repeated records for phase transitions, so ad-hoc parsers break easily or silently accept corrupted values when columns shift or records are truncated. NASA Glenn/CEA polynomials also store dimensionless quantities ($C_p^\circ/R$, $H^\circ/RT$, and $S^\circ/R$) originally fitted with the CODATA 1986 gas constant ($R_{\text{GLENN}} = 8.314510\ \text{J/(mol}\cdot\text{K)}$); denormalizing them with the modern CODATA 2018/2022 value ($R_{\text{UNIVERSAL}} = 8.31446261815324\ \text{J/(mol}\cdot\text{K)}$) introduces a systematic bias of approximately $-5.7\ \text{ppm}$ in all dimensional outputs. `pyglenn` serves researchers, engineers, and educators in thermochemistry, chemical engineering, and combustion who need reproducible, typed access to NASA-9 catalogs from Python scripts or the command line without heavy chemical-kinetics suites.

# State of the field

NASA CEA provides chemical equilibrium calculations [@Gordon1994]. Cantera supports thermodynamic models within reacting-flow workflows [@Goodwin2025]. CoolProp provides fluid equations of state [@Bell2014], while PYroMat supports cycle analysis [@Martin2022]. The specific task addressed here is to preserve the source record as a user moves between a fixed-width catalog, property queries and fitting. The same database also supports the Julia reader Glenn.jl [@GlennJl].

# Software design

The builder preserves the original blocks, including 39 records without polynomial intervals. The query layer retains the species identifiers used by earlier versions. A source identifier and line number distinguish multiple blocks for the same species. A shared temperature boundary alone cannot establish phase coexistence. The transition interface reports whether the available evidence supports a Gibbs energy comparison.

For a mixture at fixed composition, the calculator intersects the valid domains and partitions the result at every required boundary. Linearity allows a mole-fraction weighted sum of all nine coefficients on each piece. The entropy correction for an ideal gas mixture depends on composition and pressure and is evaluated separately. If a user removes a fit boundary, a refit must pass property-specific checks on a separate grid. In the seven-case pilot, 20 of 28 proposed partitions passed. All six multicomponent single-interval fits spanning 300 to 6000 K failed. Retaining the original partition avoids that approximation.

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    co2 = calc.get_available_species("CO2", exact_match=True)[0]
    props = calc.calculate_properties(co2.id, 1000.0)
    comparison = calc.discrepancy(co2.id, 1000.0)
```

# Verification and limits

The release audit checks the identities relating heat capacity to derivatives of enthalpy and entropy. It then reads the original fixed-width coefficient fields independently and compares each interval with a 60-digit evaluation and Cantera 3.2.0 using a common gas constant. Across 18,975 evaluations the largest absolute enthalpy difference from Cantera was below 0.00001 J/mol. These comparisons exercise the polynomial evaluator. No equilibrium calculation was performed.

The external comparison uses Shomate data for 18 species [@Chase1998]. For methane at 6000 K the difference in heat capacity reaches 39.81 J/(mol K). Catalog differences depend on temperature and cannot establish a probability law. The calculator propagates a supplied joint coefficient covariance analytically at fixed temperature. In a synthetic oxygen example, standard deviations estimated from four independent Monte Carlo replicates agreed within 0.49 percent with analytical values. The distributed catalog supplies no coefficient covariance estimates. Reproduction commands, sampling grids and limitations appear in the validation guide.

# Research impact statement

`pyglenn` has been developed iteratively across public releases from `v0.1.0` to `v0.5.3`, introducing the typed dataclass API and `R_GLENN` metadata tracking (`v0.2.0`), mixture calculations and `fit_nasa7` (`v0.3.0`), merged phase-transition intervals (`v0.4.0`), and NIST-JANAF per-species uncertainty budgets with `phase_detail` filtering (`v0.5.0`). The package is published on PyPI (`pip install pyglenn`), includes a `conda` recipe, Sphinx documentation with four example notebooks (basic usage, fuel comparison, mixture properties, and coefficient fitting), the companion [pyglenn Labbook, Thermochemical Worked Examples](https://profleao.github.io/pyglenn-notebooks/), and an archival Zenodo release [@goncalves_leao_junior_2026_23917294].

Outside the project, `pyglenn` is integrated as an optional dependency (`difflow[pyglenn]`) in the Differentiable Flowsheets (`difflow`) framework developed by the Kitchin Research Group at Carnegie Mellon University [@KitchinDifflow]. Through `difflow.pyglenn_import`, `difflow` imports molar masses, enthalpies of formation, and $C_p(T)$ samples from the NASA Glenn/CEA database into JAX-differentiable `SpeciesData` structures for chemical process flowsheet simulation and optimization.

# AI usage disclosure

Generative AI assisted with implementation, test design, execution of numerical checks, documentation and manuscript drafting. The 0.6.0 candidate and the reported results remain subject to author review before submission.

# Acknowledgements

The author thanks the open-source scientific software community and the maintainers of the NASA Glenn/CEA and NIST-JANAF reference databases for making these thermochemical datasets publicly available.

# References
