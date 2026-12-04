# Análise de Relógios Lógicos

Aplicação Python de linha de comando para analisar históricos de leitura de medidores em arquivos `.xlsx`, classificar cada instalação e gerar um relatório Excel com auditoria, indicadores de leituristas e gráficos.

> **Importante:** a aplicação classifica cada instalação uma única vez. A aba `Casos` contém somente casos que exigem tratamento. As instalações classificadas como `LIBERAR` ficam na aba `Liberar`, e todas as instalações (inclusive as liberadas) aparecem na aba `Auditoria`.

## 1. O que o programa faz

1. Lê a planilha de entrada e valida as colunas obrigatórias.
2. Mantém somente as ML `01`, `03`, `06`, `10`, `11`, `21` e `22`.
3. Agrupa as linhas por `Instalação` e ordena o histórico cronologicamente.
4. Interpreta relógios de 4, 5 e 6 dígitos, incluindo virada regular.
5. Considera verdadeira a leitura de ML `01` somente quando `NtLeit` está vazia. ML `01` com nota preenchida é estimada/não confiável.
6. Para ML `01` com `V100`, usa a leitura da ML `10` do mesmo mês na série de comparação, desde que exista.
7. Aplica as regras de classificação por ordem de prioridade.
8. Se nenhuma regra específica for aplicável, ou se houver conflito/dados insuficientes, classifica como `TRATAMENTO MANUAL`.
9. Gera um `.xlsx` com resultados, auditoria e gráficos.

## 2. Colunas esperadas

O arquivo de entrada deve conter exatamente estes nomes de coluna (espaços antes/depois são removidos):

| Coluna | Uso |
|---|---|
| `Instalação` | Identificador numérico do cliente; não pode estar vazio ou conter letras |
| `Fase` | `MONOFASE`, `BIFASE` ou `TRIFASE` |
| `Dig` | Quantidade de dígitos: `4`, `5` ou `6` |
| `Mês` | Mês (`01` a `12`), `YYYY-MM`, `YYYYMM` ou uma data reconhecível |
| `ML` | Código de leitura; somente os sete códigos autorizados são processados |
| `NtLeit` | Nota de leitura; vazio significa leitura verdadeira para ML 01 |
| `PosMedLd.` | Valor do relógio/leitura, inteiro não negativo |
| `Leiturista` | Código do leiturista; a estatística considera somente códigos com 3 caracteres |

A coluna `Mês` deve permitir distinguir a ordem cronológica. O formato preferível é `YYYY-MM`. Se tiver apenas o número do mês, o programa identifica o início pela maior lacuna circular entre meses e usa a primeira aparição no arquivo como desempate. Em um histórico de 12 meses completos sem ano, a primeira aparição é usada como mês inicial. Para fixar explicitamente a sequência, utilize `--mes-inicial 9` (por exemplo, quando o histórico começa em setembro).

## 3. Regras implementadas

### 3.1 Relógio lógico e consumo

- Para Dig 4, o módulo do contador é `10.000`; para Dig 5, `100.000`; para Dig 6, `1.000.000`.
- Quando a leitura atual é menor que a anterior, é tratada como virada regular: `consumo = (módulo - leitura anterior) + leitura atual`.
- Para intervalos com mais de um mês, o consumo mensal médio do intervalo é a diferença dividida pela quantidade de meses decorridos.
- A série de comparação normal usa ML 01 sem nota. Leituras com qualquer nota preenchida não entram na série verdadeira.
- Se uma ML 01 tiver `V100`, a ML 10 do mesmo mês substitui a ML 01 na série de comparação. Se a ML 10 não existir, o caso será `TRATAMENTO MANUAL`.

### 3.2 Classificações e prioridade

As regras são avaliadas nesta ordem. A primeira regra aplicável encerra a classificação:

1. **IGUALAR ML22** — existe ML 22. É uma regra absoluta depois da validação estrutural.
2. **C161** — nota C161 em ML 01/10. Dig 4 resulta em `TRATAMENTO MANUAL`. Dig 5/6 tenta reconstruir a ML 01 posterior, acrescentando prefixos de módulo até obter leitura crescente e consumo dentro da faixa histórica de 85% a 123% da média. A leitura reconstruída aparece em `Leitura Estimada`. Se não for possível validar, fica `TRATAMENTO MANUAL`.
3. **IGUALAR C151** — C151 em ML 01/10.
4. **IGUALAR P151** — P151 em ML 01/10.
5. **IGUALAR/REFAT - PARADO** — M121 ou M141 em ML 01/10.
6. **ESTIMAR P111** — P111 em apenas um mês.
7. **TRATAMENTO MANUAL** — P111 em mais de um mês.
8. **REFAT 1M** — existe ML 01 estimada entre duas ML 01 verdadeiras separadas por exatamente um mês intermediário.
9. **REFAT MANUAL** — existem ML 01 estimadas entre leituras verdadeiras, sem se encaixar na condição específica de REFAT 1M e mantendo a sequência lógica crescente.
10. **TRATAMENTO MANUAL** — ML 03 sem ML 06 em mês posterior.
11. **B6** — ML 06 é igual/maior que a ML 03 anterior e maior que a ML 01 posterior, considerando a ordem lógica do contador.
12. **TRATAMENTO MANUAL** — existe ML 01 posterior a ML 21.
13. **PÓS ML11** — existe ML 01 posterior a ML 11.
14. **TL34** — todos os consumos mensais entre leituras confiáveis estão entre 0 e o limite da fase.
15. **POSSIVEL TL34** — todos os consumos estão até o limite da fase mais a tolerância, e ao menos um supera o limite normal.
16. **LIBERAR** — último consumo mensal médio entre 0 e 300, ou último consumo dentro de 85% a 123% da média histórica.
17. **TRATAMENTO MANUAL** — fallback obrigatório para qualquer cenário restante.

### 3.3 Limites usados para TL34

O texto de requisito descreve as faixas de fase como `0 ≤ i ≤ 30`, `0 ≤ i ≤ 50` e `0 ≤ i ≤ 100`. O programa interpreta esses números como limites máximos mensais para MONOFASE, BIFASE e TRIFASE, respectivamente.

| Fase | Faixa TL34 | Faixa POSSIVEL TL34 |
|---|---:|---:|
| MONOFASE | 0 a 30 | até 35 |
| BIFASE | 0 a 50 | até 60 |
| TRIFASE | 0 a 100 | até 115 |

Para evitar classificar com base em amostra mínima, TL34/POSSIVEL TL34 exige pelo menos dois intervalos entre leituras confiáveis.

## 4. Política de conflitos e fallback

- Cada instalação recebe exatamente um caso final.
- A prioridade acima é determinística: uma regra posterior não substitui uma regra anterior.
- `IGUALAR ML22` é aplicada antes das regras de nota e de consumo, pois o requisito diz que ML22 será sempre esse caso.
- Dados estruturais inválidos — fase divergente, Dig divergente/inválido, mês inválido ou ML duplicada no mesmo mês — levam diretamente a `TRATAMENTO MANUAL`.
- A ausência de leitura verdadeira, média histórica suficiente para C161 ou evidência para uma regra específica não é resolvida por estimativa silenciosa: leva a `TRATAMENTO MANUAL`.
- O programa não modifica o arquivo de entrada.

## 5. Instalação no Linux

Recomendado Python 3.10 ou superior.

```bash
cd analise_relogios_logicos
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
```

## 6. Execução

Com o comando instalado:

```bash
relogio-logico caminho/entrada.xlsx
```

Definindo nome/local do relatório:

```bash
relogio-logico caminho/entrada.xlsx --output caminho/relatorio.xlsx
```

Quando `Mês` contém somente números de 01 a 12 e o histórico começa em setembro:

```bash
relogio-logico caminho/entrada.xlsx --mes-inicial 9 --output relatorio.xlsx
```

Também é possível executar sem instalar o pacote:

```bash
PYTHONPATH=src python run.py caminho/entrada.xlsx -o relatorio.xlsx
```

O projeto inclui `exemplo_entrada.xlsx` e `saida.xlsx` para uma primeira execução e conferência do formato.

```bash
relogio-logico exemplo_entrada.xlsx --output meu_relatorio.xlsx
```

Ver opções:

```bash
relogio-logico --help
```

## 7. Abas geradas no relatório

| Aba | Conteúdo |
|---|---|
| `Casos` | Somente instalações classificadas para tratamento, com `Instalação`, `Caso` e `Leitura Estimada` |
| `Liberar` | Instalações classificadas como `LIBERAR` |
| `Auditoria` | Todas as instalações, regra acionada, justificativa, fase, Dig, consumo, média e quantidade de leituras reais |
| `Leituristas` | Instalações distintas por código de leiturista, incidência de notas terminadas em zero e percentual |
| `NtLeit final 0` | Frequência dos códigos NtLeit terminados em zero e instalações distintas |
| `Resumo` | Quantidade total, casos de tratamento e liberações, além da contagem por caso |
| `Gráficos` | Gráficos de barras nativos do Excel: instalações por leiturista, incidência de notas final 0 por leiturista e códigos NtLeit final 0 mais usados |
| `Dados considerados` | Linhas de entrada consideradas depois do filtro de ML |

## 8. Testes automatizados

Instale as dependências e execute:

```bash
pytest -q
```

Os testes cobrem virada de contador, reconstrução C161, prioridade de ML22, P111 único/repetido, ML03 sem ML06, REFAT 1M, TL34, fallback manual e estatísticas de leituristas.

## 9. Premissas que merecem validação operacional

Alguns detalhes do processo não estavam matematicamente definidos de forma única no requisito. Para deixar o comportamento explícito e auditável, esta versão adota as premissas abaixo:

1. Qualquer `NtLeit` preenchida em ML 01 significa leitura não verdadeira; portanto, somente campo vazio entra na sequência confiável, com a exceção operacional de V100, que é representada pela ML 10 correspondente e não cria um intervalo estimado para REFAT.
2. Para o cálculo da média, V100 substitui a ML 01 pela ML 10 do mesmo mês.
3. Os limites 30/50/100 são tratados como máximos mensais da fase; as tolerâncias para POSSIVEL TL34 são +5/+10/+15.
4. A plausibilidade é testada pelo consumo mensal médio entre duas leituras confiáveis, comparado à média dos consumos históricos confiáveis, dentro de 85% a 123%.
5. `LIBERAR` por consumo até 300 é aplicado depois das regras específicas (C161, notas, refaturamento, MLs e TL34), para não apagar um caso operacional explícito.
6. `REFAT 1M` significa duas leituras verdadeiras separadas por um mês estimado intermediário (mês de diferença igual a 2).
7. C161 reconstrói a ML 01 seguinte a partir da leitura registrada na linha C161 e só aceita a estimativa se ela produzir consumo plausível com a média disponível antes da ocorrência.

Antes de usar em produção, recomenda-se validar essas interpretações com uma amostra de instalações já tratadas manualmente, principalmente a precedência entre casos simultâneos e os critérios de TL34/REFAT.
