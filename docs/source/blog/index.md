# Blog

(pyglenn-0.6.2)=
## Selecting cobalt in pyglenn 0.6.2

An exact search for `Co` in the gas phase returns two records by default.
Carbon monoxide comes first. Taking the first record assigns its molecular
weight of 28.0101 to cobalt, whose molecular weight is 58.9332.

[Issue #11](https://github.com/ProfLeao/pyglenn/issues/11) documents the
same ambiguity for `CO+` and `Co+`, `CS` and `Cs`, `CS2` and `Cs2`, and
`SN` and `Sn`. In 0.6.2, pass `case_sensitive=True` with `exact_match=True`
and the phase. The [usage guide](../usage.rst) shows how to require a
single result. The regression test checks the ID of every record in
the bundled catalog.

(pyglenn-0.6.1)=
## pyglenn 0.6.1 and reproducible Monte Carlo sampling

At 1000 K, the oxygen example in the release audit uses nine correlated
coefficient errors. Eight eigenvalues of the correlation matrix coincide.
Numerical libraries can choose different orthonormal bases for this
eigenspace. With the same 100,000 normal vectors, changing the OpenBLAS
factor changed the largest relative deviation from 0.519% to 0.435%
in a controlled test of the 0.6.0 algorithm.

Version 0.6.1 uses the principal square root of the correlation matrix.
The following results use seed 20261222 and four independent replicates
of 25,000 draws. Both columns use the analytical standard deviation of
the corresponding property as the denominator.

| Property | Signed deviation of estimated standard deviation | Monte Carlo standard error |
| --- | ---: | ---: |
| Cp | −0.012026% | 0.122% |
| H | +0.097174% | 0.207% |
| S | +0.319404% | 0.214% |

The signed deviations agreed to the displayed precision across two
OpenBLAS kernels on Windows and four NumPy versions on Ubuntu. The
smaller maximum in this run does not establish a general reduction in
sampling error. The covariance is synthetic.

If you repeat a 0.6.0 calculation, expect the same analytical covariance
but allow for a different sample. The [uncertainty notebook](../examples/05_uncertainty_analysis.ipynb)
reproduces the comparison. The [usage guide](../usage.rst) explains how
to record the simulation settings.

(pyglenn-0.6.0)=
## pyglenn 0.6.0 and temperature-specific comparisons

At 1000 K the methane heat capacity from pyglenn exceeds the Shomate
value by about 1.88 J/(mol K). The same comparison at 6000 K gives
39.81 J/(mol K). The new `discrepancy` method reports the signed
difference at the requested temperature, together with its source.

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    sid = calc.get_available_species('CH4', exact_match=True)[0].id
    for temperature in (1000.0, 6000.0):
        d = calc.discrepancy(sid, temperature)
        print(temperature, d.delta_cp if d.status == 'available' else d.reason)
    print(calc.uncertainty(sid, 1000.0, model=None).reason)
```

The last line checks for a coefficient covariance model. The distributed
database contains no documented matrices. The [usage guide](../usage.rst)
shows how to supply a model for fixed-temperature propagation.

(pyglenn-0.5.0)=
## pyglenn 0.5.0 comparison statistics and physical states

### Interpretation updated for 0.6.0

The earlier comparison sampled 18 species at 16 temperatures each.
The bars show the mean signed relative difference in molar heat capacity
over each species' sampled range. Opposite signs can cancel in this mean.

![Mean relative Cp difference for 18 species](../_static/blog/en/cp_bias_by_species.png)

For methane, both catalogs provide polynomial intervals up to 6000 K.
The growing difference above 1500 K illustrates the sensitivity to the
choice of catalog. The equilibrium abundance of methane at a particular
temperature would require a separate calculation.

![Methane heat capacity from NASA-9 and Shomate](../_static/blog/en/ch4_cp_comparison.png)

The remaining 2017 species lie outside this sample. The legacy table
assigns them a pooled gas or condensed-phase value. Its `2sigma` suffix
denotes twice an RMS discrepancy. No confidence level follows from that
number. The [database guide](../database.rst) describes the fields.

### Filtering by physical state

The catalog contains 1266 gases, 473 solids and 296 liquids.
The `phase_detail` field distinguishes the two condensed states.

![Species counts by physical state](../_static/blog/en/phase_detail_counts.png)

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    solids = calc.get_available_species(phase_detail='solid')
    print(len(solids))
```
