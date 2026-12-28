# Exemplo de cálculo da mistura de nitrogênio e oxigênio

Os quatro trechos reproduzem o exemplo do [artigo](paper.pt-br-C.md) em uma mesma sessão Python com as classes `ThermochemicalCalculator` e `Mixture` do `pyglenn` 0.6.0 já importadas.

Um exemplo de uso da classe `ThermochemicalCalculator` é o cálculo das propriedades do nitrogênio a 1.000 K, no limite entre dois intervalos de temperatura.

```python
calc = ThermochemicalCalculator()
calc.connect()
n2, = calc.get_available_species("N2", exact_match=True)
gas = calc.calculate_properties(n2.id, 1000)
```

Os atributos `gas.cp` e `gas.s` fornecem a capacidade calorífica e a entropia molares em J/(mol K), enquanto `gas.h_relative` fornece a entalpia molar em J/mol segundo a convenção NASA-9. O intervalo selecionado, de 200 a 1.000 K, consta em `gas.temp_interval`.

Para reproduzir o cálculo do estudo piloto à mesma temperatura, associamos cada espécie à sua fração molar por meio da classe `Mixture`.

```python
o2, = calc.get_available_species("O2", exact_match=True)
mistura = Mixture(((n2.id, 0.79), (o2.id, 0.21)))
prop = calc.mixture_properties(mistura, 1000)
```

A capacidade calorífica molar da mistura, `prop.cp_molar`, é de 33,1555 J/(mol K). Os atributos `prop.h_molar` e `prop.s_molar` fornecem a entalpia e a entropia molares nas mesmas unidades usadas para o nitrogênio puro. Nesse cálculo, a entropia não inclui as correções de mistura e pressão.

Para ajustar um único polinômio NASA-9 à mistura entre 300 e 1.500 K, informamos apenas os extremos da faixa no argumento `breakpoints`.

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
