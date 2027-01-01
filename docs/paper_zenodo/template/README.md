# Zenodo manuscript template

Edit `../paper_zenodo.md`. The Markdown file supplies the title, author,
date, abstract and section numbers. Pandoc reads the layout from
`zenodo.latex` and the shared settings from `defaults.yaml`. The Lua
filter allows inline Python signatures to wrap after commas.

## Build a preview

Run the commands from `docs/paper_zenodo/`. The layout was tested with
Pandoc 3.9.0.2 and XeLaTeX from TeX Live 2025. It uses TeX Gyre Termes,
TeX Gyre Heros and Latin Modern Mono.

```powershell
New-Item -ItemType Directory -Force ../build/zenodo | Out-Null
pandoc --defaults=template/defaults.yaml paper_zenodo.md -o ../build/zenodo/preview.pdf
```

## Prepare a new edition

Update the date and abstract in the manuscript. Set the version in the
same YAML header. The example below illustrates the optional fields.

```yaml
software-version: "0.6.0"
keywords: [pyglenn, NASA-9, thermochemistry, Python]
# affiliation: ""
# email: ""
# doi: ""
```

Use a verified DOI for the article. Leave the field out until the record
is available. Check the running title and article type in `defaults.yaml`.
Keep section numbers in the manuscript. Use Markdown table captions and
relative paths for figures. Inspect equations, code, page breaks and PDF
metadata in the preview. After approval, build the distribution copy.

```sh
pandoc --defaults=template/defaults.yaml paper_zenodo.md -o paper.pdf
```

## Layout credit

Adapted from [LaTeX2ε Class File for Computability, published by IOS Press](https://www.overleaf.com/latex/templates/latex2e-class-file-for-computability-published-by-ios-press/snfrknknkkzm)
by Kenneth Rogers and Oliver Parton, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

This adaptation implements the example’s single-column design in the
standard LaTeX article class. It replaces the publisher panel with
manuscript metadata and omits logos, publication notices and journal
identifiers. The source credit applies to the layout. The manuscript
and software retain their own licensing terms.
