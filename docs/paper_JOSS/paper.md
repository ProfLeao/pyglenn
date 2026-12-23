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

To estimate how much energy a gas absorbs as it heats up, engineers need to know how its heat capacity varies with temperature. Even for nitrogen alone, the NASA Glenn catalog uses two equations between 300 and 6,000 K, switching from one to the other at 1,000 K. In a mixture, each gas can have a different set of temperatures at which its equation changes.

The Python library `pyglenn` calculates molar heat capacity, enthalpy and entropy from NASA-9 polynomials [@McBride2002] for 2,035 species across 3,795 temperature intervals. For a mixture of known composition, it combines the equations for the individual gases while retaining the temperature limits of each equation. Researchers whose process models require fewer intervals can fit a simpler representation and check how closely it reproduces each property over the intended temperature range.

# Statement of need

Researchers and engineers preparing thermochemical data for combustion models and process simulators often need to reconcile property values from different sources. When two models predict different enthalpies for the same gas at the same temperature, for instance, tracing the discrepancy requires knowing which coefficients and reference state each model used.

A species name alone can leave that question unresolved because the NASA Glenn file `thermo.inp` contains multiple records for some substances. Even the position of an empty field matters in this fixed-width format, where splitting a line at whitespace can shift subsequent values into the wrong columns. To make a calculation reproducible, `pyglenn` links the coefficients used at a given temperature to the original block of text so that a researcher can inspect the source of a disputed value.

A similar question arises when researchers fit their own heat capacity measurements. Seven of the nine NASA-9 coefficients describe how heat capacity varies with temperature, leaving two constants of integration that the measurements alone cannot determine. Users can fix both constants by supplying enthalpy and entropy at a reference temperature or, when only heat capacity is available, use the relative fitting mode to calculate changes in enthalpy and entropy.

# State of the field

NASA Chemical Equilibrium with Applications (CEA) determines the equilibrium composition of a mixture from the reactants and thermodynamic constraints [@Gordon1994]. For applications ranging from fluid property calculations to thermodynamic cycle analysis, researchers can draw on the equations of state in CoolProp [@Bell2014] and the property models in PYroMat [@Martin2022].

Two Python packages offer a closer comparison for researchers working directly with NASA-9 coefficients. Thermopy reads an XML catalog and evaluates the thermodynamic properties of individual compounds [@Thermopy], while Cantera represents a species by a sequence of temperature regions, each with its own nine coefficients [@Goodwin2025]. Cantera can evaluate these functions independently of a reacting flow calculation, which makes it useful for checking the numerical results of another implementation.

The distinction becomes apparent when a process simulator accepts only one polynomial over a range that spans several regions. A researcher preparing the input needs to establish which source records apply on each side of a boundary and how much accuracy would be lost by removing it. Because the enthalpy change depends on the integral of heat capacity, the effect of a local fitting error on an energy balance depends on how far it extends across the temperature range.

Weighing these errors requires access to the original records even after a reduced model has discarded their boundaries. Implementing that comparison within a single simulator would require users of other codes to install it just to prepare their inputs. By keeping the catalog and fitting routines together in a separate Python library, `pyglenn` lets researchers test several partitions against the same records before choosing coefficients for a particular simulator. Maintaining a separate library entails checking both the conversion of the catalog and the numerical implementation of the polynomials.

# Software design

The database builder reads `thermo.inp` once and stores its contents in an embedded SQLite database, allowing repeated queries without a database server or another pass through the file. Each of the 2,085 original blocks retains its dataset identifier and line number, including 39 blocks that researchers can inspect even though they contain no polynomial intervals from which to calculate properties.

Preserving individual records matters when two phases share a temperature endpoint, since the endpoint alone provides insufficient evidence that their Gibbs energies can be compared there. Of 423 candidate pairs in the release audit, 24 met the criteria for evaluation. For each remaining pair, the transition interface reports why the comparison was unavailable.

The choice of gas constant also affects comparisons between implementations, even when both read identical coefficients. Replacing the Glenn value of 8.314510 J/(mol K) with 8.31446261815324 J/(mol K) produces a relative change of about $-5.7$ parts per million in quantities scaled directly by the gas constant. Storing the constant alongside the coefficients allows other readers of the database to reproduce the original convention.

For a mixture of fixed composition, the calculator finds the temperature range common to all components and divides it at every component boundary within that range. On each resulting interval, the mixture coefficients are $a_{k,\mathrm{mix}} = \sum_i x_i a_{k,i}$, where $x_i$ is the mole fraction of component $i$. The calculator applies the composition and pressure corrections to ideal gas entropy separately. Although the mixture may require more intervals than any individual component, this construction preserves the mole-fraction-weighted sum of the original polynomials exactly.

For a mixture of 79% nitrogen and 21% oxygen by mole, the original polynomials give a heat capacity of 33.1555 J/(mol K) at 1,000 K, where the nitrogen coefficients change (Figure \ref{fig:pilot}a). Fitting a single polynomial from 300 to 6,000 K introduced a maximum absolute heat capacity error of 0.241 J/(mol K) on a separate verification grid, exceeding the tolerance at several temperatures (Figure \ref{fig:pilot}b).

The pilot study compared four partitions for each of seven compositions, sampling both sides of every original boundary during verification. Although 20 of the 28 fits met the tolerances for all three properties, all six multicomponent fits that covered the full temperature range in one interval failed at least one check.

![Molar heat capacity in pyglenn 0.6.0. (a) The colors distinguish the two nitrogen polynomials over the plotted range. (b) The absolute error of the nitrogen–oxygen fit exceeds the tolerance wherever the plotted ratio rises above the dashed line. The tolerance is 0.01 J/(mol K) plus 0.001 times the absolute reference heat capacity. (c) NASA-9 minus Shomate heat capacity for methane at 10 K increments from 300 to 6,000 K.](figures/figure1.png){#fig:pilot}

# Verification and limits

The release audit reads the coefficient fields independently of the database builder and compares $C_p$ with $dH/dT$ and $T\,dS/dT$. At five temperatures per interval, it checks the evaluator against a calculation with 60-digit precision and against Cantera 3.2.0. With identical coefficients and a common gas constant, the largest absolute enthalpy difference between `pyglenn` and Cantera was below $10^{-5}$ J/mol across 18,975 evaluations. These checks measure agreement between implementations of the polynomial equations without running the CEA equilibrium solver.

To examine the effect of changing catalogs, the audit compares the NASA-9 results with values calculated from Shomate coefficients in the NIST Chemistry WebBook [@NISTWebBook; @Chase1998]. Sampling 17 temperatures in each of 40 ranges for 18 species yields 680 evaluations, including repeated endpoints. For methane at 6,000 K, the NASA-9 heat capacity exceeds the Shomate value by 39.81 J/(mol K) (Figure \ref{fig:pilot}c).

Differences between catalogs cannot establish a probability distribution for the coefficients, and the distributed catalog supplies no covariance estimates. When researchers provide a joint covariance matrix for the coefficients, `pyglenn` propagates it analytically at fixed temperature. In a synthetic oxygen example at 1,000 K, Monte Carlo estimates of the standard deviations of heat capacity, enthalpy and entropy agreed with the analytical values to within 0.49%.

# Research impact statement

The Kitchin Research Group at Carnegie Mellon University uses `pyglenn` to import NASA Glenn data into Differentiable Flowsheets (`difflow`) [@KitchinDifflow]. While the adapter reads molecular weights and enthalpies of formation directly, it samples the NASA-9 heat capacity functions to fit the cubic polynomial required by the flowsheet model. The cubic fit requires its own error assessment because the pilot study reported here used a different polynomial form. For calculations involving real gases, the group obtains critical properties from a separate source.

The accompanying [Labbook](https://profleao.github.io/pyglenn-notebooks/) offers worked examples for teaching, and the [validation guide](https://github.com/ProfLeao/pyglenn/blob/v0.6.0/docs/source/validation.rst) describes how to reproduce the numerical comparisons using the audit script distributed with version 0.6.0 [@Pyglenn060]. The figure generator reads the catalog and Python source from the same working tree so that the curves correspond to the implementation under review.

# AI usage disclosure

The author used DeepSeek V4 Pro to debug early versions of `pyglenn` and DeepSeek V4.1 Flash for subsequent maintenance through version 0.5.3. GPT-6.3 Astra helped automate the most recent scientific investigations and assisted the author in translating Portuguese material into English and drafting the English manuscript.

AI assistance also covered implementation, testing, documentation and figures. The author conceived and planned the mathematical and numerical modeling from the earliest stages of the project, made all core software design decisions, and reviewed, edited and validated all AI-assisted outputs. Numerical results were verified through independent computations.

# Acknowledgements

The author thanks the maintainers of the NASA Glenn and NIST-JANAF thermochemical data collections for making their work publicly available.

# References
