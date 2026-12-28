# Calculating the properties of a nitrogen–oxygen mixture

The four examples reproduce the calculation in the [paper](paper.en-C.md) in a single Python session with `ThermochemicalCalculator` and `Mixture` already imported from `pyglenn` 0.6.0.

One use of `ThermochemicalCalculator` is to evaluate the properties of nitrogen at 1,000 K, the boundary between two temperature intervals.

```python
calc = ThermochemicalCalculator()
calc.connect()
n2, = calc.get_available_species("N2", exact_match=True)
gas = calc.calculate_properties(n2.id, 1000)
```

The attributes `gas.cp` and `gas.s` give molar heat capacity and entropy in J/(mol K), while `gas.h_relative` gives molar enthalpy in J/mol under the NASA-9 convention. The selected interval, from 200 to 1,000 K, appears in `gas.temp_interval`.

To reproduce the pilot study calculation at the same temperature, we use `Mixture` to associate each species with its mole fraction.

```python
o2, = calc.get_available_species("O2", exact_match=True)
mixture = Mixture(((n2.id, 0.79), (o2.id, 0.21)))
props = calc.mixture_properties(mixture, 1000)
```

The molar heat capacity of the mixture, `props.cp_molar`, is 33.1555 J/(mol K). The attributes `props.h_molar` and `props.s_molar` give molar enthalpy and entropy in the same units as for pure nitrogen. In this calculation, entropy excludes the mixing and pressure corrections.

To fit a single NASA-9 polynomial to the mixture between 300 and 1,500 K, we pass only the endpoints of the range to `breakpoints`.

```python
fit = calc.mixture_coefficients(mixture, breakpoints=[300, 1500])
calc.close()
```

The value `refit` in `fit.method` indicates that removing the boundary at 1,000 K required a new fit, whose nine coefficients are in `fit.coefficients[0]`.

To assess the effect of this simplification on heat capacity, we can inspect the errors calculated on the verification grid.

```python
max_error = fit.max_absolute_error["cp"]
rmse = fit.rmse["cp"]
```

The attribute `max_absolute_error` gives the largest absolute error observed, and `rmse` gives the root mean square error. For heat capacity, the values are 0.0121 and 0.0020 J/(mol K), respectively. The keys `h` and `s` give the corresponding measures for enthalpy and entropy.
