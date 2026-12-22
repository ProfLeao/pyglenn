.. _validation:

============================================
Cross-Validation — pyglenn × NIST‑JANAF
============================================

This page documents the thermodynamic audit of **pyglenn**, comparing
the :math:`C_p(T)`, :math:`H^\circ(T)`, and :math:`S^\circ(T)`
properties computed by the library against the **NIST‑JANAF**
reference values (Chase, 1998).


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

For O2 at 1000 K, a synthetic correlated normal model with four independent
replicates of 25000 draws (seed 20261222) gave standard deviations within
0.49 percent of analytical values. Mean errors were below 0.007 propagated
standard deviations. This checks the algorithm only.

Earlier seven-gas methodology
=============================

**Reference:** NIST reference properties are computed via the Shomate
equation:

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

**pyglenn:** Properties are calculated from NASA‑9 polynomials stored
in the bundled SQLite database (``thermo.db``).

**Domain:** 300–3000 K, 55 equally spaced points.

**Error metrics:**

.. math::

   \varepsilon_{\text{abs}} &= X_{\text{pyglenn}} - X_{\text{NIST}} \\[4pt]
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

Graphical Results
=================

Cp(T) — Heat Capacity
---------------------

.. figure:: audit/validation_01_Cp.png
   :alt: Cp(T) — pyglenn vs NIST-JANAF
   :align: center
   :figwidth: 95%

   Comparison of :math:`C_p(T)` for the 7 species.
   Top panels: overlaid absolute values.
   Bottom panel: relative error (%).


ΔH°(298→T) — Enthalpy Change
-----------------------------

.. figure:: audit/validation_02_Enthalpy.png
   :alt: ΔH° — pyglenn vs NIST-JANAF
   :align: center
   :figwidth: 95%

   Comparison of :math:`\Delta H^\circ(298.15 \rightarrow T)`
   for the 7 species.  The large relative error near 298 K is a
   mathematical artefact — the denominator :math:`\Delta H
   \rightarrow 0`.


S°(T) — Absolute Entropy
-------------------------

.. figure:: audit/validation_03_Entropy.png
   :alt: S°(T) — pyglenn vs NIST-JANAF
   :align: center
   :figwidth: 95%

   Comparison of :math:`S^\circ(T)` for the 7 species.
   Top panels: overlaid absolute values.
   Bottom panel: relative error (%).


Consolidated Error Panel
------------------------

.. figure:: audit/validation_errors.png
   :alt: Relative errors — Cp, ΔH, S°
   :align: center
   :figwidth: 95%

   Relative error (%) for :math:`C_p`, :math:`\Delta H`, and
   :math:`S` across all 7 species in a single 3‑column panel.


Statistical Summary
===================

.. list-table::
   :header-rows: 1
   :align: left
   :widths: 12 12 18 22 14

   * - Species
     - Property
     - Mean error (%)
     - Max abs. error (%)
     - RMSE (%)
   * - CO
     - Cp
     - +0.024
     - 0.198
     - 0.067
   * - CO
     - ΔH
     - −0.381
     - 18.727
     - 2.527
   * - CO
     - S°
     - +0.001
     - 0.005
     - 0.002
   * - CO\ :sub:`2`
     - Cp
     - −0.025
     - 0.117
     - 0.043
   * - CO\ :sub:`2`
     - ΔH
     - +0.541
     - 26.681
     - 3.600
   * - CO\ :sub:`2`
     - S°
     - −0.002
     - 0.005
     - 0.003
   * - H\ :sub:`2`\ O
     - Cp
     - +0.845
     - 1.940
     - 1.094
   * - H\ :sub:`2`\ O
     - ΔH
     - +0.310
     - 0.879
     - 0.423
   * - H\ :sub:`2`\ O
     - S°
     - +0.053
     - 0.171
     - 0.077
   * - NH\ :sub:`3`
     - Cp
     - −0.632
     - 1.071
     - 0.716
   * - NH\ :sub:`3`
     - ΔH
     - −1.757
     - 62.475
     - 8.452
   * - NH\ :sub:`3`
     - S°
     - −0.117
     - 0.220
     - 0.141
   * - SO\ :sub:`2`
     - Cp
     - −0.464
     - 0.620
     - 0.490
   * - SO\ :sub:`2`
     - ΔH
     - +0.677
     - 48.323
     - 6.527
   * - SO\ :sub:`2`
     - S°
     - −0.068
     - 0.121
     - 0.077

.. note::

   The large maximum errors in :math:`\Delta H` for CO, CO₂, NH₃,
   and SO₂ occur exclusively near 298.15 K, where
   :math:`\Delta H^\circ(298.15 \rightarrow T) \rightarrow 0` and
   the relative error diverges mathematically.  **RMSE** and **mean
   error** are more representative metrics of overall quality.


Interpretation
==============

* **Cp and S° — Excellent agreement.** For all 7 species, the mean
  relative error in :math:`C_p` and :math:`S^\circ` is below 1%,
  with RMSE typically under 0.5%.  This confirms that NASA‑9
  polynomials produce results virtually identical to the Shomate
  equation for these properties.

* **ΔH — Numerical artefact near 298 K.** The relative error in
  :math:`\Delta H` spikes near the reference temperature because the
  denominator approaches zero.  Excluding points below ~400 K, the
  mean error stays within ±2% for all species.

* **H₂O — Best overall case.** Water shows the lowest and most
  balanced errors across all three properties, with RMSE < 1.1%
  for each.

* **NH₃ — Worst case.** Ammonia exhibits the highest RMSE in ΔH
  (8.45%), still dominated by the low‑temperature artefact.
  Cp and S° remain below 1% RMSE.


Full Dataset
============

The CSV file with all 385 validation points (7 species × 55
temperatures) is available for download:

:download:`⬇ pyglenn_vs_nist.csv <audit/pyglenn_vs_nist.csv>`

The audit source code and plain‑text summary can also be found in
the repository:

* :download:`📄 validation_summary.txt <audit/validation_summary.txt>`
* :download:`🐍 audit_code.py <audit/audit_code.py>`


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
  — Shomate coefficients.
