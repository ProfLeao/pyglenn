# pyglenn examples

Start with [carbon dioxide at 298.15 K](01_basic_usage.ipynb) to see how
pyglenn identifies a species and evaluates its NASA-9 polynomials. Each
notebook runs independently. The [online documentation](https://profleao.github.io/pyglenn/examples.html)
contains the rendered examples.

## Choose a notebook

| Notebook | Calculation |
| --- | --- |
| [01. Species and phases](01_basic_usage.ipynb) | Distinguish CO from Co. Calculate the enthalpy needed to heat CO₂ to 1000 K. Inspect the phase records and transitions of iron. |
| [02. Gaseous fuels](02_fuel_comparison.ipynb) | Compare methane, ethanol and propane from 300 to 2000 K. Plot heat capacity, its temperature derivative, the heat capacity ratio and sensible enthalpy. |
| [03. Gas mixtures](03_mixture_properties.ipynb) | Check equivalent NASA-9 coefficients for dry air, isolate the pressure contribution to entropy and calculate combustion product properties on a mass basis. |
| [04. NASA-9 fitting](04_fitting.ipynb) | Fit oxygen heat capacities in absolute and relative modes. Check the reference values at 298.15 K and continuity at 1000 K. |
| [05. Uncertainty](05_uncertainty_analysis.ipynb) | Compare analytical propagation and Monte Carlo sampling for oxygen with independent errors at 800 K and correlated errors at 1000 K. The coefficient covariance is synthetic and serves only as an example. |
| [06. SQLite catalog](06_database_management.ipynb) | Rebuild the catalog from `thermo.inp`, validate it and compare oxygen properties with the packaged values. |
| [07. Command line](07_cli_usage.ipynb) | Run `build`, `validate` and `query` to obtain a property table for gaseous ethanol. |

For calculations with the packaged catalog, follow notebooks 01 through 03.
For work with polynomial coefficients, continue with 04 and 05. The last
two notebooks each build a temporary database and remove it after use.

## Run locally

From the repository root, create a virtual environment with Python 3.10
or later.

```sh
python -m venv .venv
```

Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or
`source .venv/bin/activate` in Bash. The editable installation makes
the local package available to the kernel. The `examples` extra installs
JupyterLab and Matplotlib.

```sh
python -m pip install -e ".[examples]"
python -m jupyterlab examples/
```

Open a notebook, select the Python kernel from this environment and run
all cells in order.

## Verify the examples and documentation

Run these commands from the repository root with the environment active.

```sh
python -m pip install -e ".[examples,dev,doc]"
python -m pytest
python -m sphinx -E -a -W -b html -D nb_execution_mode=force docs/source docs/build/html
```

Sphinx copies the notebooks from `examples/` before building the site.
Edit the originals here. Forced execution runs every notebook even when
the file contains saved output. Open `docs/build/html/examples.html`
to inspect the index and the seven rendered pages.
