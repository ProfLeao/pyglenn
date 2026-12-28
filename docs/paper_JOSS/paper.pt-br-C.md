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
bibliography: paper.pt-br-C.bib
---

# Resumo

O `pyglenn` é uma biblioteca Python que calcula a capacidade calorífica, a entalpia e a entropia molares a partir de polinômios NASA-9 [@McBride2002]. Seu catálogo abrange 2.035 espécies nas fases gasosa, líquida e sólida e 3.795 intervalos de temperatura. Para estimar a energia necessária para aquecer um gás, por exemplo, pode ser preciso representar sua capacidade calorífica por várias equações.

Em uma mistura, a temperatura de mudança de equação pode variar de um componente para outro. Para misturas de composição fixa, o `pyglenn` combina os polinômios dos componentes segundo suas frações molares e preserva os intervalos de validade de cada polinômio.

A biblioteca permite ainda ajustar polinômios a dados de capacidade calorífica e reduzir o número de intervalos, quantificando o erro de cada propriedade em uma malha independente de temperaturas. Com esses recursos, engenheiros e pesquisadores podem incorporar dados termoquímicos a balanços de energia e simulações de processos.

# Justificativa

Ao dimensionar um trocador de calor para gases de exaustão, o engenheiro pode estimar a potência térmica recuperada a partir da vazão mássica dos gases e da diferença de entalpia específica entre a entrada e a saída. Comparar condições de operação exige repetir esse cálculo para diferentes temperaturas e composições, mantendo a mesma referência de entalpia.

O `pyglenn` automatiza a consulta ao catálogo da NASA Glenn, principal fonte de dados do pacote. Para calcular a entalpia de um gás, a biblioteca seleciona os coeficientes válidos para a espécie e a temperatura informadas. O arquivo `thermo.inp` contém vários registros para algumas substâncias e segue um formato Fortran de largura fixa, no qual a separação dos campos por espaços pode deslocar coeficientes para colunas incorretas. Se dois modelos termoquímicos fornecerem entalpias distintas para o mesmo gás à mesma temperatura, o utilizador pode conferir os coeficientes e o estado de referência nos registros originais.

Pesquisadores que ajustam polinômios NASA-9 às próprias medições de capacidade calorífica podem determinar sete dos nove coeficientes. Para fixar as duas constantes de integração, precisam fornecer a entalpia e a entropia a uma temperatura de referência. Na ausência desses dados, o ajuste relativo fornece as variações de entalpia e entropia. Para avaliar se a precisão atende às exigências da aplicação, o utilizador pode fornecer a matriz de covariância dos coeficientes e propagar as incertezas a temperatura fixa. O catálogo distribuído não inclui essas estimativas de covariância.

# Estado da arte

O cálculo do equilíbrio químico e a simulação de sistemas reativos estão entre as principais aplicações da termoquímica computacional. O programa Chemical Equilibrium with Applications (CEA) da NASA determina a composição de equilíbrio a partir dos reagentes e das restrições termodinâmicas [@Gordon1994]. Já o CoolProp calcula propriedades de fluidos por meio de equações de estado [@Bell2014], enquanto o PYroMat permite analisar ciclos termodinâmicos [@Martin2022].

Para quem trabalha com polinômios NASA-9 em Python, o Thermopy e o Cantera oferecem uma comparação mais direta. O Thermopy lê um catálogo em XML e calcula as propriedades de compostos individuais [@Thermopy]. O Cantera representa cada espécie por vários intervalos de temperatura e permite avaliar as propriedades termodinâmicas tanto isoladamente quanto em cálculos de cinética química e transporte [@Goodwin2025].

Quando um simulador aceita apenas um polinômio para uma mistura de composição fixa, o pesquisador precisa decidir se pode eliminar os limites entre intervalos sem comprometer o balanço de energia. Como a variação de entalpia corresponde à integral da capacidade calorífica a pressão constante, mesmo um pequeno erro de ajuste pode se acumular ao longo de uma faixa extensa de temperaturas.

O `pyglenn` quantifica essa perda antes da simulação. A biblioteca combina os polinômios NASA-9 ponderados pelas respectivas frações molares e compara o novo ajuste com essa representação de referência, avaliando os erros de cada propriedade em ambos os lados dos limites eliminados. Incorporar essa análise a um simulador específico obrigaria os utilizadores de outros códigos a instalá-lo apenas para preparar os dados. Com o catálogo SQLite embarcado e o NumPy como única dependência numérica, o `pyglenn` permite automatizar essas verificações em scripts próprios.

# Projeto do software

O `pyglenn` é distribuído com o banco de dados SQLite `thermo.db` pronto para uso e com o arquivo de origem `thermo.inp`, que permite reconstruí-lo. Essa estratégia dispensa a instalação de um servidor e a leitura do arquivo a cada consulta. Cada um dos 2.085 blocos do `thermo.inp` reúne as linhas que descrevem uma espécie em determinada fase. O banco conserva o identificador do conjunto de dados e o número da linha inicial de cada bloco. Os 39 blocos sem intervalos polinomiais permanecem disponíveis para consulta, embora não permitam calcular propriedades.

Um limite de temperatura comum a dois intervalos pode indicar uma transição de fase. Nesse caso, a comparação das energias de Gibbs exige evidências de que os registros descrevem estados comparáveis. Na auditoria, apenas 24 dos 423 pares de registros associados a possíveis transições de fase atenderam aos critérios de comparação. Para os demais, a interface de transições informa o motivo da exclusão.

Para reproduzir a convenção da NASA Glenn, o `pyglenn` armazena a constante dos gases junto aos coeficientes. Mantidos os mesmos valores adimensionais, substituir 8,314510 J/(mol K) pelo valor atual de 8,31446261815324 J/(mol K) reduz em cerca de 5,7 partes por milhão o valor absoluto das propriedades diretamente proporcionais a essa constante.

Já para as misturas de composição fixa, o módulo de cálculo determina a faixa de temperaturas comum a todos os componentes e a subdivide nos pontos em que mudam os coeficientes de pelo menos um deles. Em cada intervalo resultante, os coeficientes da mistura são $a_{k,\mathrm{mix}} = \sum_i x_i a_{k,i}$, em que $x_i$ é a fração molar do componente $i$. As correções de composição e pressão para a entropia de uma mistura de gases ideais entram separadamente no cálculo.

O efeito de eliminar um limite depende da propriedade e da faixa de temperaturas. Para uma mistura com 79% de nitrogênio e 21% de oxigênio em base molar, por exemplo, os polinômios originais fornecem uma capacidade calorífica de 33,1555 J/(mol K) a 1.000 K, temperatura em que mudam os coeficientes do nitrogênio (Figura \ref{fig:pilot}a). Entre 300 e 1.500 K, um único polinômio atendeu às tolerâncias das três propriedades, com erro absoluto máximo de 0,0121 J/(mol K) na capacidade calorífica. Ao estender o ajuste até 6.000 K, esse erro atingiu 0,241 J/(mol K) e excedeu a tolerância em várias temperaturas (Figura \ref{fig:pilot}b).

O estudo piloto comparou quatro partições para cada uma das sete composições. Dos 28 ajustes, 20 atenderam às tolerâncias das três propriedades na malha de verificação independente. Os seis ajustes de misturas multicomponentes com um único intervalo de 300 a 6.000 K falharam em pelo menos uma verificação.

![Capacidade calorífica molar no pyglenn 0.6.0. (a) As cores distinguem os dois polinômios do nitrogênio. (b) Razão entre o erro absoluto do ajuste da mistura e a tolerância de 0,01 J/(mol K) mais 0,001 vezes o valor absoluto de $C_p$ de referência. Acima da linha tracejada, o erro excede a tolerância. (c) Diferença entre os valores de $C_p$ do metano (NASA-9 menos Shomate) de 300 a 6.000 K, em incrementos de 10 K.](figures/figure1.pt-BR.png){#fig:pilot}

# Verificação e limites

A auditoria do pacote lê os coeficientes diretamente do arquivo de origem, independentemente do construtor do banco de dados, e compara $C_p$ com $dH/dT$ e $T\,dS/dT$. Em cinco temperaturas por intervalo, verifica os resultados do `pyglenn` com cálculos de 60 dígitos de precisão e com o Cantera 3.2.0. Com os mesmos coeficientes e a mesma constante dos gases, a maior diferença absoluta de entalpia em relação ao Cantera ficou abaixo de $10^{-5}$ J/mol nas 18.975 avaliações. Essa comparação verifica a concordância entre implementações sem executar o cálculo de equilíbrio do CEA.

A comparação com a equação de Shomate usa coeficientes do NIST Chemistry WebBook [@NISTWebBook; @Chase1998]. Na Figura \ref{fig:pilot}c, a diferença de capacidade calorífica do metano é calculada a cada 10 K. Já a auditoria abrange 18 espécies e amostra 17 temperaturas em cada uma das 40 faixas, totalizando 680 avaliações, com os extremos comuns contados duas vezes. O [guia de validação](https://github.com/ProfLeao/pyglenn/blob/v0.6.0/docs/source/validation.rst#L31-L69) apresenta as diferenças absolutas máximas por fase e faixa de temperatura.

# Impacto na pesquisa

O Kitchin Research Group da Carnegie Mellon University usa o `pyglenn` para importar dados da NASA Glenn para o Differentiable Flowsheets (`difflow`) [@KitchinDifflow]. O adaptador lê diretamente as massas molares e as entalpias de formação, enquanto os valores de capacidade calorífica amostrados com o `pyglenn` servem de base para o ajuste cúbico exigido pelo simulador. Esse ajuste requer uma avaliação própria do erro, pois o estudo piloto empregou outra forma polinomial. Para gases reais, o grupo obtém as propriedades críticas de outra fonte.

Em Julia, o Glenn.jl [@GlennJl], desenvolvido a partir do `pyglenn`, permite consultar diretamente o banco de dados gerado pela biblioteca Python. Por meio dessa interface, o Clapeyron.jl [@Clapeyron2022] obtém os coeficientes NASA-9 que emprega em seu [modelo de gás ideal GlennJL](https://github.com/ClapeyronThermo/Clapeyron.jl/blob/master/HISTORY.md).

O [Labbook](https://profleao.github.io/pyglenn-notebooks/) reúne exemplos resolvidos para fins didáticos. O [script de auditoria](https://github.com/ProfLeao/pyglenn/blob/v0.6.0/docs/audit/audit_code.py) da versão 0.6.0 [@Pyglenn060] permite reproduzir as comparações numéricas.

# Declaração de uso de IA

O autor usou o DeepSeek V4 Pro na depuração das primeiras versões do `pyglenn` e o DeepSeek V4.1 Flash na manutenção posterior até a versão 0.5.3. O GPT-6.3 Astra auxiliou na automação das investigações científicas mais recentes, na tradução do português para o inglês e na redação do manuscrito em inglês.

A assistência de IA também abrangeu a implementação do software e dos testes, a revisão da documentação e a elaboração das figuras. O autor concebeu e planejou a modelagem matemática e numérica desde as primeiras versões, tomou as decisões centrais de projeto e revisou, editou e validou todo o material produzido com auxílio de IA. Os resultados numéricos foram verificados por cálculos independentes.

# Agradecimentos

O autor agradece aos responsáveis pelas coletâneas termoquímicas da NASA Glenn e do NIST-JANAF por disponibilizarem publicamente os dados.

# Referências
