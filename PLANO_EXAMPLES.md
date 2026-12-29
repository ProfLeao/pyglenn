# Plano de implementação dos exemplos do pyglenn 0.6.0

## Objetivo e escopo

Ampliar os quatro notebooks existentes e criar três tutoriais independentes.
A meta é demonstrar os 15 métodos públicos de domínio de
`ThermochemicalCalculator`, além do ajuste NASA-9, da construção do catálogo
e da CLI. A contagem exclui conexão e ciclo de vida. Antes da primeira etapa, havia chamadas diretas
a 11 desses métodos. A contagem mede a presença de exemplos, sem avaliar a
cobertura de testes ou de todos os parâmetros.

Manter os tutoriais em inglês, como os atuais, e usar apenas a API pública.
Cada etapa abaixo pode ser revisada separadamente. Preservar os exemplos
existentes e validar cada notebook em um kernel novo antes de avançar.

## Sequência de commits

Cada linha corresponde a um commit manual. Só iniciar a etapa seguinte
depois de conferir o commit anterior em `git log -1`. O primeiro commit
inclui este plano. As duas partes da seção 5 são independentes.

| Ordem | Arquivos | Mensagem de commit |
| --- | --- | --- |
| 1 | Plano e notebooks 01 e 02 | `docs(examples): demonstrate enthalpy changes, dCp/dT and gamma` |
| 2 | Notebook 03 | `docs(examples): compare mixture coefficients and pressure effects` |
| 3 | Notebooks 05 e 02 | `docs(examples): compare analytical and Monte Carlo uncertainty` |
| 4 | Notebook 04 | `docs(examples): compare relative and absolute NASA-9 fits` |
| 5 | Notebook 06 | `docs(examples): rebuild and validate a temporary catalog` |
| 6 | Notebook 07 | `docs(examples): run the database CLI in a temporary directory` |
| 7 | `examples/README.md` e ajustes de integração | `docs(examples): index the seven tutorials and document validation` |

## 1. Propriedades de espécies · prioridade alta

- [x] Em `01_basic_usage.ipynb`, obter a entalpia de formação do CO₂ com
  `calculate_formation_enthalpy` e calcular ΔH de 298,15 a 1000 K com
  `calculate_enthalpy_change`. Distinguir referência de formação e incremento
  sensível, indicando unidades e como tratar um valor de formação ausente.
- [x] Conferir ΔH contra `h_sensible_to` com a mesma referência. Verificar
  também que inverter as temperaturas inverte o sinal de ΔH.
- [x] Em `02_fuel_comparison.ipynb`, acrescentar gráficos de `dcp_dt` e
  `gamma` para os combustíveis gasosos na faixa comum de validade.
  Identificar unidades nos eixos e explicar que γ é adimensional.
- [x] Comparar a derivada com diferenças centrais em pontos interiores de um
  intervalo e verificar γ ≈ 5/3 para argônio gasoso a 300 K. Usar os testes
  de `tests/test_calculator.py` para definir as tolerâncias numéricas.

Os quatro métodos novos têm chamadas diretas com resultados
interpretados. As verificações passam e a coleção alcança 15 de 15 métodos.

## 2. Misturas · prioridade alta

- [x] Em `03_mixture_properties.ipynb`, usar o ar binário já definido para
  comparar `mixture_properties` com a avaliação dos intervalos retornados
  por `mixture_coefficients`. Usar a mesma constante dos gases e base molar.
- [x] Tabular diferenças de Cp, H e S em pontos interiores e imediatamente
  antes e depois de cada fronteira interna. Comparar cada lado com o cálculo
  direto correspondente, sem presumir continuidade perfeita dos dados.
- [x] Comparar `ideal_gas_mixture_properties` a 1 e 2 bar, em Pa, a 500 K.
  Isolar a contribuição da mistura à entropia a 1 bar e a da pressão ao
  passar para 2 bar. Explicar por que as correções entram uma única vez.

A combinação exata reproduz o cálculo direto dentro das tolerâncias
documentadas. Ao dobrar a pressão, Cp e H permanecem constantes e a entropia
molar varia em −R ln 2 para a mesma composição e temperatura.

## 3. Incerteza · prioridade alta

- [x] Criar `05_uncertainty_analysis.ipynb` e incluir um link no notebook 02.
  Distinguir a discrepância frente a Shomate da incerteza dos coeficientes.
  Mostrar como interpretar a ausência de modelo com `model=None`.
- [x] Para O₂ a 800 K, identificar o intervalo ativo e construir um
  `CoefficientModel` normal com covariância sintética, simétrica e
  semidefinida positiva. Explicar ordem, unidades, escalas e origem dos
  parâmetros. Destacar que os valores são didáticos e não experimentais.
- [x] Usar `uncertainty` a temperatura fixa, primeiro com propagação analítica
  e depois com `MonteCarloConfig`. Fixar semente, orçamento e réplicas.
  Comparar os desvios padrão de Cp, H e S e explicar o erro de amostragem.

Uma nova execução no mesmo ambiente reproduz a tabela.
Justificar as tolerâncias pelo erro de amostragem e explicar eventuais
metas de convergência não atingidas. Usar `tests/test_uncertainty.py` como referência.

## 4. Ajustes NASA-9 · prioridade média

- [x] Em `04_fitting.ipynb`, ajustar os mesmos dados com os modos
  `absolute` e `relative` de `fit_nasa9` e `fit_nasa9_multi`. Obter as
  referências absolutas de H e S da espécie e do conjunto usados em cada
  ajuste. Evitar reutilizar âncoras sintéticas no ajuste do catálogo.
- [x] Comparar Cp e incrementos de H e S entre modos. Mostrar os valores
  na referência e os limites laterais na quebra de 1000 K.

O modo relativo zera H e S na referência e o absoluto recupera
as âncoras fornecidas. Verificar a continuidade conforme as garantias de
`tests/test_fitting.py` e informar o erro de ajuste de Cp separadamente.

## 5. Banco de dados e CLI · prioridades média e baixa

- [x] Criar `06_database_management.ipynb`. Localizar o `thermo.inp`
  distribuído via `importlib.resources`, construir um SQLite temporário com
  `ThermoDBBuilder` e executar `get_statistics` e `validate_database` com
  `ThermoDBQuery`. Fechar conexões antes de remover o diretório temporário.
- [x] Comparar as propriedades de uma espécie no banco reconstruído e no
  empacotado. Explicar a opção de mesclagem de duplicatas usada na construção.
- [x] Criar `07_cli_usage.ipynb` com `pyglenn --help`, `build`, `validate`
  e `query`. Usar `subprocess.run` com lista de argumentos e `check=True`.
  Construir um banco temporário próprio, independente do notebook 06.

O banco gerado passa na validação, os comandos retornam sucesso
e nenhum exemplo modifica o catálogo instalado ou exige arquivos de outra sessão.

## 6. Integração e verificação final

- [x] Atualizar `examples/README.md` com os sete tutoriais, dependências,
  objetivos e ordem sugerida. Conferir os extras de instalação em
  `pyproject.toml` e testar em ambiente limpo.
- [x] Editar somente os originais em `examples/`. O Sphinx copia os arquivos
  via `docs/source/conf.py` e inclui todos via `docs/source/examples.md`.
- [x] Executar os sete notebooks sem saídas anteriores e em kernels separados.
  Conferir unidades, legendas, contraste, links e leitura das tabelas no HTML.
  Manter cada célula dentro do limite configurado de 120 segundos.
- [x] Rodar a suíte e gerar a documentação da raiz com os extras de testes,
  exemplos e documentação instalados. Forçar a execução para evitar que
  resultados salvos ocultem falhas.

```sh
python -m pytest
python -m sphinx -E -a -W -b html -D nb_execution_mode=force docs/source docs/build/html
```

- [x] Registrar na revisão os resultados dos testes, da geração do HTML e
  das verificações numéricas. Confirmar que o índice contém sete páginas
  e que o diff não inclui bancos gerados nem cópias da documentação.

### Resultado da verificação

A suíte passou nos dois ambientes com Python 3.12 (155 testes e 28 avisos
em cada execução). A instalação limpa dos extras passou no `pip check`.
O Sphinx executou os sete notebooks e gerou as sete páginas com os links
locais verificados. As verificações de continuidade a 1000 K passaram
nos dois modos de ajuste. A simulação atingiu a meta de 0,5% com 4096
amostras por réplica. O catálogo reconstruído reproduziu os seis valores
de referência do O₂ a 800 e 1500 K.
