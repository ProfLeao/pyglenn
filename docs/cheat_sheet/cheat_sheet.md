# pyglenn 0.6.2 | Quick reference

Python 3.10+ and NumPy 1.21+  ·  2,035 species  ·  3,795 intervals

## Installation and CLI

From the repository root, install pyglenn and query the bundled catalog.
The CLI searches by substring and uses the first match. Without `-d` it
looks for `thermo.db` in the current directory.

```bash
python -m pip install .
pyglenn query -d src/pyglenn/data/thermo.db -s O2
```

## Species and properties

Use both flags to distinguish cobalt (Co) from carbon monoxide
(CO). Add phase_detail to select a specific phase.

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    co2 = calc.get_available_species(
        'CO2', exact_match=True, case_sensitive=True
    )[0]
    sid = co2.id
    p = calc.calculate_properties(sid, 1000.)
    print(p.cp, p.h_relative, p.s)
    print(calc.h_sensible_to(sid, 1000.))
    print(calc.dcp_dt(sid, 1000.))
    print(calc.gamma(sid, 1000.))
```

Use kelvin for temperature. Cp and S use J/(mol K).
`h_relative` gives standard enthalpy in J/mol. The sensible increment
uses 298.15 K by default. Both endpoints must lie in the species domain.
The derivative uses J/(mol K²). Gamma is the ideal-gas heat capacity ratio.

## Temperature ranges and phases

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    solids = calc.get_available_species(
        phase_detail='solid'
    )
    sid = solids[0].id
    print(calc.phase_records(sid))
    print(calc.phase_transitions(sid))
```

Omit the filter to list all species. Use `calculate_properties_range`
with `strict=True` to raise on an invalid temperature. A shared boundary
alone cannot establish phase equilibrium.

## Fixed composition

```python
from pyglenn import Mixture, ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    n, o = [
        calc.get_available_species(
            name, exact_match=True, case_sensitive=True
        )[0].id for name in ('N2', 'O2')
    ]
    air = Mixture(((n, 0.79), (o, 0.21)))
    air.validate()
    p = calc.mixture_properties(air, 1000.)
    print(p.cp_molar, p.cp_mass)
    print(calc.mixture_coefficients(air).method)
    gas = calc.ideal_gas_mixture_properties(
        air, 1000., pressure=100000.
    )
    print(gas.s_molar)
```

The reference average excludes mixing and pressure terms. The ideal gas
method adds both to entropy. Pressure is in Pa. The default coefficient
partition preserves the original fit boundaries.

## Reference comparisons

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    sid = calc.get_available_species(
        'CH4', exact_match=True, case_sensitive=True
    )[0].id
    d = calc.discrepancy(sid, 1000.)
    print(d.delta_cp, d.reason)
    u = calc.uncertainty(sid, 1000., model=None)
    print(u.status, u.reason)
```

The difference is pyglenn minus Shomate. For enthalpy, each catalog
uses its own 298.15 K reference. No coefficient covariance matrices ship
with this release. Supply a `CoefficientModel` for an external model.

## Seeded normal sampling

Use `MonteCarloConfig(seed=42, max_samples=10000)` with a normal
`CoefficientModel`. Version 0.6.1 uses the principal square root of the
correlation matrix. A seed from 0.6.0 can give different draws with the
same target covariance. Record both the seed and the package version.

## NASA-9 fitting

Use `fit_nasa9` for one interval and `fit_nasa9_multi` for several.
Relative mode sets H and S to zero at the reference temperature.
Absolute mode requires both `h_ref` and `s_ref`. The old `fit_nasa7`
names remain deprecated aliases in 0.6.x.

## Equations and units

The bundled catalog uses `R_GLENN` = 8.314510 J/(mol K). The alias `R`
equals `R_UNIVERSAL` = 8.31446261815324 J/(mol K).

$$
\frac{C_p^\circ}{R}
= \frac{a_1}{T^2} + \frac{a_2}{T} + a_3 + a_4 T + a_5 T^2 + a_6 T^3 + a_7 T^4
$$

$$
\frac{H^\circ}{RT}
= -\frac{a_1}{T^2} + a_2\frac{\ln T}{T} + a_3 + a_4\frac{T}{2}
+ a_5\frac{T^2}{3} + a_6\frac{T^3}{4} + a_7\frac{T^4}{5} + \frac{b_1}{T}
$$

$$
\frac{S^\circ}{R}
= -\frac{a_1}{2T^2} - \frac{a_2}{T} + a_3\ln T + a_4 T
+ a_5\frac{T^2}{2} + a_6\frac{T^3}{3} + a_7\frac{T^4}{4} + b_2
$$

## Error handling

Catch `TemperatureOutOfRangeError` for invalid temperatures and
`CompositionError` for invalid fractions. Both inherit from `ThermoCalcError`.
Check for an empty search result before indexing unfamiliar species.
Invalid pressure, covariance or refit limits can raise `ValueError`.

See the [usage guide](https://profleao.github.io/pyglenn/usage.html) for fitting, migration and
Monte Carlo examples and the [database guide](https://profleao.github.io/pyglenn/database.html)
for source records and phase evidence.
