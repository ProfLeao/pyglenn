---
title: 'pyglenn: Uma biblioteca Python para o cálculo de propriedades termoquímicas e o ajuste de polinômios NASA-9'
tags:
  - Python
  - termoquímica
  - termodinâmica
  - polinômios da NASA
  - combustão
  - SQLite
authors:
  - given-names: Reginaldo G.
    surname: Leão Jr.
    orcid: 0000-0002-3596-2256
    corresponding: true
    affiliation: 1
affiliations:
  - name: Instituto Federal de Educação, Ciência e Tecnologia de Minas Gerais (IFMG), Arcos, Brasil
    index: 1
    ror: 0553w5c95
date: 22 de dezembro de 2026
bibliography: paper.bib
---

# Resumo

O `pyglenn` é uma biblioteca Python para o cálculo de propriedades termoquímicas e o ajuste de equações que descrevem como essas propriedades variam com a temperatura. Engenheiros podem usá-la para estimar a energia necessária para aquecer uma corrente de processo ou calcular as entalpias dos reagentes e dos produtos em um balanço de energia de uma câmara de combustão. Conhecida a composição de uma mistura gasosa, podem também examinar como sua entropia varia com a temperatura e a pressão.

A biblioteca calcula a capacidade calorífica, a entalpia e a entropia molares a partir de polinômios NASA-9 [@McBride2002] para 2.035 espécies nas fases gasosa, líquida e sólida, distribuídas por 3.795 intervalos de temperatura. Os pesquisadores podem consultar o catálogo pela linha de comando, incorporar os cálculos a modelos em Python ou ajustar novos polinômios às próprias medições de capacidade calorífica. Para misturas de composição fixa, podem avaliar com que precisão uma equação mais simples reproduz as propriedades da mistura na faixa de temperaturas de um processo.

# Justificativa

Ao dimensionar um trocador de calor para gases de exaustão, o engenheiro de processos pode estimar a taxa de recuperação de calor a partir da vazão mássica dos gases e da diferença de entalpia específica entre a entrada e a saída. Para comparar condições de operação, é preciso repetir o cálculo para diferentes temperaturas e composições dos gases, mantendo a mesma referência de entalpia.

O catálogo da NASA Glenn fornece os coeficientes para esses cálculos, mas a temperatura em que um conjunto de coeficientes dá lugar a outro pode variar de uma espécie para outra. Um modelo que combina vários gases deve levar em conta cada uma dessas mudanças na faixa de operação. O `pyglenn` constrói as equações da mistura a partir das frações molares e mantém o vínculo com os registros originais do arquivo `thermo.inp`, o que permite rastrear a origem de uma discrepância no balanço de energia até os dados usados para cada componente.

No trabalho experimental, surge um problema complementar quando os pesquisadores precisam converter medições de capacidade calorífica em equações que um simulador possa utilizar. Sete dos nove coeficientes dos polinômios NASA-9 descrevem a dependência da capacidade calorífica em relação à temperatura, restando duas constantes de integração que as medições, por si sós, não permitem determinar. Os pesquisadores podem fornecer a entalpia e a entropia a uma temperatura de referência para fixar ambas as constantes ou usar o modo de ajuste relativo quando precisam apenas das variações dessas propriedades.

# Estado da arte

O programa Chemical Equilibrium with Applications (CEA) da NASA determina a composição de equilíbrio de uma mistura a partir dos reagentes e das restrições termodinâmicas [@Gordon1994]. Em aplicações que vão do cálculo de propriedades de fluidos à análise de ciclos termodinâmicos, os pesquisadores podem recorrer às equações de estado do CoolProp [@Bell2014] e aos modelos de propriedades do PYroMat [@Martin2022].

Para quem trabalha com coeficientes NASA-9, dois pacotes Python permitem uma comparação mais direta. O Thermopy lê um catálogo em XML e calcula as propriedades termodinâmicas de compostos individuais [@Thermopy], enquanto o Cantera representa cada espécie por uma sequência de intervalos de temperatura, cada qual com seus nove coeficientes [@Goodwin2025]. Como o Cantera permite avaliar essas funções independentemente do cálculo de um escoamento reativo, pode-se usá-lo para verificar os resultados numéricos de outra implementação.

A diferença fica evidente quando um simulador de processos aceita apenas um polinômio para uma faixa de temperaturas que abrange vários intervalos. Ao preparar os dados de entrada, o pesquisador precisa identificar quais registros originais se aplicam de cada lado de um limite e quanto se perderia em exatidão ao eliminá-lo. Como a variação de entalpia depende da integral da capacidade calorífica, o efeito de um erro local de ajuste sobre o balanço de energia depende da extensão da faixa de temperaturas em que esse erro persiste.

Para avaliar esses erros, é preciso ter acesso aos registros originais mesmo depois que o modelo reduzido elimina os limites entre os intervalos. Se a comparação fosse implementada em um único simulador, os usuários de outros códigos teriam de instalá-lo apenas para preparar os dados de entrada. Ao reunir o catálogo e as rotinas de ajuste em uma biblioteca Python independente, o `pyglenn` permite aos pesquisadores testar várias partições com base nos mesmos registros antes de escolher os coeficientes para determinado simulador. Manter uma biblioteca independente exige verificar tanto a conversão do catálogo quanto a implementação numérica dos polinômios.

# Projeto do software

O construtor do banco de dados lê o arquivo `thermo.inp` uma única vez e armazena seu conteúdo em um banco de dados SQLite embarcado, o que permite consultas sucessivas sem a necessidade de um servidor de banco de dados ou de uma nova leitura do arquivo. Cada um dos 2.085 blocos originais conserva o identificador do conjunto de dados e o número da linha de origem, inclusive os 39 blocos que os pesquisadores podem consultar embora não contenham intervalos polinomiais para o cálculo de propriedades.

A preservação dos registros individuais é importante quando duas fases compartilham um limite de temperatura, pois a coincidência dos limites, por si só, é insuficiente para estabelecer se as energias de Gibbs das duas fases podem ser comparadas nessa temperatura. Dos 423 pares candidatos identificados na auditoria da versão, 24 atenderam aos critérios de avaliação. Para cada um dos demais pares, a interface de transições informa por que a comparação não estava disponível.

A escolha da constante dos gases também afeta as comparações entre implementações, mesmo quando ambas leem coeficientes idênticos. A substituição do valor da NASA Glenn de 8,314510 J/(mol K) por 8,31446261815324 J/(mol K) produz uma variação relativa de cerca de $-5{,}7$ partes por milhão nas grandezas dimensionalizadas por multiplicação direta pela constante dos gases. Armazenar a constante junto aos coeficientes permite que outros programas de leitura do banco de dados reproduzam a convenção original.

Para uma mistura de composição fixa, o módulo de cálculo determina a faixa de temperaturas comum a todos os componentes e a subdivide nos pontos em que mudam os coeficientes de pelo menos um deles. Em cada intervalo resultante, os coeficientes da mistura são $a_{k,\mathrm{mix}} = \sum_i x_i a_{k,i}$, em que $x_i$ é a fração molar do componente $i$. O módulo aplica separadamente as correções de composição e pressão à entropia de uma mistura de gases ideais. Embora a mistura possa exigir mais intervalos do que qualquer componente isolado, essa construção preserva exatamente a soma dos polinômios originais ponderada pelas frações molares.

Para uma mistura com 79% de nitrogênio e 21% de oxigênio em base molar, os polinômios originais fornecem uma capacidade calorífica de 33,1555 J/(mol K) a 1.000 K, temperatura em que mudam os coeficientes do nitrogênio (Figura \ref{fig:pilot}a). O ajuste de um único polinômio de 300 a 6.000 K introduziu um erro absoluto máximo de 0,241 J/(mol K) na capacidade calorífica, medido em uma malha de verificação independente, e excedeu a tolerância em várias temperaturas (Figura \ref{fig:pilot}b).

O estudo piloto comparou quatro partições para cada uma das sete composições e, durante a verificação, amostrou pontos de ambos os lados de cada limite original. Embora 20 dos 28 ajustes tenham atendido às tolerâncias para as três propriedades, os seis ajustes de misturas multicomponentes que cobriram toda a faixa de temperaturas em um único intervalo falharam em pelo menos uma verificação.

![Capacidade calorífica molar no pyglenn 0.6.0. (a) As cores distinguem os dois polinômios do nitrogênio na faixa representada. (b) O erro absoluto do ajuste da mistura de nitrogênio e oxigênio excede a tolerância sempre que a razão representada no gráfico fica acima da linha tracejada. A tolerância é de 0,01 J/(mol K) mais 0,001 vezes o valor absoluto da capacidade calorífica de referência. (c) Capacidade calorífica do metano calculada com NASA-9 menos a calculada com a equação de Shomate, em incrementos de 10 K de 300 a 6.000 K.](figures/figure1.pt-BR.png){#fig:pilot}

Um exemplo de uso da classe `ThermochemicalCalculator` é o cálculo das propriedades do nitrogênio a 1.000 K, temperatura em que mudam os coeficientes da Figura \ref{fig:pilot}a.

```python
calc = ThermochemicalCalculator()
calc.connect()
n2, = calc.get_available_species("N2", exact_match=True)
gas = calc.calculate_properties(n2.id, 1000)
```

Os atributos `gas.cp` e `gas.s` fornecem a capacidade calorífica e a entropia molares em J/(mol K), enquanto `gas.h_relative` fornece a entalpia molar em J/mol segundo a convenção NASA-9. O intervalo selecionado, de 200 a 1.000 K, consta em `gas.temp_interval`.

Para reproduzir o cálculo da mistura do estudo piloto à mesma temperatura, a classe `Mixture` associa cada espécie à sua fração molar.

```python
o2, = calc.get_available_species("O2", exact_match=True)
mistura = Mixture(((n2.id, 0.79), (o2.id, 0.21)))
prop = calc.mixture_properties(mistura, 1000)
```

A capacidade calorífica molar da mistura, `prop.cp_molar`, é de 33,1555 J/(mol K). Os atributos `prop.h_molar` e `prop.s_molar` fornecem a entalpia e a entropia molares nas mesmas unidades usadas para o nitrogênio puro. Nesse cálculo, a entropia não inclui as correções de mistura e pressão.

Para ajustar um único polinômio NASA-9 à mistura entre 300 e 1.500 K, o método `mixture_coefficients` recebe apenas os extremos da faixa de temperaturas.

```python
ajuste = calc.mixture_coefficients(mistura, breakpoints=[300, 1500])
calc.close()
```

O valor `refit` de `ajuste.method` indica que a eliminação do limite de 1.000 K exigiu um novo ajuste, cujos nove coeficientes estão em `ajuste.coefficients[0]`.

Para avaliar o efeito dessa simplificação sobre a capacidade calorífica, podem-se consultar os erros calculados na malha de verificação.

```python
erro_maximo = ajuste.max_absolute_error["cp"]
rmse = ajuste.rmse["cp"]
```

O atributo `max_absolute_error` fornece o maior erro absoluto observado, e `rmse`, a raiz do erro quadrático médio. Para a capacidade calorífica, os valores são de 0,0121 e 0,0020 J/(mol K), respectivamente. As chaves `h` e `s` dão acesso aos mesmos indicadores para a entalpia e a entropia.

# Verificação e limites

A auditoria ((do pacote)) lê os campos dos coeficientes de forma independente do construtor do banco de dados e compara $C_p$ com $dH/dT$ e $T\,dS/dT$. Em cinco temperaturas por intervalo, a auditoria compara os resultados do avaliador com os de um cálculo com precisão de 60 dígitos e com os do Cantera 3.2.0. Com coeficientes idênticos e a mesma constante dos gases, a maior diferença absoluta de entalpia entre o `pyglenn` e o Cantera ficou abaixo de $10^{-5}$ J/mol nas 18.975 avaliações. Essas verificações medem a concordância entre as implementações das equações polinomiais sem executar o programa de cálculo de equilíbrio do CEA.

A auditoria do pacote compara os resultados dos polinômios NASA-9 com os da equação de Shomate, cujos coeficientes provêm do NIST Chemistry WebBook [@NISTWebBook; @Chase1998]. A análise abrange 18 espécies e 40 faixas de temperatura. Os 17 pontos por faixa totalizam 680 avaliações, com os extremos comuns contados duas vezes. Os principais resultados das validações podem ser encontrados na própria documentação do pacote.

# Impacto na pesquisa

O Kitchin Research Group da Carnegie Mellon University usa o `pyglenn` para importar dados da NASA Glenn para o Differentiable Flowsheets (`difflow`) [@KitchinDifflow]. Enquanto as massas moleculares e as entalpias de formação são lidas diretamente, o adaptador amostra as funções de capacidade calorífica NASA-9 para ajustar o polinômio cúbico exigido pelo modelo do fluxograma de processo. O ajuste cúbico requer uma avaliação própria do erro porque o estudo piloto aqui descrito empregou outra forma polinomial. Nos cálculos com gases reais, o grupo obtém as propriedades críticas de uma fonte distinta.

Em Julia, o [Glenn.jl](https://github.com/ProfLeao/Glenn.jl), desenvolvido a partir do `pyglenn`, permite consultar diretamente o banco de dados gerado pela biblioteca Python. Por meio dessa interface, o [Clapeyron.jl](https://github.com/ClapeyronThermo/Clapeyron.jl/blob/master/HISTORY.md) obtém os coeficientes NASA-9 que emprega em seu modelo de gás ideal `GlennJL`.

O [Labbook](https://profleao.github.io/pyglenn-notebooks/) que acompanha a biblioteca apresenta exemplos resolvidos para fins didáticos, e o [guia de validação](https://github.com/ProfLeao/pyglenn/blob/v0.6.0/docs/source/validation.rst) descreve como reproduzir as comparações numéricas com o script de auditoria distribuído com a versão 0.6.0 [@Pyglenn060]. O gerador da figura usa o catálogo e o código-fonte Python da mesma cópia de trabalho do repositório para que as curvas correspondam à implementação em análise. 

# Declaração de uso de IA

O autor usou o DeepSeek V4 Pro na depuração das primeiras versões do `pyglenn` e o DeepSeek V4.1 Flash na manutenção posterior até a versão 0.5.3. O GPT-6.3 Astra ajudou a automatizar as investigações científicas mais recentes e auxiliou o autor na tradução de material do português para o inglês e na redação do manuscrito em inglês.

A assistência de IA também abrangeu a implementação dos testes, a revisão da documentação e a elaboração das figuras. O autor concebeu e planejou a modelagem matemática e numérica desde as etapas iniciais do projeto, tomou todas as decisões centrais de projeto do software,  revisou  e validou todo o material produzido. Os resultados numéricos foram verificados por meio de cálculos independentes e paralelos.

# Agradecimentos

O autor agradece aos responsáveis pelas coletâneas de dados termoquímicos da NASA Glenn e do NIST-JANAF pela disponibilização publicamente dos dados.

# Referências
