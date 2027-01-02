=====
Usage
=====

Command-Line Interface
=======================

From the repository root, specify the database path for the CLI.

.. code-block:: bash

   pyglenn query -d src/pyglenn/data/thermo.db -s O2

Without ``-d`` the command looks for ``thermo.db`` in the current
directory. It prints properties for the first substring match. Check the
species name and the connection message, since a failed connection can
still return exit status zero. The CLI ignores case, so a query for
``Co`` can display properties for ``CO``. Use the Python API when
capitalization determines the species.

Building a separate database
============================

The calculator can read the bundled database directly. To inspect a new
build, use a temporary destination. This example requires a source checkout.

.. code-block:: python

   from pathlib import Path
   from tempfile import TemporaryDirectory
   from pyglenn import ThermoDBBuilder

   with TemporaryDirectory() as folder:
       dest = Path(folder) / 'thermo.db'
       builder = ThermoDBBuilder('src/pyglenn/data/thermo.inp', str(dest))
       builder.connect()
       try:
           builder.create_tables()
           builder.parse_and_load(merge_duplicates=True)
       finally:
           builder.close()

Use a fresh output path when replacing a dataset. Both the command
``pyglenn build`` and the release rebuild script merge non-overlapping
intervals for repeated species names. The Python builder keeps its legacy
default of ``merge_duplicates=False``. Reimporting identical input does
not duplicate intervals or reset the species count.

A malformed record aborts the load and rolls back data and metadata.
The CLI exits with an error. A newly initialized schema may remain empty.
Valid reference-only reactants without polynomial intervals are skipped.
The build command leaves Shomate ranges and historical summaries to the
separate population step.

Selecting a species by name
===========================

By default, an exact search for ``Co`` matches both ``CO`` (carbon monoxide)
and ``Co`` (cobalt). Both are gases in the catalog. Selecting the first
result can give you a molecular weight of 28.0101 instead of 58.9332.

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       (cobalt,) = calc.get_available_species(
           'Co', exact_match=True, case_sensitive=True, phase_detail='gas'
       )
       assert cobalt.name == 'Co'

In 0.6.2 and later, the two flags control separate aspects of the search.
Both default to ``False``.

.. list-table:: Searching for ``Co`` in the gas phase
   :header-rows: 1
   :widths: 20 24 56

   * - ``exact_match``
     - ``case_sensitive``
     - Matches
   * - False
     - False
     - Name or formula contains the text in any case, including CO and Co.
   * - False
     - True
     - Name or formula contains literal Co, as in Co and Co+.
   * - True
     - False
     - Full name matches CO or Co.
   * - True
     - True
     - Full name matches Co only.

A nonempty search returns up to 20 records, with full name matches
first. An unmatched query returns an empty list. Unpacking a single
record as above raises ``ValueError`` if the result count differs from one.
Omit the search text to list all records in the selected phase.

Using the Calculator
====================

The Python calculator selects the bundled database when called without a path.

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       species = calc.get_available_species('CH4', exact_match=True, case_sensitive=True)
       result = calc.calculate_properties(species[0].id, 500.0)
       print(f"Cp  = {result.cp:.3f} J/(mol·K)")
       print(f"H°  = {result.h_relative:.3f} J/mol")
       print(f"S°  = {result.s:.3f} J/(mol·K)")

Pass a path to an existing database as the first argument to
``ThermochemicalCalculator`` to use a custom catalog.

Enthalpy conventions
====================

The historical field ``h_relative`` holds :math:`H^\circ(T)` in J/mol.
For records covering 298.15 K, the NASA-9 reference convention gives
:math:`H^\circ(298.15\,\mathrm{K})=\Delta H_f^\circ(298.15\,\mathrm{K})`
within fit precision. For sensible heating within one phase, subtract
the value at the reference temperature. Both endpoints must lie in
the species domain.

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('CH4', exact_match=True, case_sensitive=True)[0].id

       h_total    = calc.calculate_properties(sid, 1000.0).h_relative
       h_sensible = calc.h_sensible_to(sid, 1000.0)          # H(1000) − H(298.15)
       h_formation = calc.calculate_formation_enthalpy(sid)  # ΔH°f(298.15)

       # h_total = h_formation + h_sensible

The two temperatures may lie in different intervals. A physical phase
transition can introduce jumps in enthalpy and entropy.

Analytical Derivatives
======================

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('O2', exact_match=True, case_sensitive=True)[0].id

       dcp_dt = calc.dcp_dt(sid, 1000.0)   # dCp/dT in J/(mol·K²)
       gamma  = calc.gamma(sid, 1000.0)    # Cp/Cv (ideal gas)

Reference differences and fixed-temperature uncertainty
========================================================

.. code-block:: python

   import numpy as np
   from pyglenn import CoefficientModel, MonteCarloConfig, ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('CH4', exact_match=True, case_sensitive=True)[0].id
       d = calc.discrepancy(sid, 1000.0)
       print(d.delta_cp if d.status == 'available' else d.reason)
       print(calc.uncertainty(sid, 1000.0, model=None).reason)
       # Illustrative errors on a3 and b1, sharing one Gaussian factor
       v = np.array([0, 0, .01, 0, 0, 0, 0, 2, 0])
       m = CoefficientModel(np.outer(v, v), 'synthetic', distribution='normal')
       cfg = MonteCarloConfig(seed=42, max_samples=10000, min_samples=2048,
                              targets=(('std', 0.001, 0.02),), quantiles=(0.5,))
       u = calc.uncertainty(sid, 1000.0, model=m, monte_carlo=cfg)
       print(u.std, u.monte_carlo.standard_errors, u.monte_carlo.converged)

Differences subtract Shomate from PyGlenn in Cp, H, S order, using
J/(mol K), J/mol and J/(mol K). Only the comparison uses sensible H
relative to 298.15 K. A missing reference or a temperature outside
its range returns ``unavailable``. The species domain still applies.

For UQ-1 the nominal values are means. Centered coefficient errors
propagate exactly at fixed T through the linear NASA-9 equations.
The output covariance is :math:`J\Sigma J^{\mathsf{T}}`. Order is a1 through a7, b1, b2.
The unit strings are ``K^2, K, 1, K^-1, K^-2, K^-3, K^-4, K, 1``.
Each covariance entry has the product of its parameter units.
The bundled database has no documented matrices. A supplied model
is external and applies to the active interval only. Omit the simulation
to obtain analytical moments without assuming a distribution.

A custom ``sampler(rng, n)`` must return an (n, 9) array of joint
coefficient deviations consistent with the supplied covariance. Use
the supplied generator exclusively. Checking this law is the caller's
responsibility. Independent streams derive from the seed. Each replicate
uses up to ``max_samples`` draws. The reported estimate averages the
replicate estimates. Its standard error is their sample standard
deviation divided by the square root of the replicate count.
Quantiles require retaining draws. Moments alone use incremental batches.

Repeating a normal simulation in 0.6.1
--------------------------------------

Let :math:`D` contain the coefficient standard deviations and let
:math:`C=Q\Lambda Q^\mathsf{T}` be the correlation matrix. For independent
standard normal draws :math:`z`, the built-in sampler generates deviations

.. math::

   \delta a = D Q \Lambda^{1/2} Q^\mathsf{T} z.

The principal square root cancels eigenvector sign changes and rotations
within a repeated eigenspace up to floating-point error. Version 0.6.0
omitted the final rotation. Reusing its seed can change individual draws
and estimates while preserving the target covariance. Custom samplers
still determine their own transformation.

For a repeatable comparison, record the pyglenn and NumPy versions,
numerical libraries, active interval, covariance, distribution and full
``MonteCarloConfig``. Use a fixed budget when comparing sampling methods.
Allow for numerical differences between platforms. See the
:doc:`oxygen example <examples/05_uncertainty_analysis>`.

Stopping criteria
-----------------

With no targets, convergence is ``None`` and the budget is fixed.
Otherwise, after the minimum sample count, every requested estimator
(mean, variance, std or e.g. q0.5) must meet the standard error limit
atol + rtol times the absolute estimate for all three properties.
Absolute tolerances use each output's units, squared for variance.
Exhaustion returns ``False``. This stopping rule estimates sampling
precision and gives no coverage guarantee.

Omitting ``model`` is deprecated throughout 0.6.x. The historical
dictionary or None remains available. Its pooled fields describe an
earlier comparison and cannot define a coefficient distribution.

Filtering by Physical State
===========================

``phase_detail`` separates each species into ``gas``, ``liquid``, or
``solid``. It refines the older ``phase`` grouping, which only distinguished
``gas`` from ``condensed``. Pass it to
:meth:`~pyglenn.ThermochemicalCalculator.get_available_species`:

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       solids = calc.get_available_species(phase_detail='solid')
       liquids = calc.get_available_species(phase_detail='liquid')

Mixtures
========

For a mixture with a known composition (air, combustion products, reference
mixtures), compose per-species properties with :class:`~pyglenn.Mixture`:

.. code-block:: python

   from pyglenn import Mixture, ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       n2 = calc.get_available_species('N2', exact_match=True, case_sensitive=True)[0]
       o2 = calc.get_available_species('O2', exact_match=True, case_sensitive=True)[0]

       air = Mixture(((n2.id, 0.79), (o2.id, 0.21)))  # mole fractions
       air.validate()                                  # raises CompositionError for invalid input

       mix = calc.mixture_properties(air, 1000.0)      # MixedProperties

       print(mix.cp_mass)      # J/(kg·K)
       print(mix.molar_mass)   # kg/mol (mole-fraction weighted mean)

``mixture_properties`` returns :class:`~pyglenn.MixedProperties` with both
molar and mass values. The mean molar mass is the mole-fraction-weighted
arithmetic mean ``M = Σ xᵢ Mᵢ``. The user supplies the composition. Out-of-range components raise
:class:`~pyglenn.TemperatureOutOfRangeError` with ``strict=True`` (default)
or are skipped and renormalized (with a warning) when ``strict=False``.

Reference entropy and ideal gases
---------------------------------

``mixture_properties`` returns the mole-weighted standard entropy.
For a gas at total pressure P (Pa), use
``calc.ideal_gas_mixture_properties(mixture, T, pressure=100000.0)``.
It adds the ideal mixing term and the pressure correction relative to
1 bar. It rejects condensed components and never renormalizes the input.
Zero fractions make no contribution. Cp and H keep their reference values.

Equivalent coefficients for fixed compositions
-----------------------------------------------

.. code-block:: python

   from pyglenn import Mixture, ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       n2 = calc.get_available_species("N2", exact_match=True, case_sensitive=True)[0]
       o2 = calc.get_available_species("O2", exact_match=True, case_sensitive=True)[0]
       gas = Mixture(((n2.id, 0.79), (o2.id, 0.21)))
       exact = calc.mixture_coefficients(gas)
       budgets = {
           "cp": {"atol": 0.01, "rtol": 0.001},
           "h":  {"atol": 10.0, "rtol": 0.001},
           "s":  {"atol": 0.01, "rtol": 0.0001},
       }
       result = calc.mixture_coefficients(
           gas, breakpoints=[300., 1500.], tolerances=budgets
       )
       print(result.method, result.rmse, result.coefficients)

Use full bounds in kelvin, including the two endpoints. The default
partition combines all nine coefficients on the common domain. Extra
cuts preserve exactness. Only a removed, necessary internal boundary
requests a refit. Strict mode rejects that request. A fit cannot cross
a known or unresolved condensed-phase transition. Rebuild legacy databases
from source to distinguish fit boundaries from phase changes.

The example shows the default tolerances in molar SI units. Omit
``tolerances`` to use them or supply all three property budgets.
See the validation page for the pilot results.
The reference temperature is 298.15 K clipped to the requested domain.
A successful refit always emits a warning. Inspect the verification grid
and the per-property diagnostics. Neither representation includes the
entropy of mixing or pressure. Apply ideal gas corrections separately.

Fitting NASA-9 coefficients
===========================

Fit a single phase using temperatures in K and molar heat capacities in
J/(mol K). Both explicit modes propagate H and S across all fit intervals.
The multi-interval solver scales each interval and constrains Cp and its
first derivative at each internal breakpoint.

.. code-block:: python

   import numpy as np
   from pyglenn import fit_nasa9, fit_nasa9_multi

   T = np.linspace(200., 2000., 150)
   cp = 28.0 + 0.002 * T
   relative = fit_nasa9(T, cp, mode='relative', t_ref=298.15)
   low, high = fit_nasa9_multi(
       T, cp, [1000.], mode='absolute', t_ref=298.15,
       h_ref=0.0, s_ref=190.0,
   )

Relative mode sets both H and S to zero at the reference temperature.
Absolute mode requires explicit, consistent H (J/mol) and S (J/(mol K))
values. A supplied zero is valid. Omitting the mode or using the old
``fit_nasa7`` and ``fit_nasa7_multi`` names emits a deprecation warning
and preserves the historical behavior in 0.6.x. In particular, a legacy
fit without an entropy reference sets b2 to zero in each interval.

Error Handling
==============

A missing species identifier raises :class:`~pyglenn.SpeciesNotFoundError`.
The calculator raises :class:`~pyglenn.TemperatureOutOfRangeError` outside
the domain of a single-species calculation and
:class:`~pyglenn.CompositionError` for invalid mixtures. These errors and
:class:`~pyglenn.DatabaseNotConnectedError` share the base class
:class:`~pyglenn.ThermoCalcError`. Invalid pressure, model parameters
and failed refit limits can raise ``ValueError``.

Migrating older code
====================

Since 0.2.0, read thermochemical properties as attributes. For example,
replace ``props['cp']`` with ``props.cp``. Use ``asdict`` when a consumer
expects a dictionary.

.. code-block:: python

   from dataclasses import asdict
   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('CO2', exact_match=True, case_sensitive=True)[0].id
       props = calc.calculate_properties(sid, 500.0)
       print(props.cp, asdict(props)['cp'])

Version 0.4.0 removed ``get_properties_range``. Use
``calculate_properties_range`` for an ordered list of results.
Pass ``strict=True`` to raise on out-of-range temperatures.
The legacy uncertainty call described above still returns a dictionary
or None during 0.6.x.
