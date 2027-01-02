========
Database
========

The bundled SQLite database links each species to temperature intervals
and each interval to a NASA-9 coefficient vector.

Database schema
===============

The ``species`` table stores the identifier, name, formula, comments,
reference code and interval count. Molecular weight is in g/mol and
formation enthalpy at 298.15 K in J/mol. The ``phase`` field distinguishes
gases from condensed species. A nonzero phase code identifies a condensed
record. The builder uses the liquid marker in the name to distinguish
liquids from solids in ``phase_detail``. Filter by ``gas``, ``solid`` or
``liquid`` when calling ``get_available_species``.

Each row in ``temperature_intervals`` identifies a species and interval
number, its temperature limits in K and the source enthalpy increment
``h_298_to_0`` in J/mol. The ``interval_id`` in ``coefficients`` points
to this row. With T in kelvin, the units of a1 through a7 are K², K, 1,
K⁻¹, K⁻², K⁻³ and K⁻⁴. The constants b1 and b2 have units K and 1.

The ``file_metadata`` table describes the input file. The ``metadata``
table records the dataset gas constant and its origin. New NASA Glenn
builds store ``gas_constant_ref`` as 8.314510 J/(mol K). Connecting to
a writable legacy database normally adds missing metadata. Use
``query.connect(auto_migrate=False)`` for inspection without migration.

Reference coverage and historical comparisons
=============================================

The ``shomate_v1`` table supplies the ranges used by ``discrepancy``.
The separate ``species_uncertainty`` table retains historical comparison
statistics. For 18 sampled species, ``nist-janaf`` denotes comparisons on
16 temperatures each. The bias columns are signed means. The columns
ending in ``2sigma`` store twice the root mean square difference. Cp and
enthalpy differences are relative percentages. Entropy uses J/(mol K).

For the other 2017 species, ``extrapolated`` indicates a pooled phase
summary with zero reference points and placeholder bias. These values
do not define a probability law. See the
:download:`sampling method <audit/error_budget_summary.txt>`.

NASA-9 equations
================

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

Access the active database through the calculator. The context manager
closes the connection after the query. The database method
``find_species`` accepts the same ``exact_match``, ``case_sensitive`` and
``phase_detail`` options as ``get_available_species``.

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       query = calc.db
       species = query.find_species('CH4', exact_match=True, case_sensitive=True)[0]
       data = query.get_species_data(species.id)
       for interval in data.intervals:
           print(interval.temp_min, interval.temp_max, interval.coefficients.a1)

How SQLite matches species
==========================

For an exact search, SQLite compares ``UPPER(name)`` with ``UPPER(?)`` by
default. With ``case_sensitive=True``, the query uses
``name COLLATE BINARY = ?``. SQLite can then use the existing unique
index on ``species.name`` to find the record directly.

Substring searches check both name and formula. The default SQL
``LIKE`` pattern treats ``%`` and ``_`` as wildcards. A case-sensitive
search uses ``instr`` and treats those characters literally. The phase
filter applies before SQLite limits results to 20 rows.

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
