.. _validation:

===================================================
Thermochemical verification and catalog comparisons
===================================================

The release audit checks the numerical evaluation of NASA-9 polynomials
and compares the results with NIST Shomate data. The catalogs may share
underlying measurements. Differences depend on both the species and the
temperature.

Species identification in 0.6.2
================================

The regression test reads each catalog record and searches again using
its full name, capitalization and phase. Each search must return exactly
one record with the original ID. Run
``python -m pytest tests/test_species_lookup.py`` from the repository root.

.. list-table:: Bundled catalog lookup results
   :header-rows: 1

   * - Phase
     - Records checked
     - Incorrect or ambiguous results
   * - Gas
     - 1,266
     - 0
   * - Liquid
     - 296
     - 0
   * - Solid
     - 473
     - 0
   * - Total
     - 2,035
     - 0

Five gas-phase pairs share a name when case is ignored. They are
CO and Co, CO+ and Co+, CS and Cs, CS2 and Cs2, and SN and Sn.
The NIST comparisons require one case-sensitive name match in the
reference phase (gas or condensed). For example, the CO comparison
uses carbon monoxide even when the catalog also contains cobalt.
An absent or ambiguous record stops the audit.

Release verification for 0.6.0
==============================

Run ``python docs/audit/audit_code.py --release`` with Cantera 3.2.0
and mpmath 1.4.1. Values below use molar SI units in Cp, H, S order.

1. Central differences of H and S at each interval midpoint, with step
   min(T/100000, width/4), gave maximum absolute differences from Cp of
   0.00192 and 0.01096 J/(mol K) for dH/dT and T dS/dT. These observations
   include subtraction error. Adjacent fits were evaluated independently
   at each endpoint and its inner floating-point neighbor. Physical
   transition jumps are treated separately in the Gibbs audit below.
2. All 3795 coefficient vectors, bounds and enthalpy offsets matched
   fixed-width fields at their original CEA input lines. This is a file
   comparison. The CEA solver was not run. At five temperatures per
   interval (limits, inner neighbors and midpoint), maximum absolute
   differences from a 60-digit power sum were 7.35e-8, 8.19e-6 and 1.27e-7.
   Cantera NASA-9 with identical coefficients and normalized gas constant
   gave 3.10e-8, 9.00e-6 and 9.68e-10. Agreement tests evaluation only.
3. The following sampled absolute maxima compare 18 species with the
   WebBook transcription in ``docs/audit/shomate_reference.json``.
   Each of 40 intersected ranges contributes 17 points including endpoints.
   Shared endpoints count twice using the lower fit. H uses increments
   since 298.15 K. Results are descriptive and include model differences.

.. list-table::
   :header-rows: 1

   * - Phase and T (K)
     - Samples
     - Cp
     - H
     - S
   * - Gas through 1000
     - 177
     - 1.829
     - 482
     - 0.759
   * - Gas above 1000 through 3000
     - 159
     - 11.770
     - 12058
     - 6.597
   * - Gas above 3000
     - 140
     - 39.808
     - 91184
     - 24.168
   * - Condensed through 1000
     - 133
     - 15.601
     - 431
     - 0.514
   * - Condensed above 1000 through 3000
     - 71
     - 7.123
     - 2678
     - 1.328

Methane at 6000 K gives the largest gas differences. Both ranges agree
with the transcription of the `WebBook methane table`_.
The 3000 K split is descriptive. It imposes no package limit.

.. _WebBook methane table: https://webbook.nist.gov/cgi/cbook.cgi?ID=C74828&Mask=1&Units=SI

Seeded normal sampling in 0.6.1
================================

The original report for O2 at 1000 K quoted a 0.49% bound for the
relative differences between sampled and analytical standard deviations.
Repeating the original algorithm on Windows with NumPy 2.5.1 gave a
maximum of 0.519%. The correlation matrix has an eightfold eigenvalue.
Different orthonormal bases for that eigenspace can give different samples
from the same random numbers. The original numerical environment was
not recorded in enough detail to attribute the historical difference.

The 0.6.1 normal sampler uses the principal square root of the
correlation matrix before restoring the coefficient scales. With seed
20261222 and four replicates of 25,000 draws, the relative differences
in Cp, H and S order were −0.012026%, +0.097174% and +0.319404%.
The corresponding Monte Carlo standard errors divided by the analytical
standard deviations were 0.122%, 0.207% and 0.214%.
The release audit reports both quantities as fractions in
``mc_std_relative`` and ``mc_std_se_relative``. This synthetic example tests
propagation. It supplies no experimental uncertainty for oxygen.

Seven-gas comparison method
=============================

The NIST reference uses the Shomate equation.

.. math::

   C_p^\circ(T) &= A + B\,t + C\,t^2 + D\,t^3 + E\,t^{-2} \\[4pt]
   H^\circ(T) - H^\circ(298.15) &=
   A\,t + B\,\frac{t^2}{2} + C\,\frac{t^3}{3} + D\,\frac{t^4}{4}
   - E\,t^{-1} + F - H \\[4pt]
   S^\circ(T) &=
   A\ln t + B\,t + C\,\frac{t^2}{2} + D\,\frac{t^3}{3}
   - E\,\frac{t^{-2}}{2} + G

where :math:`t = T / 1000` and the coefficients *A*–*H* were extracted
directly from the `NIST Chemistry WebBook (SRD 69)`_.

The Shomate enthalpy expression gives kJ/mol. The script converts it to
J/mol before subtraction. Cp and S use J/(mol K). The coefficient H in
the expression belongs to Shomate. For pyglenn the script subtracts
its own enthalpy at 298.15 K using the NASA-9 polynomials stored
in the bundled SQLite database (``thermo.db``).

The grid runs from 300 to 3000 K in 50 K steps. Only points inside
the Shomate domain are included.

Signed and relative differences are defined by

.. math::

   \Delta X &= X_{\text{pyglenn}} - X_{\text{NIST}} \\[4pt]
   \varepsilon_{\text{rel}}(\%) &=
   \frac{X_{\text{pyglenn}} - X_{\text{NIST}}}{|X_{\text{NIST}}|}
   \times 100


Validated Species
=================

.. list-table::
   :header-rows: 1
   :align: left

   * - Code
     - Name
     - Formula
   * - CO₂
     - Carbon dioxide
     - CO\ :sub:`2`
   * - N₂
     - Nitrogen
     - N\ :sub:`2`
   * - CO
     - Carbon monoxide
     - CO
   * - H₂O
     - Water (vapour)
     - H\ :sub:`2`\ O
   * - O₂
     - Oxygen
     - O\ :sub:`2`
   * - NH₃
     - Ammonia
     - NH\ :sub:`3`
   * - SO₂
     - Sulfur dioxide
     - SO\ :sub:`2`

Seven-gas plots
===============

The upper panels show both catalogs. The lower panels give relative
differences in percent and signed differences in the indicated units.

.. figure:: audit/validation_01_Cp.png
   :alt: Molar heat capacities and their differences over the shared temperature range

   Molar heat capacity at constant pressure.

.. figure:: audit/validation_02_Enthalpy.png
   :alt: Sensible enthalpy relative to 298.15 K for seven gases

   Enthalpy increments use each catalog's own reference at 298.15 K.

.. figure:: audit/validation_03_Entropy.png
   :alt: Standard molar entropy and differences for seven gases

   Entropy retains its standard-state reference.

.. figure:: audit/validation_errors.png
   :alt: Relative differences for heat capacity, sensible enthalpy and entropy

   Relative differences for the three properties on the common grid.

Statistics for the seven gases
===============================

The summary below is generated from the same calculations as the plots.
Each gas contributes 55 points except water vapor, whose Shomate range
starts at 500 K. Its 51 points bring the total to 381.

.. literalinclude:: audit/validation_summary.txt
   :language: text

Interpretation
==============

Each model supplies its own enthalpy reference. For ammonia at 300 K,
pyglenn gives 65.96 J/mol above its value at 298.15 K. Shomate gives
64.71 J/mol. The difference of about 1.25 J/mol corresponds to 1.93%.
A small denominator magnifies a given difference near the reference
temperature. Inspect the signed difference in physical units alongside
relative statistics. Comparing RMS values across species also requires
attention to the different lower temperature limit for water.

Reproduction
============

Run ``python docs/audit/audit_code.py`` from the checkout with pyglenn
and Matplotlib installed. Keep the reference JSON beside the script.
The command regenerates the four plots, CSV and summary in ``docs/audit``.
The CSV columns ending in ``_abs_err`` retain signed differences in the
original units for compatibility. Enthalpy is in J/mol in the CSV and
kJ/mol in the figures.

* :download:`Seven-gas data <audit/pyglenn_vs_nist.csv>`
* :download:`Statistics <audit/validation_summary.txt>`
* :download:`Python script <audit/audit_code.py>`
* :download:`Shomate coefficients <audit/shomate_reference.json>`

Condensed-phase Gibbs audit (0.6.0 pilot)
=========================================

Run ``python docs/audit/audit_code.py --gibbs`` from the checkout with
the local package on the Python path. The script rebuilds an isolated
database and emits JSON with the source, conditions, jumps and signed
residual for each evaluated pair. It leaves the distributed database and
the historical cross-validation files unchanged.

Of 423 adjacent condensed record pairs sharing composition and a temperature
endpoint, 24 had a matching phase sequence and temperature in the reviewed
references. The other 399 remain unclassified. They are excluded from this
pilot, including the lambda boundary of Cr(cr) at 311.5 K. A shared
temperature alone does not demonstrate coexistence. Both branches use
NASA condensed standard conditions (101325 Pa). The JANAF tables identify
transitions. They do not supply either branch of the calculated residual.

.. math::

   r = \Delta H - T \Delta S, \qquad
   M = \max(|\Delta H|, |T \Delta S|).

Absolute residuals in J/mol, 692.73 to 3680 K:

.. list-table::
   :header-rows: 1

   * - Group
     - Count
     - Median
     - P95
     - Maximum
   * - Solid to solid
     - 9
     - 0.000345
     - 0.064572
     - 0.066249
   * - Fusion
     - 15
     - 0.001737
     - 0.143895
     - 0.276702
   * - Combined
     - 24
     - 0.001116
     - 0.083869
     - 0.276702

The solid transition scales range from 452 to 4017 J/mol and fusion
scales from 7300 to 66944 J/mol. For an exploratory hybrid limit, round
the solid absolute P95 and fusion relative P95 (4.031e-6) upwards to
one significant digit. This yields :math:`|r| \le 0.07 + 5\times10^{-6} M`
with energies in J/mol. Only Mo(cr) to Mo(L) at 2896 K exceeds this
candidate limit. Keep it in the sample. The largest absolute difference
against a separate 60-digit evaluation of the same coefficients was
1.68e-7 J/mol. The observed spread cannot be attributed to evaluation
roundoff alone. This small, selected sample is not independent validation
of the limit. No automatic threshold or coefficient changes are applied.

Evidence: `NASA/TP-2002-211556, standard states and Appendix C (TiN)
<https://ntrs.nasa.gov/citations/20020085330>`_ and the
`NIST-JANAF tables <https://janaf.nist.gov/>`_ identified per event
in the JSON output. The catalogue in the builder is keyed to the
LF-normalized input digest and is not exhaustive.

Fixed-composition refit pilot
==============================

Run ``python docs/audit/audit_code.py --refit`` with the source package
on the Python path. The pilot covers two nitrogen/oxygen ratios, dry air,
syngas, wet combustion products, methane/oxygen and a pure argon control.
Each input loses the 1000 K boundary. Three requests use one interval
starting at 300 K. A fourth uses a new boundary at 2000 K.

The default limits are additive absolute and relative terms:

.. list-table::
   :header-rows: 1

   * - Property
     - Absolute
     - Relative
   * - Cp
     - 0.01 J/(mol K)
     - 0.001
   * - H
     - 10 J/mol
     - 0.001
   * - S
     - 0.01 J/(mol K)
     - 0.0001

The pilot accepted 7/7 up to 1500 K, 5/7 up to 3000 K, 1/7 up to 6000 K
and 7/7 with the 2000 K split up to 6000 K. A second uniform check with
1001 points per smooth piece agreed on all 28 classifications. These are
approximation budgets for the selected cases, not experimental uncertainty
or an accuracy guarantee for every application.

An additional check used equal mole fractions for every unordered pair
of O2, N2, H2, H2O, CO, CO2, Ar, CH4, NH3, NO, NO2 and C2H6, excluding
the H2/CO pair already in the pilot. Of these 65 mixtures, the numbers
accepted for the same four grids were 65, 41, 3 and 62 respectively.
The exact default partition avoids these approximations altogether.

Fitting uses 64 interior midpoints per common subinterval. Verification
uses 33 Chebyshev-Lobatto nodes on each piece, both limits of each join,
adjacent floating-point values and numerical roots of the derivative
polynomials for the signed errors. Bisect near sign changes and local
peaks of normalized error above 1e-6, for up to eight rounds. Stop when
no eligible segment exceeds one millionth of its piece width or no new
point is available. Report sampled maxima and unweighted RMSE on this grid.
Near zero, where the absolute tolerance dominates, report absolute error
separately and omit these points from relative maxima. For a zero relative
tolerance, use the absolute tolerance as the near-zero scale.

References
==========

.. _NIST Chemistry WebBook (SRD 69): https://webbook.nist.gov/chemistry/

* Chase, M. W. (1998). *NIST‑JANAF Thermochemical Tables*,
  4th ed.  Journal of Physical and Chemical Reference Data,
  Monograph 9.
* `NIST Chemistry WebBook, SRD 69 <https://webbook.nist.gov/chemistry/>`_
  (Shomate coefficients).
