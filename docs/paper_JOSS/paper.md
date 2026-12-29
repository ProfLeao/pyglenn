---
title: 'pyglenn: A Python library for thermochemical property evaluation and NASA-9 polynomial fitting'
tags:
  - Python
  - thermochemistry
  - thermodynamics
  - NASA polynomials
  - combustion
  - SQLite
authors:
  - given-names: Reginaldo G.
    surname: Leão Jr.
    orcid: 0000-0002-3596-2256
    corresponding: true
    affiliation: 1
affiliations:
  - name: Instituto Federal de Educação, Ciência e Tecnologia de Minas Gerais (IFMG), Arcos, Brazil
    index: 1
    ror: 0553w5c95
date: 22 December 2026
bibliography: paper.bib
---

# Summary

`pyglenn` is a Python library that calculates molar heat capacity, enthalpy and entropy from NASA-9 polynomials [@McBride2002]. Its catalog covers 2,035 species in the gas, liquid and solid phases across 3,795 temperature intervals. Estimating the energy required to heat a gas, for example, may require several equations to describe how its heat capacity varies with temperature.

In a mixture, the temperature at which one equation gives way to another can differ from one component to the next. For mixtures of fixed composition, `pyglenn` weights the component polynomials by their mole fractions and preserves the temperature range over which each polynomial is valid.

Researchers can also fit polynomials to heat capacity data and reduce the number of intervals, using an independent temperature grid to quantify the error in each property. These capabilities allow engineers and researchers to incorporate thermochemical data into energy balances and process simulations.

# Statement of need

When sizing a heat exchanger for exhaust gases, an engineer can estimate the rate of heat recovery from the mass flow rate of the gas and the difference in specific enthalpy between the inlet and outlet. Comparing operating conditions requires repeating this calculation for different temperatures and compositions while keeping the enthalpy reference consistent.

`pyglenn` automates queries to the NASA Glenn catalog, the package's primary data source. To calculate the enthalpy of a gas, the library selects the coefficients that apply to the specified species and temperature. The catalog file `thermo.inp` contains multiple records for some substances and uses a fixed-width Fortran format in which splitting fields at whitespace can shift coefficients into the wrong columns. If two thermochemical models predict different enthalpies for the same gas at the same temperature, users can check the coefficients and reference state against the original records.

Researchers fitting NASA-9 polynomials to their own heat capacity measurements can determine seven of the nine coefficients. To fix the two integration constants, they must supply enthalpy and entropy at a reference temperature. In the absence of these data, the relative fitting mode yields changes in enthalpy and entropy. To assess whether the precision meets the needs of a particular application, users can supply the coefficient covariance matrix and propagate uncertainties at a fixed temperature. The distributed catalog contains no such covariance estimates.

# State of the field

Chemical equilibrium calculations and simulations of reacting systems are among the main applications of computational thermochemistry. NASA's Chemical Equilibrium with Applications (CEA) program determines the equilibrium composition from the reactants and thermodynamic constraints [@Gordon1994]. CoolProp calculates fluid properties from equations of state [@Bell2014], while PYroMat supports thermodynamic cycle analysis [@Martin2022].

Thermopy and Cantera offer a closer comparison for researchers working with NASA-9 polynomials in Python. Thermopy reads an XML catalog and calculates the properties of individual compounds [@Thermopy]. Cantera represents species over multiple temperature intervals and evaluates thermodynamic properties either independently or as part of chemical kinetics and transport calculations [@Goodwin2025].

When a simulator accepts only one polynomial for a mixture of fixed composition, researchers must decide whether they can remove interval boundaries without compromising the energy balance. Because the enthalpy change at constant pressure is the integral of heat capacity over temperature, even a small fitting error can accumulate over a wide temperature range.

`pyglenn` quantifies this loss of accuracy before the simulation. The library combines the NASA-9 polynomials using mole fractions as weights and compares the new fit with this reference representation, evaluating the error in each property on both sides of the discarded boundaries. Implementing this analysis within a particular simulator would require users of other codes to install it just to prepare their inputs. With an embedded SQLite catalog and NumPy as its only numerical dependency, `pyglenn` lets researchers automate these checks in their own scripts.

# Software design

`pyglenn` ships with a ready-to-use SQLite database, `thermo.db`, and the source file, `thermo.inp`, from which users can rebuild it. This arrangement allows repeated queries without installing a database server or rereading the source file for each query. Each of the 2,085 blocks in `thermo.inp` groups the lines describing a species in a particular phase. The database retains the dataset identifier and starting line number of each block. Users can inspect the 39 blocks that lack polynomial intervals even though these blocks cannot supply property values.

A temperature endpoint shared by two intervals may indicate a phase transition. Comparing Gibbs energies at that temperature requires evidence that the records describe comparable states. Of the 423 pairs of records associated with possible phase transitions, only 24 met the criteria for comparison in the audit. For each remaining pair, the transition interface reports the reason for exclusion.

To reproduce the NASA Glenn convention, `pyglenn` stores the gas constant alongside the coefficients. For identical dimensionless inputs, replacing 8.314510 J/(mol K) with the current value of 8.31446261815324 J/(mol K) reduces the magnitude of properties directly proportional to the gas constant by about 5.7 parts per million.

For mixtures of fixed composition, the calculator finds the temperature range common to all components and subdivides it wherever the coefficients of at least one component change. On each resulting interval, the mixture coefficients are $a_{k,\mathrm{mix}} = \sum_i x_i a_{k,i}$, where $x_i$ is the mole fraction of component $i$. The calculator applies the composition and pressure corrections to the entropy of an ideal gas mixture separately.

The effect of removing a boundary depends on the property and the temperature range. For a mixture of 79% nitrogen and 21% oxygen by mole, for example, the original polynomials give a heat capacity of 33.1555 J/(mol K) at 1,000 K, where the nitrogen coefficients change (Figure \ref{fig:pilot}a). Between 300 and 1,500 K, a single polynomial met the tolerances for all three properties, with a maximum absolute heat capacity error of 0.0121 J/(mol K). When the fit extended to 6,000 K, the error reached 0.241 J/(mol K) and exceeded the tolerance at several temperatures (Figure \ref{fig:pilot}b).

The pilot study compared four partitions for each of seven compositions. Of the 28 fits, 20 met the tolerances for all three properties on the independent verification grid. All six multicomponent fits that covered the range from 300 to 6,000 K in a single interval failed at least one check.

![Molar heat capacity in pyglenn 0.6.0. (a) The colors distinguish the two nitrogen polynomials. (b) Ratio of the absolute error in the mixture fit to the tolerance, defined as 0.01 J/(mol K) plus 0.001 times the absolute reference value of $C_p$. Above the dashed line, the error exceeds the tolerance. (c) Difference in $C_p$ for methane (NASA-9 minus Shomate) from 300 to 6,000 K in 10 K increments.](figures/figure1.png){#fig:pilot}

Seven [Jupyter notebooks](https://github.com/ProfLeao/pyglenn/tree/3bd99ce48a82a503618cdf4ebbc0209eabcc4499/examples) show how to calculate thermochemical properties of individual species and mixtures, compare the energy required to heat different fuels, fit NASA-9 polynomials and propagate uncertainty in the coefficients. The final two examples show how to rebuild and validate the SQLite database and query it from the command line.

# Verification and limits

The package audit reads the coefficients directly from the source file, independently of the database builder, and compares $C_p$ with $dH/dT$ and $T\,dS/dT$. At five temperatures per interval, it checks the results from `pyglenn` against calculations with 60-digit precision and against Cantera 3.2.0. With identical coefficients and a common gas constant, the largest absolute enthalpy difference from Cantera was below $10^{-5}$ J/mol across 18,975 evaluations. This comparison tests agreement between implementations without running the CEA equilibrium solver.

The comparison with the Shomate equation uses coefficients from the NIST Chemistry WebBook [@NISTWebBook; @Chase1998]. Figure \ref{fig:pilot}c shows the difference in heat capacity for methane at 10 K increments. The audit covers 18 species and samples 17 temperatures in each of 40 ranges, yielding 680 evaluations with shared endpoints counted twice. The [validation guide](https://github.com/ProfLeao/pyglenn/blob/v0.6.0/docs/source/validation.rst#L31-L69) reports maximum absolute differences by phase and temperature range.

# Research impact statement

The Kitchin Research Group at Carnegie Mellon University uses `pyglenn` to import NASA Glenn data into Differentiable Flowsheets (`difflow`) [@KitchinDifflow]. The adapter reads molar masses and enthalpies of formation directly and uses heat capacity values sampled with `pyglenn` to fit the cubic polynomial required by the simulator. This fit requires its own error assessment because the pilot study used a different polynomial form. For real gases, the group obtains critical properties from a separate source.

Glenn.jl [@GlennJl], a Julia package derived from `pyglenn`, provides direct access to the database generated by the Python library. Through this interface, Clapeyron.jl [@Clapeyron2022] obtains the NASA-9 coefficients for its [GlennJL ideal gas model](https://github.com/ClapeyronThermo/Clapeyron.jl/blob/master/HISTORY.md).

The [Labbook](https://profleao.github.io/pyglenn-notebooks/) provides worked examples for teaching. Researchers can reproduce the numerical comparisons using the [audit script](https://github.com/ProfLeao/pyglenn/blob/v0.6.0/docs/audit/audit_code.py) distributed with version 0.6.0 [@Pyglenn060].

# AI usage disclosure

The author used DeepSeek V4 Pro to debug early versions of `pyglenn` and DeepSeek V4.1 Flash for subsequent maintenance through version 0.5.3. GPT-6.3 Astra assisted with automating the most recent scientific investigations, translating from Portuguese into English and drafting the English manuscript.

AI assistance also covered software and test implementation, documentation revision and figure preparation. The author conceived and planned the mathematical and numerical modeling from the earliest versions, made the core design decisions and reviewed, edited and validated all AI-assisted material. Independent calculations verified the numerical results.

# Acknowledgements

The author thanks the maintainers of the NASA Glenn and NIST-JANAF thermochemical data collections for making the data publicly available.

# References
