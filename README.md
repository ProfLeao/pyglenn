# pyglenn thermochemical property calculator

[![CI](https://github.com/ProfLeao/pyglenn/actions/workflows/ci.yml/badge.svg)](https://github.com/ProfLeao/pyglenn/actions/workflows/ci.yml)
[![Docs](https://github.com/ProfLeao/pyglenn/actions/workflows/docs.yml/badge.svg)](https://profleao.github.io/pyglenn)
[![PyPI](https://img.shields.io/pypi/v/pyglenn.svg)](https://pypi.org/project/pyglenn/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25869959.svg)](https://doi.org/10.5281/zenodo.25869959)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

pyglenn calculates heat capacity, enthalpy and entropy from NASA-9
polynomials. The bundled SQLite catalog covers 2,035 species and 3,795
temperature intervals.

[Documentation](https://profleao.github.io/pyglenn/) · [Notebooks](https://github.com/ProfLeao/pyglenn/blob/main/examples/README.md) · [Quick reference (PDF)](https://github.com/ProfLeao/pyglenn/blob/main/docs/cheat_sheet/cheat_sheet.pdf)

## Installation

Python 3.10 or later is required. Choose pip or Conda.

```bash
python -m pip install pyglenn
```

```bash
conda install conda-forge::pyglenn
```

To install from a source checkout, run `python -m pip install .` in the
repository root.

## Carbon monoxide at 1000 K

By default, an exact search for `CO` also finds cobalt (`Co`). In pyglenn
0.6.2 and later, use `case_sensitive=True` to distinguish them. Unpacking
one record raises `ValueError` if the search returns zero or multiple matches.

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    (co,) = calc.get_available_species(
        'CO', exact_match=True, case_sensitive=True, phase_detail='gas'
    )
    props = calc.calculate_properties(co.id, 1000.0)

print(f"Cp = {props.cp:.2f} J/(mol·K)")
print(f"H° = {props.h_relative:.1f} J/mol")
print(f"S° = {props.s:.3f} J/(mol·K)")
```

## Features and examples

- [Find species by name and phase](https://profleao.github.io/pyglenn/examples/01_basic_usage.html) with optional case-sensitive matching.
- [Compare fuels](https://profleao.github.io/pyglenn/examples/02_fuel_comparison.html) using sensible enthalpy, dCp/dT and Cp/Cv.
- [Calculate mixture properties](https://profleao.github.io/pyglenn/examples/03_mixture_properties.html) on a molar or mass basis.
- [Fit NASA-9 polynomials](https://profleao.github.io/pyglenn/examples/04_fitting.html) over one or more temperature intervals.
- [Propagate coefficient uncertainty](https://profleao.github.io/pyglenn/examples/05_uncertainty_analysis.html) analytically or by Monte Carlo sampling.
- [Rebuild the catalog](https://profleao.github.io/pyglenn/examples/06_database_management.html) from `thermo.inp` or [query it from the command line](https://profleao.github.io/pyglenn/examples/07_cli_usage.html). The CLI evaluates the first substring match.

See the [usage guide](https://profleao.github.io/pyglenn/usage.html) for units, migration from
0.5.x and reproducibility of seeded simulations. The [database guide](https://profleao.github.io/pyglenn/database.html)
covers the schema and gas constants. The [validation report](https://profleao.github.io/pyglenn/validation.html)
compares pyglenn with Cantera and NIST Shomate data.

## Citation

Cite the [Zenodo paper for pyglenn 0.6.1](https://doi.org/10.5281/zenodo.25869959)
and report the software version you ran. For an unreleased checkout,
include the commit. Identify the source of any custom database.

[BibTeX](https://github.com/ProfLeao/pyglenn/blob/main/docs/paper_zenodo/citing-zenodo.bib) · [CITATION.cff](https://github.com/ProfLeao/pyglenn/blob/main/CITATION.cff) · [Paper (PDF)](https://github.com/ProfLeao/pyglenn/blob/main/docs/paper_zenodo/paper.pdf) · [All editions](https://doi.org/10.5281/zenodo.21324585)

## Project

Dr. Reginaldo G. Leão Jr. · [Contact](mailto:prof.reginaldo.leao@gmail.com) · [Contributing](https://github.com/ProfLeao/pyglenn/blob/main/CONTRIBUTING.md) · [MIT license](https://github.com/ProfLeao/pyglenn/blob/main/LICENSE)
