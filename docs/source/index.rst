==============================================
pyglenn thermochemical property calculator
==============================================

pyglenn computes :math:`C_p(T)`, :math:`H^\circ(T)`, and :math:`S^\circ(T)`
from NASA-9 polynomial coefficients stored in a SQLite database, converted from
FORTRAN ``thermo.inp`` files.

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
           calc.get_available_species('CH4', exact_match=True)[0].id, 298.15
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

Cite the archive corresponding to the version used. Include the Git
commit for an unreleased checkout and identify any custom dataset.
The `Zenodo collection <https://doi.org/10.5281/zenodo.21324585>`_
lists editions of the paper. Report the installed package version
separately. The entry below describes the July 2026 archive.

.. code-block:: bibtex

   @software{goncalves_leao_junior_2026_21324586,
     author    = {Gonçalves Leão Junior, Reginaldo},
     title     = {pyglenn: A Python Toolkit for Thermochemical
                  Properties Calculation from NASA Polynomials},
     month     = jul,
     year      = 2026,
     publisher = {Zenodo},
     doi       = {10.5281/zenodo.21324586},
     url       = {https://doi.org/10.5281/zenodo.21324586},
   }

----

:Author: Dr. Reginaldo G. Leão Jr., `prof.reginaldo.leao@gmail.com <mailto:prof.reginaldo.leao@gmail.com>`_
:GitHub: `github.com/ProfLeao/pyglenn <https://github.com/ProfLeao/pyglenn>`_
:Documentation: `profleao.github.io/pyglenn <https://profleao.github.io/pyglenn>`_

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
