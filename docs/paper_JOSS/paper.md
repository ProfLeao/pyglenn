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
  - name: Reginaldo G. Leão Jr.
    given-names: Reginaldo G.
    surname: Leão Jr.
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

Engineers use heat capacity data to estimate the energy required to heat a gas. Over a wide temperature range, even a single gas may require several equations. Between 300 and 6,000 K, for example, the NASA Glenn catalog uses two equations for nitrogen, with a change at 1,000 K. In a mixture, the temperatures at which the equations change can differ from one gas to the next.

`pyglenn` calculates molar heat capacity, enthalpy and entropy from NASA-9 polynomials [@McBride2002]. Its catalog covers 2,035 species and 3,795 temperature intervals. For a mixture of known composition, the library combines the equations for the individual components and retains their temperature boundaries. Researchers who need fewer intervals for a process model can fit a simpler representation and measure how much each property changes.

# Statement of need

When two combustion models predict different enthalpies for the same gas at the same temperature, the first step in tracing the discrepancy is to identify the coefficients and reference state used in each calculation. A species name alone may be ambiguous. The NASA Glenn file `thermo.inp` contains repeated records for some substances, and its fixed-width layout assigns meaning to the position of each field. Splitting a line at whitespace can erase an empty field and shift subsequent values into the wrong columns. A reproducible comparison therefore requires a link from the calculated property to the original record.

Researchers fitting their own heat capacity measurements face a related ambiguity. Seven of the nine NASA-9 coefficients describe the temperature dependence of heat capacity. Integration leaves two constants undetermined. In `pyglenn`, specifying enthalpy and entropy at one reference temperature fixes both constants. If only heat capacity data are available, the relative fitting mode yields changes in enthalpy and entropy.

# State of the field

NASA Chemical Equilibrium with Applications (CEA) determines the equilibrium composition of a mixture from the reactants and thermodynamic constraints [@Gordon1994]. Cantera supports NASA-9 polynomials over multiple temperature intervals and couples thermodynamic calculations to chemical kinetics and transport [@Goodwin2025]. Other common applications include evaluating fluid properties from equations of state with CoolProp [@Bell2014] and analyzing thermodynamic cycles with PYroMat [@Martin2022].

For a process model with prescribed composition, the choice of intervals arises during data preparation. Cantera can evaluate the original NASA-9 polynomials. Deciding whether to replace them with a single polynomial also requires locating the source records and measuring the errors introduced on either side of each discarded boundary.

An extension to one simulator would make that simulator a dependency for researchers preparing data for other codes. Keeping catalog preparation and fitting in a separate Python library allows several programs to read the same database. The Julia reader Glenn.jl [@GlennJl], for instance, can use the catalog without invoking Python. Maintaining a separate evaluator does require independent checks of both the transcription of the source file and the numerical evaluation of its polynomials.

# Software design

The database builder parses `thermo.inp` once and stores the records in an embedded SQLite database. Subsequent queries require neither a database server nor another pass through the source file. Each of the 2,085 original blocks retains its dataset identifier and line number. The 39 blocks that contain no polynomial intervals remain available for inspection without adding entries to the set of calculable species.

A shared temperature endpoint can suggest a phase transition. Comparing Gibbs energies at that temperature requires further evidence that the two records describe comparable states. Of 423 candidate pairs in the release audit, 24 met the criteria for evaluation. For the others, the transition interface reports why the comparison was unavailable.

The database stores the gas constant alongside the coefficients. For identical dimensionless inputs, replacing the Glenn value of 8.314510 J/(mol K) with 8.31446261815324 J/(mol K) produces a relative change of about $-5.7$ parts per million in quantities scaled directly by the gas constant.

For a mixture of fixed composition, the calculator restricts the temperature range to the overlap of all component domains and divides it at every boundary within that range. On each resulting interval, the mixture coefficients are $a_{k,\mathrm{mix}} = \sum_i x_i a_{k,i}$, where $x_i$ is the mole fraction of component $i$. The composition and pressure corrections to ideal gas entropy enter separately. This procedure preserves the weighted component polynomials exactly, although the mixture may require more intervals than any one component.

The cost of removing a boundary depends on the property and the temperature range. For a mixture of 79% nitrogen and 21% oxygen by mole, the original polynomials give a heat capacity of 33.1555 J/(mol K) at 1,000 K, where the nitrogen coefficients change (Figure \ref{fig:pilot}a). A single fit from 300 to 6,000 K exceeded the heat capacity tolerance at several temperatures (Figure \ref{fig:pilot}b). The largest absolute error on a separate verification grid was 0.241 J/(mol K).

The pilot study tested four partitions for each of seven compositions. The verification grid sampled both sides of each original boundary. Of the 28 fits, 20 met the tolerances for all three properties. All six multicomponent fits that used one interval from 300 to 6,000 K failed at least one check.

![Molar heat capacity in pyglenn 0.6.0. (a) The colors distinguish the two nitrogen polynomials over the plotted range. (b) Absolute error of the nitrogen–oxygen fit divided by the tolerance of 0.01 J/(mol K) plus 0.001 times the absolute reference heat capacity. Values above the dashed line exceed the tolerance. (c) NASA-9 minus Shomate heat capacity for methane at 10 K increments from 300 to 6,000 K.](figures/figure1.png){#fig:pilot}

# Verification and limits

The release audit reads the coefficient fields independently of the database builder and compares $C_p$ with $dH/dT$ and $T\,dS/dT$. At five temperatures per interval, it checks the evaluator against a 60-digit calculation and against Cantera 3.2.0. With identical coefficients and a common gas constant, the largest absolute difference in enthalpy between `pyglenn` and Cantera was below $10^{-5}$ J/mol across 18,975 evaluations. The comparison measures agreement between implementations. No CEA equilibrium calculation enters the audit.

The comparison with Shomate data tests the effect of changing catalogs. For methane at 6,000 K, the NASA-9 heat capacity exceeds the Shomate value by 39.81 J/(mol K) (Figure \ref{fig:pilot}c). The wider comparison with Shomate data [@Chase1998] covers 18 species and 40 temperature ranges. Sampling 17 temperatures per range gives 680 evaluations, including repeated endpoints.

Differences between catalogs do not establish a probability distribution for the coefficients. The distributed catalog supplies no covariance estimates. When users supply a joint coefficient covariance matrix, `pyglenn` propagates it analytically at fixed temperature. In a synthetic oxygen example at 1,000 K, the Monte Carlo estimates of the standard deviations of heat capacity, enthalpy and entropy agreed with the analytical values to within 0.49%.

# Research impact statement

The Kitchin Research Group at Carnegie Mellon University uses `pyglenn` to import NASA Glenn data into Differentiable Flowsheets (`difflow`) [@KitchinDifflow]. The adapter reads molecular weights and enthalpies of formation directly. For heat capacity, it samples the NASA-9 functions and fits the cubic polynomial that the flowsheet model expects. The group's real gas example draws critical properties from a separate source. The cubic fit requires its own error assessment because the pilot study used a NASA-9 polynomial.

The [Labbook](https://profleao.github.io/pyglenn-notebooks/) provides worked examples for teaching. The [validation guide](https://github.com/ProfLeao/pyglenn/blob/b1e855e5d662f20f076aa773d85558ec75b1bbb1/docs/source/validation.rst) documents the numerical checks. The release, Gibbs and refit modes of the repository's audit script reproduce the comparisons, while the figure generator reads the local catalog and uses the Python source from the same checkout.

# AI usage disclosure

The author used DeepSeek V4 Pro to debug early versions of `pyglenn` and DeepSeek V4.1 Flash for subsequent maintenance through version 0.5.3. GPT-6.3 Astra helped automate the most recent scientific investigations and assisted the author in translating Portuguese material into English and drafting the English manuscript.

AI assistance also covered implementation, testing, documentation and figures. The author conceived and planned the mathematical and numerical modeling from the earliest stages of the project, made all core software design decisions, and reviewed, edited and validated all AI-assisted outputs. Numerical results were verified through independent computations.

# Acknowledgements

The author thanks the maintainers of the NASA Glenn and NIST-JANAF thermochemical data collections for making their work publicly available.

# References
