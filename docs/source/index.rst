==============================================
pyglenn thermochemical property calculator
==============================================

pyglenn computes :math:`C_p(T)`, :math:`H^\circ(T)`, and :math:`S^\circ(T)`
from NASA-9 polynomial coefficients stored in a SQLite database, converted from
FORTRAN ``thermo.inp`` files.

Version 0.6.2 adds :ref:`case-sensitive species searches <pyglenn-0.6.2>`.
Use ``exact_match=True, case_sensitive=True`` to distinguish cobalt
(``Co``) from carbon monoxide (``CO``).

Version 0.6.1 changes how the normal sampler transforms seeded draws.
See the :ref:`0.6.1 release notes <pyglenn-0.6.1>` and the
:doc:`oxygen example <examples/05_uncertainty_analysis>`.

.. toctree::
   :maxdepth: 2
   :caption: Contents

   usage
   examples
   api
   database
   validation
   blog/index

----------------
Quick Start
----------------

Installation
============

.. code-block:: bash

   pip install pyglenn

Or via conda:

.. code-block:: bash

   conda install conda-forge::pyglenn

Basic Usage
===========

The following example uses the bundled database.

.. code-block:: python

   from pyglenn import ThermochemicalCalculator

   with ThermochemicalCalculator() as calc:
       result = calc.calculate_properties(
           calc.get_available_species('CH4', exact_match=True, case_sensitive=True)[0].id, 298.15
       )
       print(f"Cp = {result.cp:.3f} J/mol·K")
       print(f"H° = {result.h_relative:.3f} J/mol")
       print(f"S° = {result.s:.3f} J/mol·K")

Features
========

- Compute :math:`C_p(T)`, :math:`H^\circ(T)`, :math:`S^\circ(T)` for any species
- SQLite database bundled with 2,035 species, 3,795 temperature intervals
- Mixture properties (molar and mass basis) for a fixed composition
- Temperature-specific Shomate differences for 18 species and fixed-temperature covariance propagation
- Exact and substring searches with optional case sensitivity
- Phase filtering (gas, liquid, solid) via ``phase_detail``
- Analytical :math:`dC_p/dT` and :math:`C_p/C_v` (:math:`\gamma`)
- CLI interface for quick lookups
- Temperature range validation

Cheat Sheet
===========

Download the one-page quick reference:

:download:`pyglenn-cheat-sheet.pdf <../cheat_sheet/cheat_sheet.pdf>`

Citing
======

Cite the `paper on Zenodo <https://doi.org/10.5281/zenodo.25869959>`_ for
`pyglenn v0.6.1 <https://github.com/ProfLeao/pyglenn/tree/v0.6.1>`_.
The DOI identifies the deposited PDF. Report the software version you
ran and the source of any custom database. For an unreleased checkout,
include the Git commit.

:download:`Download BibTeX <../paper_zenodo/citing-zenodo.bib>` ·
:download:`Read the paper <../paper_zenodo/paper.pdf>`

.. literalinclude:: ../paper_zenodo/citing-zenodo.bib
   :language: bibtex

The `Zenodo collection <https://doi.org/10.5281/zenodo.21324585>`_
lists all archived editions of the paper.

----

:Author: Dr. Reginaldo G. Leão Jr., `prof.reginaldo.leao@gmail.com <mailto:prof.reginaldo.leao@gmail.com>`_
:GitHub: `github.com/ProfLeao/pyglenn <https://github.com/ProfLeao/pyglenn>`_
:Documentation: `profleao.github.io/pyglenn <https://profleao.github.io/pyglenn>`_

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
