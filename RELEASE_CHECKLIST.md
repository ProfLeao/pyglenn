# Checklist de atualização do pyglenn

Preparar a candidata em `release/vX.Y.Z`. A revisão precede o merge em
`main`. A criação de tag e a publicação são etapas separadas.

## Tipos de mudança

| Tipo | Onde | Ações | Verificações |
| --- | --- | --- | --- |
| Código | `src/pyglenn/` | manter type hints e testes | pytest, ruff, mypy, sphinx, build |
| Dados | `data/thermo.inp` | rebuild em duas etapas | gates do rebuild, validate_database, pytest |
| Schema | `builder.py` e `database.py` | migração idempotente, atualizar `validate_database`, documentar | rebuild + populate, pytest, sphinx |
| Dependências | `pyproject.toml`, `conda.recipe/meta.yaml` | manter os dois em sincronia | build, pytest |
| Suporte de Python | `pyproject.toml`, CI, docs | `requires-python`, classifiers, matrix, `ruff target-version` | CI verde |
| Documentação | `docs/source/`, `examples/` | fonte única em `examples/`, skill avoid-ai-writing, permalink no blog | sphinx -W, auditoria |
| CI | `.github/workflows/` | validar YAML e revisar gatilhos | revisão manual |
| Paper (só em mudanças grandes) | `docs/paper_zenodo/` | atualizar `paper.md`, aplicar avoid-ai-writing, regenerar PDF | pandoc + xelatex, auditoria |
| Comunidade | raiz e `.github/` | adicionar o arquivo | commit simples |

## Pipeline completo (sempre)

```bash
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy src/pyglenn
.venv\Scripts\python.exe -m sphinx -b html -W docs/source docs/build/html
.venv\Scripts\python.exe -m build --no-isolation
```

## Rebuild do banco (somente para dados ou schema)

```bash
.venv\Scripts\python.exe scripts\rebuild_database.py
.venv\Scripts\python.exe scripts\populate_uncertainty.py
```

Conferir 2.035 espécies, 3.795 intervalos e 3.795 conjuntos de coeficientes.
O segundo passo restaura 40 faixas Shomate e 2.035 resumos históricos
(18 `nist-janaf` e 2.017 `extrapolated`). Esses resumos não fornecem
covariâncias.

Com Cantera e mpmath disponíveis, executar as verificações a partir da
raiz e repetir na instalação isolada do wheel.

```bash
python docs/audit/audit_code.py --release
python docs/audit/audit_code.py --gibbs
python docs/audit/audit_code.py --refit
```

## Verificação adicional da candidata 0.6.0

- [ ] Registrar revisão, ambientes e fontes. Rodar a suíte em Python
  3.10–3.14 no Linux e repetir os testes com o wheel instalado fora do
  checkout nessas versões no Linux e em 3.14 no Windows e no macOS,
  confirmando o caminho do módulo importado. Conferir sdist, wheel,
  `py.typed`, dados e CLI. Verificar instalação básica apenas com NumPy.
- [x] Comparar a reconstrução da CLI com a do script por espécie, intervalo
  e coeficientes. Repetir importação, testar reversão e verificar metadados,
  chaves estrangeiras, registros repetidos e leitura pelo consumidor Julia.
  As contagens abaixo são a referência 0.5.3. Investigar qualquer mudança
  antes de atualizar as contagens esperadas.
- [x] Registrar resultados dos três níveis de verificação por versão e
  domínio em `docs/source/validation.rst`. Distinguir comparação de arquivos
  CEA de execução do avaliador. Conferir referências, junções, discrepâncias
  por temperatura, tolerâncias calibradas e UQ-1 contra Monte Carlo.
- [ ] Antes do merge, confirmar que o manuscrito JOSS e seu gerador de
  figuras estão restritos ao branch `paper_JOSS`. A revisão dos artigos
  segue em tarefa independente. A candidata não autoriza submissão.

A candidata foi preparada em `release/v0.6.0`. A comparação com a base
anterior excluiu os horários de criação e atualização. Somente o campo
`h_298_to_0` mudou nas tabelas anteriores. A extensão preserva 2.085
registros originais, 423 pares candidatos e 40 faixas Shomate.
O leitor Glenn.jl foi verificado com O2, Cr(cr), TiN(L) e Fe(a).
Conferir a matriz Python completa na CI antes da publicação.

## Procedimento de release

1. Confirmar o branch da candidata com `git branch --show-current`.
2. Bump de versão em `src/pyglenn/__init__.py`, `conda.recipe/meta.yaml` e no
   badge do `docs/cheat_sheet/cheat_sheet.md`.
3. Atualizar `CHANGELOG.md` na ordem Added, Changed, Deprecated, Removed,
   Fixed, Security.
4. Marcar itens concluídos em `docs/FUTURE_IMPROVEMENTS.md`, quando houver.
5. Rodar o pipeline completo (e o rebuild do banco, se aplicável).
6. Após a revisão, integrar em `main`, repetir os testes e, com aprovação,
   criar a tag anotada no commit verificado com `git tag -a vX.Y.Z -m "..."`.
7. Fazer push do branch e da tag.
8. Conferir o Trusted Publisher no PyPI para `ProfLeao/pyglenn`, workflow
   `publish-pypi.yml` e ambiente `pypi`. No GitHub, restringir esse ambiente
   às tags de release e proteger a criação e alteração dessas tags.
9. Publicar a GitHub Release estável para a tag `vX.Y.Z`. Pré-releases não
   iniciam o build. O workflow verifica se o commit pertence ao histórico
   de `main` e se a versão dos dois pacotes coincide com a tag.
10. Conferir no PyPI o wheel, o pacote fonte e os respectivos atestados.
    Se houver conflito ou envio parcial, comparar os hashes SHA-256 com
    os do artefato original da execução antes de tentar novo envio.

## Atenções

- Nunca edite `thermo.db` à mão; use o rebuild em duas etapas.
- Nunca faça force-push de uma tag que já foi publicada no PyPI.
- Edite os notebooks em `examples/`, nunca as cópias de
  `docs/source/examples/` (geradas no build).
- Textos seguem a skill `avoid-ai-writing`: sem travessões, sem negrito
  inline e sem caixas ASCII em prosa.
- O PDF do paper é gerado com `pandoc` e `xelatex` a partir do manuscrito correspondente.
- Atualize o paper do Zenodo (e o PDF) apenas quando a versão trouxer
  mudanças estruturais ou científicas relevantes: nova API, novo dataset ou
  novo método. Correções pontuais e ajustes de documentação não exigem nova
  atualização do paper.
