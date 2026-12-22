# Blog

(pyglenn-0.6.0)=
## pyglenn 0.6.0 candidate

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
