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

# 4. Python API and computational methods

## 4.1 Species and temperature intervals

The following calculation uses the packaged catalog. An exact search
selects gaseous carbon dioxide and excludes names that contain the same
substring. The context manager closes the connection on exit.

```python
from pyglenn import ThermochemicalCalculator

with ThermochemicalCalculator() as calc:
    co2 = calc.get_available_species("CO2", exact_match=True)[0]
    props = calc.calculate_properties(co2.id, 1000.0)
    print(f"Cp = {props.cp:.2f} J/(mol K)")
    print(f"H = {props.h_relative:.1f} J/mol")
    print(f"S = {props.s:.3f} J/(mol K)")
```

Despite its historical name, `h_relative` holds the standard molar
enthalpy on the catalog reference scale. For the energy required to heat
one mole of this gas from 298.15 to 1000 K at constant pressure,
`h_sensible_to` gives the enthalpy increment of 33.400 kJ/mol.
For a temperature sweep, `calculate_properties_range` loads the intervals
once. Setting `strict=True` raises an exception if a temperature falls
outside the available intervals.

The lower-level `ThermoDBQuery` interface exposes `get_species_data`
for inspecting the coefficients and `validate_database` for checking
catalog integrity. Its polynomial evaluators return the dimensionless
quantities in equations (1) through (3).

\Needspace{28\baselineskip}

## 4.2 Fitting heat capacity data

The module functions `fit_nasa9` and `fit_nasa9_multi` estimate heat
capacity coefficients by least squares. The example below samples
oxygen from the catalog. It fits a single interval in relative mode
and two intervals in absolute mode using the same low-temperature data.

```python
import numpy as np
from pyglenn import ThermochemicalCalculator, fit_nasa9, fit_nasa9_multi

with ThermochemicalCalculator() as calc:
    o2 = calc.get_available_species("O2", exact_match=True)[0]
    T = np.linspace(200.0, 2000.0, 91)
    rows = calc.calculate_properties_range(o2.id, T, strict=True)
    cp = np.array([row.cp for row in rows])
    ref = calc.calculate_properties(o2.id, 298.15)

low = T <= 1000.0
relative = fit_nasa9(T[low], cp[low], mode="relative", t_ref=298.15)
absolute = fit_nasa9_multi(
    T, cp, breakpoints=[1000.0], mode="absolute",
    t_ref=298.15, h_ref=ref.h_relative, s_ref=ref.s,
)
```

The two-interval fit constrains $C_p^\circ$ and its first temperature
derivative to agree at 1000 K. The enthalpy and entropy anchors fix the
integration constants in the interval containing 298.15 K. Propagation
to adjacent intervals preserves continuity of both integrals. These
constraints apply to a polynomial join within one phase. Applying them
across a first-order transition would suppress the latent heat.

For compatibility, version 0.6.x still accepts the deprecated aliases
`fit_nasa7` and `fit_nasa7_multi` and calls that omit the fitting mode.

## 4.3 Fixed composition and gas mixing

For mole fractions $x_i$, `mixture_properties` returns weighted
standard-state properties on molar and mass bases. Since equations
(1) through (3) are linear in the coefficients, `mixture_coefficients`
can combine the coefficient vectors exactly on each interval of the
common temperature domain. It retains the component boundaries by default.
If a proposed grid removes a required boundary, strict mode rejects it.
Otherwise the calculator attempts a refit and checks the errors in all
three properties at sampled temperatures. Passing these checks gives
no bound between sample points.

For ideal gases, `ideal_gas_mixture_properties` includes the entropy
of mixing and the effect of total pressure $P$ in pascals. With
$P^\circ=10^5$ Pa, the molar entropy is

$$
S(T,P)=\sum_i x_i S_i^\circ(T)
       -R_{\mathrm{ref}}\sum_{x_i>0}x_i\ln x_i
       -R_{\mathrm{ref}}\ln(P/P^\circ).
\tag{5}
$$

For example, doubling the pressure at fixed temperature and composition
reduces the molar entropy by $R_{\mathrm{ref}}\ln 2$. The molar enthalpy
and heat capacity remain unchanged.

## 4.4 Phase records and transition evidence

The builder derives `phase_detail` from the gas or condensed phase code
and the liquid marker `(L)` in the species name. This classification
describes the source entry. It cannot predict the stable phase at a
specified temperature and pressure.

The calculator exposes source blocks through `phase_records`.
The method `phase_transitions` distinguishes joins within a block from
boundaries between blocks. For documented first-order transitions in
the Glenn dataset at 101325 Pa, the calculator checks that the
compositions match and evaluates both branches at the transition
temperature $T_t$. With differences taken from the lower to the upper
branch, the Gibbs residual is $\Delta H-T_t\Delta S$. It measures
consistency at the documented boundary. The API assigns no universal
acceptance threshold and withholds jumps when evidence is insufficient.

## 4.5 Reference differences and uncertainty

At a specified temperature, `discrepancy` subtracts the Shomate value
from the NASA-9 result. Each correlation supplies its own enthalpy
reference at 298.15 K. The comparison uses the increments from that
temperature. A missing reference or a temperature outside the Shomate
range yields an unavailable result.

At fixed $T$, let $J$ map the nine coefficients of the active interval
to the vector $\mathbf{y}=(C_p^\circ,H^\circ,S^\circ)^\mathsf{T}$.
For a coefficient covariance matrix $\Sigma_a$ supplied through
`CoefficientModel`, linearity gives the exact covariance

$$
\Sigma_{\mathbf{y}}=J\Sigma_a J^\mathsf{T}.
\tag{6}
$$

Calling `uncertainty` with `model=None` requests a documented matrix
from the catalog. The bundled catalog returns `unavailable`. Omitting
`model` invokes the deprecated summary of historical discrepancies.

With a sampling distribution and a seeded `MonteCarloConfig`, the
calculator estimates moments across independent replicates. It divides
the sample standard deviation of the replicate estimates by the square
root of the replicate count to estimate the Monte Carlo standard error.
This error measures sampling precision. Increasing the number of draws
leaves the assumed coefficient covariance unchanged.

# 5. Command-line interface

The following commands use a scratch directory containing a copy of
`thermo.inp`. The output path refers to a new database. The metadata
command also works on older catalogs that lack the metadata table.

```bash
pyglenn build -i thermo.inp -o example.db
pyglenn migrate-metadata -d example.db
pyglenn validate -d example.db
pyglenn query -d example.db -s C2H5OH
```

Check the validation report for `Valid: True`. In version 0.6.0 a failed
validation can still return a zero exit status. The query matches both
gaseous and liquid ethanol and prints properties for the first match.
The heading identifies gaseous ethanol in this example.

The [seven example notebooks](https://profleao.github.io/pyglenn/examples.html)
provide executable calculations for the Python and command-line interfaces.
Notebook 04 compares both fitting modes on identical grids. Notebook 05
uses a synthetic covariance matrix for oxygen at 800 K.

# 6. Verification and validation

## 6.1 Source records and numerical evaluation

We ran `docs/audit/audit_code.py` at revision `dd770ce` of pyglenn 0.6.0
on Windows with Python 3.12.10, NumPy 2.5.1, mpmath 1.4.1 and Cantera 3.2.0.
The `--release` audit traced all 3,795 catalog intervals to the corresponding
lines of the CEA input file. Both temperature bounds, the enthalpy offset
and all nine coefficients matched in every interval. This comparison
used the input records directly, without running the CEA solver.

At each interval midpoint $T_m$, we approximated the derivatives of
$H^\circ$ and $S^\circ$ by central differences with step
$\min(10^{-5}T_m,(T_{\max}-T_{\min})/4)$. The largest absolute
differences from $C_p^\circ$ were 0.00192 J/(mol K) for
$dH^\circ/dT$ and 0.01096 J/(mol K) for $T_m\,dS^\circ/dT$.
Both estimates include numerical error from subtracting nearby values.

We evaluated each interval at its midpoint, both endpoints and the nearest
representable temperature inside each endpoint. This gave 18,975 evaluations
per implementation, with adjacent branches tested separately. One check
summed the powers and their integrals at 60 decimal digits of precision
before conversion to double precision. A second used Cantera's NASA-9
evaluator with the same coefficients and rescaled its output to the Glenn
gas constant. Table 4 measures numerical agreement for fixed input data.

| Evaluator | $C_p^\circ$ | $H^\circ$ | $S^\circ$ |
|:---------------------|------------:|----------:|----------:|
| mpmath | $7.35\times10^{-8}$ | $8.19\times10^{-6}$ | $1.26\times10^{-7}$ |
| Cantera | $3.10\times10^{-8}$ | $8.99\times10^{-6}$ | $9.68\times10^{-10}$ |

: Maximum absolute differences in J/mol for enthalpy and J/(mol K) for heat capacity and entropy.

## 6.2 Comparison with Shomate correlations

The NIST Chemistry WebBook correlations transcribed in
`docs/audit/shomate_reference.json` cover 18 species and 40 temperature
ranges [3]. We sampled 17 equally spaced temperatures in each overlap
with the NASA-9 domain. Each range includes both endpoints. Shared
endpoints therefore enter twice, with the lower fit selected at the
join. Table 5 groups the 680 evaluations by phase and temperature.

For enthalpy, we compared increments from 298.15 K. A relative difference
becomes ill-conditioned as the reference increment approaches zero.
We therefore report absolute differences in J/mol. Each column gives
its own maximum within the group.

| Phase | Temperature (K) | Count | $C_p^\circ$ | $\Delta H^\circ$ | $S^\circ$ |
|:-----------|:--------------------|-----:|--------:|---------:|-------:|
| Gas | $T\le1000$ | 177 | 1.829 | 482 | 0.759 |
| Gas | $1000<T\le3000$ | 159 | 11.770 | 12,058 | 6.597 |
| Gas | $T>3000$ | 140 | 39.808 | 91,184 | 24.168 |
| Condensed | $T\le1000$ | 133 | 15.601 | 431 | 0.514 |
| Condensed | $1000<T\le3000$ | 71 | 7.123 | 2,678 | 1.328 |

: Maximum absolute NASA-9 and Shomate differences. Units follow Table 4.

Methane at 6000 K accounts for all three gas-phase maxima. At that point
the NASA-9 enthalpy increment exceeds the Shomate value by 91.184 kJ/mol.
The two correlations differ even when the NASA-9 evaluators agree to
within the numerical differences in Table 4. The comparison alone cannot
establish the experimental accuracy of either correlation.

An earlier comparison used 381 valid points for seven gases on a 50 K
grid between 300 and 3000 K. For water vapour, the signed mean relative
heat capacity difference was +0.8454%, while the largest absolute relative
difference was 1.9404%. For ammonia the corresponding values were
$-0.6311$% and 1.0708%. These historical values from
`docs/audit/validation_summary.txt` illustrate how a mean can conceal
local deviations. They do not enter Table 5.

## 6.3 Condensed phases

The `--gibbs` audit identified 423 pairs of adjacent condensed records
with matching composition and a shared temperature. For 24 pairs, the
reviewed references documented the phase sequence and transition
temperature. The remaining 399 pairs stayed unclassified. Both sides
of each evaluated transition came from the Glenn coefficients at
101325 Pa. The reference tables supplied evidence for the transition.

Over 692.73 to 3680 K, the median absolute Gibbs residual was
0.001116 J/mol. The largest was 0.276702 J/mol for molybdenum melting
at 2896 K. To account for the scale of the jumps, the pilot used
$M=\max(|\Delta H|,|T_t\Delta S|)$ and the exploratory criterion

$$
|\Delta H-T_t\Delta S|\leq 0.07\,\mathrm{J/mol}+5\times10^{-6}M.
\tag{7}
$$

The constants come from rounding up the 95th percentiles of absolute
residuals for solid transitions and scaled residuals for fusion.
Molybdenum alone exceeded the criterion, with a signed residual of
$-0.276702$ J/mol against a limit of 0.24991 J/mol. We retained this
case in the sample. The same 24 observations informed the criterion
and its assessment, so its performance on other transitions remains open.

## 6.4 Removing a mixture breakpoint

The `--refit` pilot removed the 1000 K boundary for six fixed mixtures
and a pure argon control. Each sampled absolute difference had to stay
within $a+r|y|$, where $y$ denotes the exact mixture property. In molar
SI units, the pairs $(a,r)$ were $(0.01,0.001)$ for heat capacity,
$(10,0.001)$ for enthalpy and $(0.01,0.0001)$ for entropy.

Starting at 300 K, a single interval passed for seven of seven cases up
to 1500 K, five up to 3000 K and only one up to 6000 K. Introducing a
breakpoint at 2000 K restored agreement within the specified tolerances
for all seven cases up to 6000 K. These results concern the sampled
approximation error for the selected compositions.

## 6.5 Propagation of coefficient uncertainty

The release audit used a synthetic normal model for oxygen at 1000 K.
In the order $a_1,\ldots,a_7,b_1,b_2$, the coefficient covariance was
$\Sigma_a=vv^\mathsf{T}+\mathrm{diag}(v_i^2)$ with
$v=(100,1,0.01,10^{-5},10^{-8},10^{-11},10^{-14},10,0.01)^\mathsf{T}$
in the corresponding coefficient units. This correlated model differs
from the independent errors used at 800 K in notebook 05.

Four independent replicates of 25,000 draws each used seed 20261222.
Relative to equation (6), the Monte Carlo standard deviations were
lower by 0.431% for heat capacity, 0.519% for enthalpy and 0.376% for
entropy. The corresponding standard errors of the estimates, divided
by the analytical standard deviations, were 0.233%, 0.251% and 0.201%.
Each mean differed from its analytical value by less than 0.007
propagated standard deviations.

A second run in the same environment reproduced these estimates.
The earlier release report recorded a maximum deviation of 0.49%.
We report the reproduced maximum of 0.519% here. Both runs test
propagation under an assumed covariance model. Estimating the uncertainty
of the original oxygen fit would require covariance data from that fit.

# 7. Conclusion

pyglenn links each set of NASA-9 coefficients to the temperature interval
and source record from which it was read. This link allows a user to
check the selected phase, reproduce the dimensional conversion and
compare the result with a reference correlation where one is available.
A quantitative uncertainty estimate for a new fit requires a model
of its coefficient errors.

---

\Needspace{14\baselineskip}

## References

[1] B. J. McBride, M. J. Zehe, and S. Gordon, "NASA Glenn Coefficients for
Calculating Thermodynamic Properties of Individual Species," NASA/TP-2002-211556,
NASA Glenn Research Center, Cleveland, OH, September 2002.

[2] S. Gordon and B. J. McBride, "Computer Program for Calculation of Complex
Chemical Equilibrium Compositions and Applications," NASA RP-1311, NASA Lewis
Research Center, Cleveland, OH, October 1994.

[3] M. W. Chase, Jr., "NIST-JANAF Thermochemical Tables," 4th ed., J. Phys.
Chem. Ref. Data, Monograph 9, 1998.
