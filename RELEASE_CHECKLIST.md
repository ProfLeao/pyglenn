# pyglenn release checklist

Prepare the release candidate on `release/vX.Y.Z`. Review it before merging
into `main`. Create the tag and publish the release in separate steps.

## Checks by change type

| Change | Location | Tasks | Checks |
| --- | --- | --- | --- |
| Code | `src/pyglenn/` | Keep type hints and tests up to date | pytest, Ruff, mypy, Sphinx, build |
| Data | `src/pyglenn/data/thermo.inp` | Rebuild the database in two steps | Rebuild checks, `validate_database`, pytest |
| Schema | `builder.py` and `database.py` | Make migrations idempotent, update `validate_database` and document the changes | Rebuild and repopulate the database, pytest, Sphinx |
| Dependencies | `pyproject.toml`, `conda.recipe/meta.yaml` | Keep both files in sync | Build, pytest |
| Python support | `pyproject.toml`, CI, documentation | Update `requires-python`, classifiers, the CI matrix and Ruff’s `target-version` | All CI jobs pass |
| Documentation | `docs/source/`, `examples/` | Maintain notebook sources in `examples/`, apply `avoid-ai-writing` and include a permalink in the blog post | Sphinx with `-W`, writing audit |
| CI | `.github/workflows/` | Validate the YAML and check workflow triggers | Manual review |
| Zenodo paper (major changes only) | `docs/paper_zenodo/` | Update `paper_zenodo.md`, apply `avoid-ai-writing` and regenerate the PDF | Pandoc, XeLaTeX, writing audit |
| Community files | Repository root and `.github/` | Add the file | Commit separately |

## Checks for every release

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy src/pyglenn
.venv\Scripts\python.exe -m sphinx -b html -W docs/source docs/build/html
.venv\Scripts\python.exe -m build --no-isolation
```

## Database rebuild for data or schema changes

```powershell
.venv\Scripts\python.exe scripts\rebuild_database.py
.venv\Scripts\python.exe scripts\populate_uncertainty.py
```

Verify that the database contains 2,035 species, 3,795 temperature intervals
and 3,795 coefficient sets. The second step restores 40 Shomate ranges and
2,035 legacy summaries (18 `nist-janaf` and 2,017 `extrapolated`).
These summaries contain no covariance data.

With Cantera and mpmath installed, run the following checks from the
repository root. Repeat them in an isolated environment with the wheel
installed.

```bash
python docs/audit/audit_code.py --release
python docs/audit/audit_code.py --gibbs
python docs/audit/audit_code.py --refit
```

## Checks for 0.6.2

- [ ] Run `python -m pytest tests/test_species_lookup.py`. Confirm that
  exact, case-sensitive searches by name and phase recover all 2,035 IDs.
  Check that the default search still returns both CO and Co.
- [ ] Run `python docs/audit/audit_code.py` and
  `python docs/audit/error_budget.py` in a temporary checkout to avoid
  replacing tracked reports. Check all seven comparison species and
  18 error summaries. Confirm that CO resolves to carbon monoxide.
- [ ] Confirm the package version in `CITATION.cff` and set the release
  date in the changelog before tagging. Keep the Zenodo citation at 0.6.1
  until a new edition of the paper appears.
- [ ] Compare the wheel's catalog and input data with v0.6.1. Run the
  notebook and distribution checks below for the new version.

## Checks for 0.6.1

- [ ] Compare the installed version, Conda recipe, changelog and quick
  reference. Regenerate both PDFs after editing their sources.
- [ ] Run the full pipeline and execute all seven notebooks in fresh
  kernels with `-D nb_execution_mode=force` on the Sphinx command.
- [ ] Run the covariance regression with the rotated eigenbasis. Compare
  the oxygen example at 1000 K with `--release`, including the sign of
  each deviation. Record NumPy and BLAS versions, seed and sample budget.
- [ ] Check that the wheel contains the same catalog and input data as
  v0.6.0. Review the changelog note about seeded samples before tagging.
- [ ] Record the revision, environments and data sources. Run the test suite
  on Linux with Python 3.10 through 3.14. Install the wheel and repeat the
  tests outside the checkout on Linux with those versions and on Windows
  and macOS with Python 3.14. Confirm the path of the imported module.
  Check the source distribution, wheel, `py.typed` marker, data files and
  CLI. Test a minimal installation with NumPy as the only dependency.
- [ ] Before merging, confirm that the JOSS manuscript and its figure
  generator remain confined to the `paper_JOSS` branch. Review the papers
  separately. Preparing the release candidate does not authorize submission.

## Historical checks for 0.6.0

- [x] Compare the species, intervals and coefficients in the databases
  rebuilt by the CLI and the script. Repeat the import and test rollback.
  Check metadata, foreign keys, duplicate records and compatibility with
  the Julia reader. Use the counts below as the 0.5.3 baseline. Investigate
  any differences before updating the expected counts.
- [x] Record the results of all three verification levels by version and
  domain in `docs/source/validation.rst`. Report CEA file comparisons
  separately from evaluator runs. Check reference values, interval joins,
  temperature-specific discrepancies and calibrated tolerances. Compare
  UQ-1 results with Monte Carlo estimates.

We prepared the candidate on `release/v0.6.0`. The comparison with the
previous database excluded creation and update timestamps. Only `h_298_to_0`
changed in the existing tables. The extension preserves 2,085 original
records, 423 candidate pairs and 40 Shomate ranges. We tested the Glenn.jl
reader with O2, Cr(cr), TiN(L) and Fe(a). Check the full Python matrix in
CI before publishing.

## Release procedure

1. Confirm the candidate branch with `git branch --show-current`.
2. Update the version in `src/pyglenn/__init__.py`, `conda.recipe/meta.yaml`
   and the heading in `docs/cheat_sheet/cheat_sheet.md`.
3. Update `CHANGELOG.md` using the following section order. Start with Added,
   then use Changed, Deprecated, Removed, Fixed and Security.
4. Mark completed items in `docs/FUTURE_IMPROVEMENTS.md` where applicable.
5. Run all release checks. Rebuild the database if the data or schema changed.
6. After review, merge into `main` and rerun the tests. Once approved,
   create an annotated tag on the verified commit with `git tag -a vX.Y.Z -m "..."`.
7. Push the branch and the tag.
8. Verify that the PyPI Trusted Publisher specifies `ProfLeao/pyglenn`,
   the `publish-pypi.yml` workflow and the `pypi` environment. On GitHub,
   restrict that environment to release tags and protect those tags against
   unauthorized creation or modification.
9. Publish a stable GitHub Release for `vX.Y.Z`. Prereleases do not trigger
   the build. The workflow checks that the commit belongs to the history
   of `main` and that both package versions match the tag.
10. Check the wheel, source distribution and their attestations on PyPI.
    If an upload conflicts with an existing file or succeeds only in part,
    compare the SHA-256 hashes with those of the original workflow artifact
    before retrying.

## Maintenance rules

- Never edit `thermo.db` by hand. Use the two-step rebuild.
- Never force-push a tag after publishing the corresponding release on PyPI.
- Edit notebooks in `examples/`. The build generates the copies in
  `docs/source/examples/`.
- Follow the `avoid-ai-writing` skill for prose. Avoid em dashes, inline
  bold text and ASCII boxes.
- Generate the paper PDF from its manuscript with `pandoc` and `xelatex`.
- Update the Zenodo manuscript and PDF only for substantial structural or
  scientific changes, such as a new API, dataset or method. Minor fixes
  and documentation edits require no revision to the paper.
