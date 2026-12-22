=====
Usage
=====

Command-Line Interface
=======================

pyglenn provides a CLI for quick thermochemical lookups.

.. code-block:: bash

   pyglenn --help

Building the Database (optional)
================================

The database comes **pre-built and bundled** with the package.
You only need to rebuild if:

- The database file gets corrupted
- You modify the ``thermo.inp`` coefficients manually

.. code-block:: python

   from pyglenn import ThermoDBBuilder

   builder = ThermoDBBuilder('path/to/thermo.inp', 'thermo.db')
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
The build command does not populate the separate legacy uncertainty table.

Using the Calculator
====================

Simply instantiate with no arguments — the bundled database is used automatically:

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       # Find methane — exact_match=True avoids confusion with
       # species like CH3CHCH4 or C2H4 that contain 'CH4'
       species = calc.get_available_species('CH4', exact_match=True)
       result = calc.calculate_properties(species[0].id, 500.0)
       print(f"Cp  = {result.cp:.3f} J/(mol·K)")
       print(f"H°  = {result.h_relative:.3f} J/mol")
       print(f"S°  = {result.s:.3f} J/(mol·K)")

You can also specify a custom database file:

.. code-block:: python

   with ThermochemicalCalculator('custom.db') as calc:
       ...

Enthalpy Semantics
==================

``calculate_properties`` returns ``h_relative`` as the **absolute** enthalpy
$H^\circ(T)$ following the NASA-9 convention, in which
$H^\circ(298.15\,\mathrm{K})$ equals the standard enthalpy of formation
$\Delta H_f^\circ(298.15)$. The sensible enthalpy relative to 298.15 K is
therefore:

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('CH4', exact_match=True)[0].id

       h_total    = calc.calculate_properties(sid, 1000.0).h_relative
       h_sensible = calc.h_sensible_to(sid, 1000.0)          # H(1000) − H(298.15)
       h_formation = calc.calculate_formation_enthalpy(sid)  # ΔH°f(298.15)

       # h_total = h_formation + h_sensible

The two temperatures may lie in different intervals. A physical phase
transition can introduce jumps in enthalpy and entropy.

Analytical Derivatives
======================

.. code-block:: python

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('O2', exact_match=True)[0].id

       dcp_dt = calc.dcp_dt(sid, 1000.0)   # dCp/dT in J/(mol·K²)
       gamma  = calc.gamma(sid, 1000.0)    # Cp/Cv (ideal gas)

Per-species Uncertainty
=======================

Each species carries an error budget validated against NIST-JANAF data.
:meth:`~pyglenn.ThermochemicalCalculator.uncertainty` returns the mean
relative Cp bias, its two-sigma spread, and where the estimate comes from:

.. code-block:: python

   with ThermochemicalCalculator() as calc:
       sid = calc.get_available_species('CH4', exact_match=True)[0].id
       u = calc.uncertainty(sid, 1000.0)

       print(u['cp_rel_bias'])     # mean relative Cp bias, percent
       print(u['cp_rel_2sigma'])   # two-sigma spread, percent
       print(u['source'])          # 'nist-janaf' or 'extrapolated'

The ``source`` is ``nist-janaf`` for species validated against the NIST-JANAF
tables and ``extrapolated`` for the rest, which inherit a per-phase spread.

Filtering by Physical State
===========================

``phase_detail`` separates each species into ``gas``, ``liquid``, or
``solid``. It refines the older ``phase`` grouping, which only distinguished
``gas`` from ``condensed``. Pass it to
:meth:`~pyglenn.ThermochemicalCalculator.get_available_species`:

.. code-block:: python

   with ThermochemicalCalculator() as calc:
       solids = calc.get_available_species(phase_detail='solid')
       liquids = calc.get_available_species(phase_detail='liquid')

Mixtures
========

For a mixture with a **known** composition (air, combustion products, reference
mixtures), compose per-species properties with :class:`~pyglenn.Mixture`:

.. code-block:: python

   from pyglenn import Mixture, ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       n2 = calc.get_available_species('N2', exact_match=True)[0]
       o2 = calc.get_available_species('O2', exact_match=True)[0]

       air = Mixture(((n2.id, 0.79), (o2.id, 0.21)))  # mole fractions
       air.validate()                                  # raises CompositionError

       mix = calc.mixture_properties(air, 1000.0)      # MixedProperties

       print(mix.cp_mass)      # J/(kg·K)
       print(mix.molar_mass)   # kg/mol (mole-fraction weighted mean)

``mixture_properties`` returns :class:`~pyglenn.MixedProperties` with both
molar and mass values. The mean molar mass is the mole-fraction-weighted
**arithmetic** mean ``M = Σ xᵢ Mᵢ``. No chemical equilibrium is solved — the
composition is an input. Out-of-range components raise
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
       n2 = calc.get_available_species("N2", exact_match=True)[0]
       o2 = calc.get_available_species("O2", exact_match=True)[0]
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

The calculator raises specific exceptions for common errors:

- :class:`~pyglenn.CompositionError` — invalid mixture composition (mole fractions)
- :class:`~pyglenn.DatabaseNotConnectedError` — database not connected
- :class:`~pyglenn.SpeciesNotFoundError` — species not found in database
- :class:`~pyglenn.TemperatureOutOfRangeError` — temperature outside valid range
- :class:`~pyglenn.ThermoCalcError` — base exception for all calculator errors

Migration from dictionaries (v0.1.x)
====================================

As of **v0.2.0**, public methods return typed dataclasses instead of plain
dictionaries. Convert old code by replacing ``result['key']`` with
``result.key``:

.. code-block:: python

   # v0.1.x (dict)
   props = calc.calculate_properties(species_id, 500.0)
   cp = props['cp']
   name = props['species_name']

   # v0.2.0 (dataclass)
   props = calc.calculate_properties(species_id, 500.0)
   cp = props.cp
   name = props.species_name

To recover the previous dictionary shape (for JSON or legacy consumers),
use :func:`dataclasses.asdict` or the ``to_dict()`` method:

.. code-block:: python

   from dataclasses import asdict

   payload = asdict(calc.calculate_properties(species_id, 500.0))

The typed models are :class:`~pyglenn.ThermoProperties`,
:class:`~pyglenn.SpeciesInfo`, :class:`~pyglenn.SpeciesData`,
:class:`~pyglenn.IntervalData`, :class:`~pyglenn.NASACoefficients`,
:class:`~pyglenn.Mixture`, :class:`~pyglenn.MixedProperties` and
:class:`~pyglenn.DatabaseStats`.

Removed in 0.4.0
================

:meth:`pyglenn.ThermochemicalCalculator.get_properties_range` was removed in
0.4.0. Use :meth:`~pyglenn.ThermochemicalCalculator.calculate_properties_range`
instead — it returns an ordered list of ``ThermoProperties`` rather than a
temperature-keyed dictionary, and accepts ``strict=True`` to raise on
out-of-range temperatures.
