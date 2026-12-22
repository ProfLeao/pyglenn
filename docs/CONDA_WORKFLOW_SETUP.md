# Histórico de publicação Conda

O exemplo abaixo documenta uma automação anterior de envio ao canal
pessoal. O arquivo `.github/workflows/publish-conda.yml` não integra a
candidata 0.6.0. A receita mantida no repositório está em
[meta.yaml](../conda.recipe/meta.yaml). O fluxo de publicação no PyPI
segue o [checklist de release](../RELEASE_CHECKLIST.md).

## Exemplo histórico

```yaml
name: Publish to Anaconda

on:
  push:
    tags:
      - "v*"

jobs:
  build-conda:
    name: Build, ${{ matrix.os }}
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest, macos-latest]
    defaults:
      run:
        shell: bash
    steps:
      - uses: actions/checkout@v4

      - name: Setup miniconda
        uses: conda-incubator/setup-miniconda@v3
        with:
          auto-update-conda: true
          channels: conda-forge
          activate-environment: base

      - name: Install conda-build
        shell: bash -el {0}
        run: |
          conda install -y -c conda-forge conda-build
          conda build --version

      - name: Build conda package
        shell: bash -el {0}
        run: conda build conda.recipe/ --output-folder ./build

      - name: Upload build artifact
        uses: actions/upload-artifact@v4
        with:
          name: conda-package-${{ matrix.os }}
          path: ./build/noarch/*.conda

  publish:
    needs: build-conda
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Download build artifact
        uses: actions/download-artifact@v4
        with:
          name: conda-package-ubuntu-latest
          path: ./dist

      - name: Publish to Anaconda.org
        uses: anaconda/actions/upload-package@v0.3.1
        with:
          token: ${{ secrets.ANACONDA_ORG_TOKEN }}
          channel: prof_reginaldo_leao
          packages: ./dist/*.conda
```

---

## Problemas enfrentados e soluções

### 1. `conda build` não encontrado
Erro: `conda: error: argument COMMAND: invalid choice: 'build'`

Causa: O pacote `conda-build` não vem junto com o `conda`. Precisa ser instalado separadamente.

Solução: Instalar explicitamente com canal `conda-forge`:
```yaml
- name: Install conda-build
  shell: bash -el {0}
  run: |
    conda install -y -c conda-forge conda-build
    conda build --version
```
Também adicionar `activate-environment: base` no `setup-miniconda`.

---

### 2. Action `anaconda/actions@v0` não encontrada
Erro: `Unable to resolve action 'anaconda/actions@v0', unable to find version 'v0'`

Causa: Path incorreto e tag inexistente.

Solução: Usar o path completo com tag específica:
```yaml
uses: anaconda/actions/upload-package@v0.3.1   # ✅ correto
#  anaconda/actions@v0                           # ❌ errado (faltou /upload-package)
#  anaconda/actions/upload-package@v0            # ❌ errado (tag v0 não existe)
```

Tags disponíveis: `v0.1.0`, `v0.1.1`, `v0.2.0`, `v0.2.1`, `v0.2.2`, `v0.2.3`, `v0.3.0`, `v0.3.1`

---

### 3. `--user` não é opção válida no `anaconda upload`
Erro: `No such option: --user`

Causa: O CLI `anaconda` (anaconda-client) não aceita `--user`, o usuário é identificado pelo token.

Solução: Remover `--user` e usar apenas `anaconda upload ./dist/*.conda`.
(Mais tarde substituído pela action oficial, que usa `channel:` em vez de `--user`.)

---

### 4. Token não resolvido (401 Unauthorized)
Erro: `Unauthorized: ('Authorization header was not given', 401)`

Causas identificadas:
- Secret estava em Environment secrets, não em Repository secrets.
  → Environment secrets só são acessíveis se o job declarar `environment:`.
- Token gerado no Anaconda.org estava expirado/inválido.

Solução:
1. Mover o secret `ANACONDA_ORG_TOKEN` para Repository secrets
   (Settings → Secrets and variables → Actions → Repository secrets)
2. Gerar novo token em: https://anaconda.org/prof_reginaldo_leao/settings/access

---

### 5. Gatilhos de publicação

Os problemas de publicação simultânea descritos na configuração antiga
ocorriam quando os dois fluxos respondiam a tags. O workflow atual
`publish-pypi.yml` responde à publicação de uma GitHub Release.
