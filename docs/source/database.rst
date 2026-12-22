========
Database
========

The SQLite database stores NASA polynomial coefficients for each species
in a **normalised** SQLite schema.

Database Schema
===============

The core schema links three tables:

**species** — chemical species metadata

- ``id`` — primary key (auto-increment)
- ``name`` — species name (e.g., ``'CH4'``, ``'CO2'``)
- ``formula`` — chemical formula
- ``phase`` — ``'gas'`` or ``'condensed'``
- ``phase_detail`` — ``'gas'``, ``'liquid'``, or ``'solid'``
- ``molecular_weight`` — in g/mol
- ``heat_of_formation_298K`` — ΔH°f at 298.15 K in J/mol
- ``num_intervals`` — number of temperature intervals
- ``comments`` — free-text notes

**temperature_intervals** — one row per temperature range per species

- ``id`` — primary key
- ``species_id`` — foreign key → ``species.id``
- ``interval_number`` — 1, 2, 3, …
- ``temp_min`` — minimum valid temperature [K]
- ``temp_max`` — maximum valid temperature [K]
- ``h_298_to_0`` — H°(298.15) − H°(0) in J/mol

**coefficients** — NASA-9 polynomial coefficients (one row per interval)

- ``id`` — primary key
- ``interval_id`` — foreign key → ``temperature_intervals.id``
- ``a1`` … ``a7`` — polynomial coefficients
- ``b1``, ``b2`` — integration constants

**metadata** — additive dataset metadata

- ``key`` — metadata key
- ``value`` — metadata value

Newly built NASA Glenn/CEA databases store ``gas_constant_ref = 8.314510`` and
its provenance in this table. Legacy databases without this table remain
readable and use the universal fallback constant.

**file_metadata** — global ``thermo.inp`` metadata

- ``key`` — metadata key
- ``value`` — metadata value (global temperature bounds, file date)

**species_uncertainty** — per-species error budget

- ``species_id`` — foreign key → ``species.id``
- ``cp_rel_bias``, ``cp_rel_2sigma`` — relative Cp bias and spread, percent
- ``h_rel_bias``, ``h_rel_2sigma`` — relative enthalpy bias and spread, percent
- ``s_abs_2sigma`` — absolute entropy spread, J/(mol·K)
- ``n_ref_points`` — reference points used for validated species
- ``source`` — ``'nist-janaf'`` or ``'extrapolated'``

The ``source`` column is ``nist-janaf`` for the validated species and
``extrapolated`` for the others, which inherit a per-phase spread.

``phase_detail`` refines ``phase`` for condensed species.  The raw NASA CEA
phase indicator only distinguishes gas (``0``) from condensed (``1``-``5``);
solid vs liquid is recovered from the species name, where ``(L)`` marks a
liquid.  ``phase`` remains the backward-compatible grouping (``gas`` vs
``condensed``).  Pass ``phase_detail`` to
:meth:`~pyglenn.ThermochemicalCalculator.get_available_species` (or to
:meth:`~pyglenn.ThermoDBQuery.find_species` /
:meth:`~pyglenn.ThermoDBQuery.list_all_species`) to filter by ``'gas'``,
``'liquid'``, or ``'solid'``.

NASA Polynomial Format
=======================

The NASA-9 model has seven heat-capacity terms and two integration
constants. The dimensionless properties are:

.. math::

   \frac{C_p^\circ}{R} = \frac{a_1}{T^2} + \frac{a_2}{T}
   + a_3 + a_4 T + a_5 T^2 + a_6 T^3 + a_7 T^4

.. math::

   \frac{H^\circ}{RT} = -\frac{a_1}{T^2} + a_2\frac{\ln T}{T}
   + a_3 + a_4\frac{T}{2} + a_5\frac{T^2}{3}
   + a_6\frac{T^3}{4} + a_7\frac{T^4}{5} + \frac{b_1}{T}

.. math::

   \frac{S^\circ}{R} = -\frac{a_1}{2T^2} - \frac{a_2}{T}
   + a_3 \ln T + a_4 T + a_5\frac{T^2}{2}
   + a_6\frac{T^3}{3} + a_7\frac{T^4}{4} + b_2

These match the implementation in :mod:`pyglenn.database`
(:meth:`~pyglenn.ThermoDBQuery.calculate_cp`,
:meth:`~pyglenn.ThermoDBQuery.calculate_h`,
:meth:`~pyglenn.ThermoDBQuery.calculate_s`).

Querying the Database
=====================

You can query the database directly using :class:`~pyglenn.ThermoDBQuery`:

.. code-block:: python

   from pyglenn import ThermoDBQuery

   query = ThermoDBQuery('thermo.db')
   query.connect()

   # Search species by name
   species = query.find_species('CH4', exact_match=True)
   print(species[0].name, species[0].phase)

   # Get complete data (metadata + all intervals + coefficients)
   data = query.get_species_data(species[0].id)
   for interval in data.intervals:
       print(f"  {interval.temp_min}–{interval.temp_max} K")
       coeffs = interval.coefficients
       print(f"  a1={coeffs.a1}, …, a7={coeffs.a7}")

   query.close()

Gas Constants
=============

The universal CODATA gas constant and the NASA Glenn/CEA dataset reference
constant are available as :data:`pyglenn.R_UNIVERSAL` and
:data:`pyglenn.R_GLENN`. :data:`pyglenn.R` remains a compatibility alias for
the universal value.

.. code-block:: python

   from pyglenn import R_GLENN, R_UNIVERSAL

   print(f"R (universal) = {R_UNIVERSAL} J/(mol·K)")
   print(f"R (NASA Glenn) = {R_GLENN} J/(mol·K)")


Phase provenance and boundaries
===============================

Rebuild from the original input with ``merge_duplicates=True`` to populate
the phase extension. Calling ``ThermoDBQuery.migrate_phase_schema()``
explicitly creates the versioned tables without inventing missing provenance.
Opening an old database does not trigger this migration. The 0.6.0 rebuild
preserves the 2035 species identifiers, 3795 interval bounds and coefficient
sets, and fills 3795 previously null h_298_to_0 fields from the input.
It records 2085 original blocks including 39 without polynomials.
The second build step adds 40 Shomate ranges in shomate_v1 and restores
the historical summaries. In coefficient_covariances, parameter_order,
units and matrix_json are JSON arrays keyed by source block, ordinal and
source. Multiple sources for one interval are ambiguous.

``calc.phase_records(species_id)`` returns frozen records in source order.
The dataset identifier is the SHA-256 of the input after CRLF normalization.
Together with the physical source line it identifies an occurrence across
rebuilds. Numeric IDs are local to one database. Original fixed-width
records are retained, including reactants without fits, which have no
species ID. Covariance records require a source, parameter order and units.

``calc.phase_transitions(species_id)`` returns boundaries in temperature
order. Consecutive fits within one source record give ``fit_boundary``.
A shared endpoint between records is only a candidate. Unverified events
have no computed jumps. Legacy data without source links report
``insufficient_evidence``. A single interval may have no boundaries.

For documented first-order transitions, differences are upper minus lower
at the common temperature and condensed standard pressure of 101325 Pa.
The two branches are evaluated by interval ID. ``evaluated`` means that
the jumps and Gibbs residual were calculated, without a pass/fail judgment.
The evidence catalogue is specific to the bundled input. Changed input
requires a separate review, even if the names and temperatures match.
