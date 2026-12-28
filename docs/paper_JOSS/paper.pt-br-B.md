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
  - name: Reginaldo G. Leão Jr.
    given-names: Reginaldo G.
    surname: Leão Jr.
    orcid: 0000-0002-3596-2256
    corresponding: true
    affiliation: 1
affiliations:
  - name: Instituto Federal de Educação, Ciência e Tecnologia de Minas Gerais (IFMG), Arcos, Brasil
    index: 1
    ror: 0553w5c95
date: 22 de dezembro de 2026
bibliography: paper.pt-br-B.bib
---

# Resumo

O `pyglenn` é uma biblioteca Python que calcula a capacidade calorífica, a entalpia e a entropia molares a partir de polinômios NASA-9 [@McBride2002]. Seu catálogo abrange 2.035 espécies e 3.795 intervalos de temperatura. Para estimar a energia necessária para aquecer um gás, por exemplo, pode ser preciso representar sua capacidade calorífica por várias equações.

Para misturas de composição fixa, o `pyglenn` combina os polinômios dos componentes segundo suas frações molares, preservando os intervalos de validade de cada polinômio.

A biblioteca permite ainda ajustar polinômios a dados de capacidade calorífica e reduzir o número de intervalos, quantificando o erro de cada propriedade em uma malha independente de temperaturas. Com esses recursos, engenheiros e pesquisadores podem incorporar dados termoquímicos a balanços de energia e simulações de processos.

# Justificativa

O principal objetivo do `pyglenn` é automatizar a consulta a catálogos termoquímicos, dispensando a leitura manual de cada coeficiente. Para calcular a entalpia de um gás, a biblioteca seleciona os coeficientes NASA-9 válidos para a espécie e a temperatura informadas. O arquivo `thermo.inp` do catálogo NASA Glenn, principal fonte de dados do pacote, contém vários registros para algumas substâncias. Como o formato Fortran define campos de largura fixa, separá-los por espaços pode deslocar coeficientes e alterar as propriedades calculadas. Se dois modelos termoquímicos fornecerem entalpias distintas para o mesmo gás à mesma temperatura, o utilizador pode conferir os coeficientes e o estado de referência nos registros originais do banco de dados do `pyglenn`.

Pesquisadores e engenheiros também podem usar o `pyglenn` para ajustar polinômios NASA-9 às próprias medições de capacidade calorífica. Essas medições permitem determinar sete coeficientes, mas as duas constantes de integração exigem valores de entalpia e entropia a uma temperatura de referência. Na ausência desses valores, o ajuste relativo fornece as variações de entalpia e entropia. Quando o utilizador fornece a matriz de covariância dos coeficientes, a biblioteca propaga as incertezas, permitindo avaliar se a precisão das propriedades calculadas atende às exigências da aplicação.

# Estado da arte

O cálculo do equilíbrio químico e a simulação de sistemas reativos estão entre as principais aplicações da termoquímica computacional. O programa Chemical Equilibrium with Applications (CEA) da NASA determina a composição de equilíbrio a partir dos reagentes e das restrições termodinâmicas [@Gordon1994]. O Cantera utiliza polinômios NASA-9 em vários intervalos de temperatura e integra termodinâmica, cinética química e transporte [@Goodwin2025]. Já o CoolProp calcula propriedades de fluidos por meio de equações de estado [@Bell2014], enquanto o PYroMat permite analisar ciclos termodinâmicos [@Martin2022].

Quando um simulador aceita apenas um polinômio para uma mistura de composição fixa, surge uma questão comum a essas aplicações. Conhecer a composição de equilíbrio pelo CEA ou calcular propriedades com o Cantera, o CoolProp ou o PYroMat não basta para determinar quanto se perde em precisão ao substituir vários intervalos de temperatura por um só.

O `pyglenn` quantifica essa perda antes da simulação. A biblioteca combina os polinômios NASA-9 ponderados pelas respectivas frações molares e compara o novo ajuste com a representação original, avaliando os erros no cálculo da capacidade calorífica, entalpia e entropia em ambos os lados de cada limite eliminado. Com o pacote embarcado e o NumPy como única dependência numérica, a ferramenta simplifica a integração da solução em implementações computacionais próprias e permite automatizar essas verificações em scripts Python sem instalar um simulador específico.

# Projeto do software

O `pyglenn` é distribuído com o banco de dados SQLite `thermo.db` pronto para uso e com o arquivo de origem `thermo.inp`, que permite reconstruí-lo. Essa estratégia dispensa a instalação de um servidor e a leitura do arquivo de origem a cada consulta. Cada um dos 2.085 blocos do `thermo.inp` reúne as linhas que descrevem uma espécie em determinada fase. O banco conserva, por bloco, o identificador do conjunto de dados e o número da linha inicial. Existem ainda 39 blocos sem intervalos polinomiais permanecem disponíveis para consulta, embora não permitam calcular propriedades.

Um limite de temperatura comum a dois intervalos pode indicar uma transição de fase. Nesse caso, a comparação das energias de Gibbs exige evidências de que os registros descrevem estados comparáveis. Na auditoria, apenas 24 dos 423 pares de registros associados a possíveis transições de fase atenderam aos critérios de comparação. Para os demais, a interface de transições informa o motivo da exclusão.

Para reproduzir a convenção da NASA Glenn, o `pyglenn` armazena a constante dos gases junto aos coeficientes. Mantidos os mesmos valores adimensionais, substituir 8,314510 J/(mol K) por 8,31446261815324 J/(mol K) reduz em cerca de 5,7 partes por milhão o valor absoluto das propriedades diretamente proporcionais a essa constante.

Já para as misturas de composição fixa, o módulo de cálculo restringe a faixa de temperaturas à interseção dos domínios de todos os componentes e a subdivide em cada limite interno dos intervalos dos componentes. Em cada intervalo resultante, os coeficientes das misturas são $a_{k,\mathrm{mix}} = \sum_i x_i a_{k,i}$, em que $x_i$ é a fração molar do componente $i$. As correções de composição e pressão para a entropia de uma mistura de gases ideais entram separadamente no cálculo. Esse procedimento preserva exatamente a soma ponderada dos polinômios dos componentes, embora a mistura possa exigir mais intervalos do que qualquer componente isolado.

O custo de eliminar um limite depende da propriedade e da faixa de temperaturas. Para uma mistura com 79% de nitrogênio e 21% de oxigênio em base molar, por exemplo, os polinômios originais fornecem uma capacidade calorífica de 33,1555 J/(mol K) a 1.000 K, temperatura em que mudam os coeficientes do nitrogênio (Figura \ref{fig:pilot}a). Um único ajuste de 300 a 6.000 K excedeu a tolerância para a capacidade calorífica em várias temperaturas (Figura \ref{fig:pilot}b). O maior erro absoluto em uma malha de verificação independente foi de 0,241 J/(mol K).

O estudo piloto testou quatro partições para sete composições diferentes. A malha de verificação incluiu pontos de ambos os lados de cada limite original. Dos 28 ajustes, 20 atenderam às tolerâncias para as três propriedades. Os seis ajustes de misturas multicomponentes com um único intervalo de 300 a 6.000 K falharam em pelo menos uma verificação.

![Capacidade calorífica molar no pyglenn 0.6.0. (a) As cores distinguem os dois polinômios do nitrogênio na faixa representada. (b) Erro absoluto do ajuste da mistura de nitrogênio e oxigênio dividido pela tolerância de 0,01 J/(mol K) acrescida de 0,001 vezes o valor absoluto da capacidade calorífica de referência. Os valores acima da linha tracejada excedem a tolerância. (c) Capacidade calorífica do metano calculada com NASA-9 menos a calculada com a equação de Shomate, em incrementos de 10 K de 300 a 6.000 K.](figures/figure1.pt-BR.png){#fig:pilot}

# Verificação e limites

A auditoria da versão lê os campos dos coeficientes de forma independente do construtor do banco de dados e compara $C_p$ com $dH/dT$ e $T\,dS/dT$. Em cinco temperaturas por intervalo, a auditoria compara os resultados do avaliador com os de um cálculo com precisão de 60 dígitos e com os do Cantera 3.2.0. Com coeficientes idênticos e a mesma constante dos gases, a maior diferença absoluta de entalpia entre o `pyglenn` e o Cantera ficou abaixo de $10^{-5}$ J/mol nas 18.975 avaliações. A comparação mede a concordância entre as implementações. A auditoria não inclui cálculos de equilíbrio com o CEA.

A comparação com os dados de Shomate testa o efeito da troca de catálogo. Para o metano a 6.000 K, a capacidade calorífica calculada com NASA-9 supera o valor de Shomate em 39,81 J/(mol K) (Figura \ref{fig:pilot}c). A comparação mais abrangente com os dados de Shomate [@Chase1998] cobre 18 espécies e 40 faixas de temperatura. A amostragem de 17 temperaturas por faixa resulta em 680 avaliações, incluindo os extremos repetidos.

As diferenças entre catálogos não estabelecem uma distribuição de probabilidade para os coeficientes. O catálogo distribuído não fornece estimativas de covariância. Quando o usuário fornece uma matriz de covariância conjunta dos coeficientes, o `pyglenn` a propaga analiticamente a uma temperatura fixa. Em um exemplo sintético com oxigênio a 1.000 K, as estimativas de Monte Carlo dos desvios padrão da capacidade calorífica, da entalpia e da entropia diferiram dos valores analíticos em no máximo 0,49%.

# Impacto na pesquisa

O Kitchin Research Group da Carnegie Mellon University usa o `pyglenn` para importar dados da NASA Glenn para o Differentiable Flowsheets (`difflow`) [@KitchinDifflow]. O adaptador lê diretamente as massas moleculares e as entalpias de formação. Para a capacidade calorífica, o adaptador amostra as funções NASA-9 e ajusta o polinômio cúbico exigido pelo modelo do fluxograma de processo. No exemplo do grupo para gases reais, as propriedades críticas provêm de outra fonte. O ajuste cúbico requer uma avaliação própria do erro porque o estudo piloto usou um polinômio NASA-9.

O [Labbook](https://profleao.github.io/pyglenn-notebooks/) apresenta exemplos resolvidos para fins didáticos. O [guia de validação](https://github.com/ProfLeao/pyglenn/blob/b1e855e5d662f20f076aa773d85558ec75b1bbb1/docs/source/validation.rst) documenta as verificações numéricas. Os modos `release`, `gibbs` e `refit` do script de auditoria do repositório reproduzem as comparações, enquanto o gerador da figura lê o catálogo local e usa o código-fonte Python da mesma cópia de trabalho.

# Declaração de uso de IA

O autor usou o DeepSeek V4 Pro na depuração das primeiras versões do `pyglenn` e o DeepSeek V4.1 Flash na manutenção posterior até a versão 0.5.3. O GPT-6.3 Astra ajudou a automatizar as investigações científicas mais recentes e auxiliou o autor na tradução de material do português para o inglês e na redação do manuscrito em inglês.

A assistência de IA também abrangeu a implementação, os testes, a documentação e a elaboração das figuras. O autor concebeu e planejou a modelagem matemática e numérica desde as etapas iniciais do projeto, tomou todas as decisões centrais de projeto do software e revisou, editou e validou todo o material produzido com auxílio de IA. Os resultados numéricos foram verificados por meio de cálculos independentes.

# Agradecimentos

O autor agradece aos responsáveis pelas coletâneas de dados termoquímicos da NASA Glenn e do NIST-JANAF por disponibilizarem publicamente seu trabalho.

# Referências
