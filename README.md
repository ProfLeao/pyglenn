# pyglenn thermochemical property calculator

[![CI](https://github.com/ProfLeao/pyglenn/actions/workflows/ci.yml/badge.svg)](https://github.com/ProfLeao/pyglenn/actions/workflows/ci.yml)
[![Docs](https://github.com/ProfLeao/pyglenn/actions/workflows/docs.yml/badge.svg)](https://profleao.github.io/pyglenn)
[![PyPI](https://img.shields.io/pypi/v/pyglenn.svg)](https://pypi.org/project/pyglenn/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25869959.svg)](https://doi.org/10.5281/zenodo.25869959)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

pyglenn evaluates Cp(T), H°(T) and S°(T) from NASA-9 polynomials. The SQLite catalog ships with the package and can be rebuilt from a fixed-width `thermo.inp` file.

Author: Dr. Reginaldo G. Leão Jr., [prof.reginaldo.leao@gmail.com](mailto:prof.reginaldo.leao@gmail.com)

📖 Documentation: [profleao.github.io/pyglenn](https://profleao.github.io/pyglenn)

## Features

- Parse NASA-format `thermo.inp` (FORTRAN Appendix C) → SQLite3 database
- Look up species by name and inspect phase and molecular weight
- Filter condensed species by solid vs liquid (`phase_detail`)
- Calculate Cp(T), H°(T), S°(T) at any valid temperature
- Sensible enthalpy, analytical dCp/dT and Cp/Cv (γ)
- Mixture properties (molar and mass basis) for a fixed composition
- Enthalpy of formation lookup
- Temperature-specific Shomate differences for 18 species and fixed-temperature covariance propagation
- Enthalpy change between two temperatures
- Command-line interface
- 2,035 species, 3,795 temperature intervals

## Repeating a simulation in 0.6.1

The normal sampler now uses the principal square root of the coefficient
correlation matrix. A seed from 0.6.0 can produce different samples in
0.6.1. The target covariance and public API are unchanged. Record the
software versions, coefficient model and full sampling configuration
when reporting results. See the [oxygen example](examples/05_uncertainty_analysis.ipynb).

## Migrating from 0.5.x to 0.6.x

Use `fit_nasa9` or `fit_nasa9_multi` with an explicit mode. Absolute fits need
both enthalpy and entropy anchors. The old names remain aliases in 0.6.x.
For fixed composition, `calc.mixture_coefficients(mixture)` preserves the
required boundaries. Use `calc.ideal_gas_mixture_properties` for gas mixing
entropy and pressure corrections.

Call `calc.discrepancy(sid, T)` for signed differences. Check `status` before
using values. Pass `model=None` to `calc.uncertainty` to query the database
for documented covariance. The release contains no such matrices. Supply
a `CoefficientModel` for external assumptions. Omitting the model returns
the deprecated historical summary. See the [usage guide](docs/source/usage.rst)
for units, Monte Carlo settings and migration examples.

## Installation

### From PyPI (pip)

```bash
pip install pyglenn
```

### From source

```bash
git clone https://github.com/ProfLeao/pyglenn.git
cd pyglenn
pip install .
```

### Conda

```bash
conda install conda-forge::pyglenn
```

## Quick Start

The Python calculator reads the database shipped with the package.

### Python API

```python
from pyglenn import ThermochemicalCalculator

# Open the bundled database
calc = ThermochemicalCalculator()
calc.connect()

# Find O2 (exact match)
species = calc.get_available_species('O2', exact_match=True, case_sensitive=True)
o2 = species[0]

# Calculate properties at 1000 K
props = calc.calculate_properties(o2.id, 1000.0)
print(f"Cp = {props.cp:.2f} J/(mol·K)")
print(f"H° = {props.h_relative:.1f} J/mol")
print(f"S° = {props.s:.3f} J/(mol·K)")

calc.close()
```

By default, even an exact search for `Co` returns both carbon monoxide
(`CO`) and cobalt (`Co`). In pyglenn 0.6.2 and later, use both flags
and specify the phase when you need one record. Unpacking the result
raises `ValueError` if the search finds zero or multiple records.

```python
with ThermochemicalCalculator() as calc:
    (cobalt,) = calc.get_available_species(
        'Co', exact_match=True, case_sensitive=True, phase_detail='gas'
    )
    print(cobalt.name, cobalt.molecular_weight)  # Co 58.9332
```

The context manager closes the database after each calculation.

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    species = calc.get_available_species('CH4', exact_match=True, case_sensitive=True)
    props = calc.calculate_properties(species[0].id, 500.0)
    print(f"Cp = {props.cp:.2f} J/(mol·K)")
```

### Mixtures

Compute mixture properties (e.g. dry air) from mole fractions, on both the
molar and mass basis:

```python
from pyglenn import Mixture, ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    n2 = calc.get_available_species('N2', exact_match=True, case_sensitive=True)[0]
    o2 = calc.get_available_species('O2', exact_match=True, case_sensitive=True)[0]

    air = Mixture(((n2.id, 0.79), (o2.id, 0.21)))  # mole fractions
    mix = calc.mixture_properties(air, 1000.0)

print(f"mean molar mass = {mix.molar_mass * 1000.0:.3f} g/mol")
print(f"cp_mass         = {mix.cp_mass:.2f} J/(kg·K)")
```

### CLI

From the repository root, pass the database path explicitly.

```bash
pyglenn query -d src/pyglenn/data/thermo.db -s O2
```

The command searches by substring and displays properties for the first
match. For a specific species, use the exact Python lookup above.
Without `-d` the CLI looks for `thermo.db` in the current directory. A
connection failure can print an error with a zero exit status.

### Rebuilding the database

To create a separate database from the source checkout, choose a fresh path.

```bash
pyglenn build -i src/pyglenn/data/thermo.inp -o my.db
pyglenn validate -d my.db
```

The release process also loads the Shomate ranges and historical summaries.
See [the release checklist](RELEASE_CHECKLIST.md) for both steps.

## Database Structure

| Table | Description |
|---|---|
| `species` | Chemical species (name, formula, phase, MW, ΔH°f) |
| `temperature_intervals` | Valid T ranges per species |
| `coefficients` | NASA-9 polynomial coefficients (a1–a7, b1, b2) |
| `file_metadata` | Global file metadata |
| `metadata` | Dataset metadata, including its reference gas constant |
| `phase_records` and `phase_intervals` | Original source blocks and their interval mappings |
| `phase_transitions` | Candidates and documented transition evidence |
| `coefficient_covariances` | Optional joint models by source and interval |
| `shomate_v1` | Shomate reference intervals |
| `species_uncertainty` | Deprecated aggregate comparison statistics |

## Gas Constants

`R_UNIVERSAL = 8.31446261815324 J/(mol·K)` is the universal CODATA value and
remains available through the compatibility alias `R`. NASA Glenn/CEA
polynomials in newly built databases declare their fitted reference constant as
`R_GLENN = 8.314510 J/(mol·K)` in SQLite metadata. The calculator reads that
value on connection. Writable legacy databases can acquire metadata on
connection. Missing or unusable metadata triggers the `R_UNIVERSAL` fallback.

## Citing

Cite the [paper on Zenodo](https://doi.org/10.5281/zenodo.25869959) for
[pyglenn v0.6.1](https://github.com/ProfLeao/pyglenn/tree/v0.6.1).
The DOI identifies the deposited PDF. Report the software version you
ran and the source of any custom database. For an unreleased checkout,
include the Git commit.

[Download BibTeX](docs/paper_zenodo/citing-zenodo.bib) · [Citation metadata](CITATION.cff) · [Read the paper](docs/paper_zenodo/paper.pdf)

```bibtex
@software{goncalves_leao_junior_2027_25869959,
  author    = {Gonçalves Leão Junior, Reginaldo},
  title     = {{pyglenn}: A Python Toolkit for Thermochemical
               Properties Calculation from {NASA} Polynomials},
  version   = {0.6.1},
  year      = {2027},
  month     = jan,
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25869959},
  url       = {https://doi.org/10.5281/zenodo.25869959}
}
```

The [Zenodo collection](https://doi.org/10.5281/zenodo.21324585) lists
all archived editions of the paper.

## Requirements

- Python ≥ 3.10 (tested on 3.10 through 3.14)
- NumPy ≥ 1.21
- SQLite3 (stdlib)

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the
development setup, checks, and release process.

## License

MIT license. See [LICENSE](LICENSE).
