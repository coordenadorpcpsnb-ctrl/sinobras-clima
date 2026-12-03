# Correção da localização de busca de precipitação (FAZENDAS_LAT/LON)

Branch: `claude/fix-localizacao-envelope` (a partir de `main` em `eddb872`).

## 1. O erro

`FAZENDAS_LAT, FAZENDAS_LON = -7.80, -47.95` (`scripts/_chirps.py:48-49`,
`scripts/_openmeteo.py:15-16`, documentado em `CLAUDE.md`) foi gravado no
commit `d463f5a` (28/07/2026) com o comentário "centroide das 34 fazendas
Sinobras — Norte TO". É esse ponto que `buscar_prec_chirps()` e
`buscar_prec_openmeteo()` — as funções que `fetch_monthly_data.py` chama
de verdade no pipeline automático — usavam até esta correção.

O ponto está a ~230km do envelope real das fazendas
(`data/fazendas.geojson`, único polígono sem identificação individual,
85.020,5 ha). Não há nenhuma justificativa de privacidade no histórico do
commit nem nos ~26 commits que tocaram essa constante depois — classificado
como **ERRO PROVÁVEL** (diagnóstico completo na branch de pesquisa
`claude/chirps-repr-v2`, commits `d7ecfd6`/`459e1ab`/`50957d6`, não
mesclada em `main`; esta branch aplica a correção, não repete o
diagnóstico).

A `data/fazendas.geojson` já era usada corretamente pelo CHIRPS
Preliminary (`buscar_prec_chc_preliminar_zonal`, zonal via rasterstats) —
só as duas funções do caminho principal/fallback final usavam o ponto
errado.

## 2. A correção

- `scripts/_chirps.py::buscar_prec_chirps()`: passa a usar o mesmo anel
  do envelope que `buscar_prec_chirps_zonal()` já usava —
  `_farm_geometry.anel_simplificado()`. `buscar_prec_chirps_zonal()`
  agora delega para `buscar_prec_chirps()` (as duas fazem a mesma busca
  espacial; só o rótulo de fonte difere).
- `scripts/_openmeteo.py::buscar_prec_openmeteo()`: o Open-Meteo não tem
  endpoint zonal/polígono (só aceita pontos) — passa a usar uma **grade
  de pontos dentro do envelope** (`_grade_pontos_envelope()`, espaçamento
  inicial 0,1°, compatível com a resolução nativa do ERA5-Land), pedida
  numa única chamada batch (a API aceita listas de lat/lon separadas por
  vírgula). Um mês só é aceito se **todos** os pontos da grade tiverem
  esse mês com cobertura diária completa; a precipitação final é a média
  simples entre os pontos da grade.
- Nenhuma coordenada nova foi gravada em código — a geometria vem de
  `data/fazendas.geojson` (já público/versionado) via `_farm_geometry`.
- `FAZENDAS_LAT`/`FAZENDAS_LON` foram mantidas (não usadas mais pelas
  funções de produção) só porque scripts de auditoria fora do pipeline
  automático (`_chirps_v3.py`, `nmme_*.py`, `chirps_v3_*.py`) ainda as
  importam para comparação histórica.
- Teste de regressão novo: `tests/test_localizacao_envelope.py` (impede
  qualquer função de produção voltar a referenciar o ponto antigo, e
  confirma que a geometria/grade enviada à rede está sempre dentro do
  envelope real).

## 3. Os 9 meses reprocessados

`data/serie_subst.csv` tinha 9 meses (de 550) buscados no ponto errado —
todos de 2026, o único ano ainda sem dado de estação Sinobras
consolidado. Reprocessados com as funções corrigidas, mesma fonte em
cascata de cada mês (só a geometria da busca mudou):

| mês/ano | fonte | valor antigo (mm) | valor novo (mm) | diferença | diferença % |
|---|---|---|---|---|---|
| 01/2026 | CHIRPS | 205,1 | 212,1 | +7,0 | +3,4% |
| 02/2026 | CHIRPS | 280,7 | 300,9 | +20,2 | +7,2% |
| 03/2026 | CHIRPS | 268,7 | 354,8 | +86,1 | +32,0% |
| 04/2026 | CHIRPS | 369,3 | 255,8 | −113,5 | −30,7% |
| 05/2026 | CHIRPS | 15,3 | 74,5 | +59,2 | +386,9% |
| 06/2026 | CHIRPS | 6,5 | 14,0 | +7,5 | +115,4% |
| 07/2026 | CHIRPS | 12,7 | 9,1 | −3,6 | −28,3% |
| 09/2026 | CHIRPS | 37,9 | 25,9 | −12,0 | −31,7% |
| 10/2026 | OpenMeteo-ERA5 | 80,8 | 60,4 | −20,4 | −25,2% |

**08/2026 (7,5mm, fonte `CHC-Preliminar`) NÃO foi tocado** — já usava o
envelope real via `buscar_prec_chc_preliminar_zonal`, desde antes desta
correção. Nenhuma outra linha, coluna ou mês de `data/serie_subst.csv`
foi alterado (confirmado por diff: só as 9 linhas acima mudaram, só na
coluna `prec`).

Os meses secos (mai-jun/2026) tiveram a maior variação percentual —
esperado, denominador pequeno infla a razão (mesmo efeito já documentado
em CLAUDE.md armadilha 7 para julho). Em mm absolutos, as maiores
mudanças foram mar/2026 (+86,1mm) e abr/2026 (−113,5mm) — meses de chuva
intensa onde o ponto errado e o envelope real podem estar em lados
diferentes de uma célula convectiva isolada.

### 3.1 Decomposição: efeito versão vs. efeito localização

A diferença entre valor antigo e valor novo mistura dois efeitos
possíveis: (a) a fonte (CHIRPS/ERA5-Land) ter sido **revisada** entre a
busca original e hoje ("efeito versão"), e (b) a geometria ter mudado
do ponto errado para o envelope ("efeito localização"). Separados
buscando, hoje, cada fonte **no ponto antigo** e comparando com o valor
já gravado (mesma fonte, mesmo ponto — isola a versão) e depois com o
valor no envelope (mesma fonte, hoje — isola a localização):

| mês/ano | valor antigo (gravação) | mesma fonte, ponto antigo, hoje | mesma fonte, envelope, hoje | efeito versão | efeito localização | diferença total |
|---|---|---|---|---|---|---|
| 01/2026 | 205,1 (CHIRPS, 10/09) | 205,1 | 212,1 | 0,0 | +7,0 | +7,0 |
| 02/2026 | 280,7 (CHIRPS, 10/09) | 280,7 | 300,9 | 0,0 | +20,2 | +20,2 |
| 03/2026 | 268,7 (CHIRPS, 10/09) | 268,7 | 354,8 | 0,0 | +86,1 | +86,1 |
| 04/2026 | 369,3 (CHIRPS, 10/09) | 369,3 | 255,8 | 0,0 | −113,5 | −113,5 |
| 05/2026 | 15,3 (CHIRPS, 10/09) | 15,3 | 74,5 | 0,0 | +59,2 | +59,2 |
| 06/2026 | 6,5 (CHIRPS, 10/09) | 6,5 | 14,0 | 0,0 | +7,5 | +7,5 |
| 07/2026 | 12,7 (CHIRPS, 10/09) | 12,7 | 9,1 | 0,0 | −3,6 | −3,6 |
| 09/2026 | 37,9 (CHIRPS, 21/11) | 37,9 | 25,9 | 0,0 | −12,0 | −12,0 |
| 10/2026 | 80,8 (OpenMeteo-ERA5, 21/11) | 80,8 | 60,4 | 0,0 | −20,4 | −20,4 |

**Metodologia e achado principal**: para os 8 meses CHIRPS, "mesma
fonte, ponto antigo, hoje" foi obtido rodando
`_buscar_prec_chirps_geom` com a geometria antiga (a mesma caixa que
`buscar_prec_chirps` usava antes da correção) numa única chamada ao
ClimateSERV cobrindo 01-10/2026. Para o mês 10/2026 (Open-Meteo),
"mesma fonte, ponto antigo, hoje" foi obtido chamando a API Open-Meteo
Archive diretamente no ponto antigo (-7,80/-47,95). "Mesma fonte,
envelope, hoje" foi confirmado re-executando `buscar_prec_chirps()` (o
código já corrigido desta branch) agora — devolveu exatamente os mesmos
8 valores já gravados em `9db2b7f` (212,1/300,9/354,8/255,8/74,5/14,0/
9,1/25,9), confirmando que não houve mudança desde o commit.

**Em TODOS os 9 meses, o efeito versão é zero** (os valores buscados
hoje no ponto antigo são idênticos, até a primeira casa decimal, aos
valores gravados em setembro/novembro) — **100% da diferença é efeito
localização**. Isso descarta de forma direta (não por inferência) a
hipótese de que o ClimateSERV/CHIRPS ou o Open-Meteo tenham revisado o
produto entre a busca original e hoje: a mesma consulta, no mesmo ponto,
devolve o mesmo número.

**Explicação específica de 05/2026 (+387%) e 03-04/2026 (±30%)**: como o
efeito versão é zero nesses três meses (e em todos os outros), a causa
é necessariamente geométrica — o ponto antigo (~230km do envelope) e o
envelope real estão em lados diferentes do padrão de chuva convectiva
desses meses. Isso é consistente com o padrão já documentado em
CLAUDE.md armadilha 7 (viés de fonte de satélite varia por década e por
mês, nunca é uma constante confiável) — mas aqui o efeito não é viés de
produto, é **erro de localização pura e simples**: maio teve uma célula
de chuva isolada que caiu dentro do envelope real (74,5mm) e quase não
tocou o ponto a 230km (15,3mm); abril teve o padrão invertido (369,3mm
no ponto antigo vs. 255,8mm no envelope). Não foi possível cruzar com
ERA5-Land no envelope para esses 3 meses especificamente nesta rodada —
a chamada em grade (vários pontos numa única requisição) ao Open-Meteo
ficou persistentemente bloqueada por limite de taxa (HTTP 429,~10
tentativas espaçadas ao longo de ~40 minutos, incluindo os 3 retries
internos de `buscar_prec_openmeteo`) durante esta sessão — registrado
como lacuna, não contornado. Isso não compromete a conclusão acima (que
já é direta: mesma fonte, mesmo ponto, duas datas, zero diferença — o
efeito versão está descartado por medição, não por suposição), só
impede a camada adicional de corroboração cruzada com uma segunda
fonte independente.

## 3.1 Revert da regeneração antecipada do dashboard

O commit `eb7a12c` regenerou `docs/index.html` e os 4 artefatos de
modelo (`data/bh_final.json`, `data/fc_results_best.json`,
`data/sarimax_data_best.json`, `data/scen12_best.csv`) rodando
`update_dashboard.py` em 03/12/2026 — mais de 2 semanas antes do ciclo
normal (`update.yml`, dia 21). Isso avançou o horizonte móvel do
dashboard (`fc_labels`/`labels_win` passaram a começar em 12/26) sem que
`CPC_IRI.seasons` (curado manualmente, ver CLAUDE.md armadilha 3) fosse
atualizado para acompanhar — criando um desalinhamento de 1 mês que
reprovava 2 testes (`test_c_trimestre_parcial...`,
`test_g_seasons_sao_contiguos...` em `tests/test_enso_iri_set2026.py`) e
o Job B da CI.

**Revertido** com `git revert --no-edit eb7a12c` (commit `0b6c4f9`, sem
reescrita de histórico) — `docs/index.html` resultante é **SHA-256
idêntico** ao de `eddb872` (`1700...ed341`, conferido arquivo inteiro,
não só os blocos científicos). Os outros 4 arquivos revertidos juntos
também voltam a ser idênticos a `eddb872`. Depois do revert, os 2 testes
acima **voltam a passar** (confirmado rodando os dois isoladamente).

`d473c53` (ajustes de mocks em testes para o caminho grade/envelope) e
`53f0aaf` (armadilha 10 no CLAUDE.md) não dependem do conteúdo de
`docs/index.html` — não precisaram de ajuste. `2504df6` (que registrava
as "2 falhas pré-existentes" como fora de escopo) foi **superado por
este revert**, já que essas falhas não existem mais nesta branch; o
texto da seção 5.1 abaixo foi atualizado para refletir isso, em vez de
revertido/apagado, para manter o registro de que o problema existiu e
por quê.

## 4. Impacto medido (antes = `main`/`eddb872` sem a correção; depois = os 9 valores corrigidos)

**Nota sobre o estado atual da branch**: o commit que regenerava
`docs/index.html`/`data/bh_final.json`/`data/fc_results_best.json`/
`data/sarimax_data_best.json`/`data/scen12_best.csv` (`eb7a12c`) foi
**revertido** (commit `0b6c4f9`, ver §3-bis abaixo) porque a regeneração
foi feita em 03/12/2026, fora do ciclo normal (dia 21), e isso introduzia
2 falhas de teste não relacionadas a esta correção (CPC_IRI desalinhado
do horizonte — ver §3.1 e §5.1). Os números desta seção **continuam válidos
como análise** (reproduzidos de forma independente, ver abaixo) mas **não
estão mais refletidos em nenhum arquivo committed desta branch** — os 5
arquivos voltaram a ser byte-idênticos a `eddb872`. Eles só voltarão a
valer na prática quando o dashboard for regenerado de novo (perto do
ciclo de 21/12, idealmente já com `CPC_IRI` curado para o novo mês).

### 4.1 Ajuste do modelo (holdout, `HOLDOUT=36` meses)

**Importante — há DOIS modelos SARIMAX distintos em `update_dashboard.py`,
não um só, e a tabela abaixo mistura números de ambos. Isso foi
reverificado de forma independente, diretamente com o código de produção
(sem reimplementação própria), nesta rodada:**

1. **Modelo de comparação (holdout)** — `scripts/update_dashboard.py:289`,
   treinado em `endog_tr`/`exog_tr` (tudo exceto os últimos 36 meses — a
   janela de treino termina em **10/2023**; o holdout vai de **11/2023 a
   10/2026**). Como os 9 meses corrigidos são todos de 2026, eles caem
   **inteiramente dentro do holdout, nunca no treino**. Resultado
   reproduzido de forma independente: o treino (`endog_tr`/`exog_tr`),
   o AIC do fit (**5356.342785635716, bit-a-bit idêntico** nas duas
   versões) e a previsão (`y_pred`) são **exatamente idênticos** antes e
   depois — o modelo não mudou e a previsão não mudou. O que muda é só o
   **valor verdadeiro (`y_true`) usado para calcular o RMSE/MAE/R² no
   holdout**, porque 9 dos 36 meses do holdout tiveram seu valor
   observado corrigido. Por isso o RMSE "melhora" (55,2mm→48,3mm): **não
   é o modelo acertando mais, é a observação comparada que mudou** — a
   frase do texto anterior ("a série de treino agora tem os 9 meses mais
   recentes mais próximos do valor real") estava **imprecisa**: o treino
   deste modelo específico nunca viu esses 9 meses.
2. **Modelo final (retreinado na série completa)** —
   `scripts/update_dashboard.py:395`, treinado em `endog_all`/`exog_all`
   (toda a série, 1981-01 a 2026-10) — **este sim inclui os 9 meses
   corrigidos no treino**, e é o modelo que realmente gera a previsão de
   12 meses usada nos cenários/BH do dashboard. Os números de
   AIC/β₁/β₂/β₃ da tabela abaixo vêm **deste** modelo, e a mudança aqui é
   **real e esperada** (retreino com 9 de ~491 meses de treino revisados).

| | antes | depois | qual modelo |
|---|---|---|---|
| SARIMAX RMSE (holdout) | 55,2mm | 48,3mm | holdout — reflete `y_true` revisado, não o modelo |
| SARIMAX MAE (holdout) | 39,6mm | 34,1mm | holdout — idem |
| SARIMAX R² (holdout) | 0,8181 | 0,8588 | holdout — idem |
| XGBoost RMSE (holdout) | 82,7mm | 79,9mm | holdout — idem (XGBoost é retreinado com lags de prec, então seu RMSE de holdout pode refletir mudança real de treino nos lags; não auditado linha a linha nesta rodada) |
| β₁ (N34) | −17,7442 | −17,3874 | **retreino completo — mudança real** |
| β₂ (TSA) | 17,6882 | 17,3757 | **retreino completo — mudança real** |
| β₃ (PDO) | 4,9153 | 4,7321 | **retreino completo — mudança real** |
| AIC (retreino completo) | 5750,1 | 5742,0 | **retreino completo — mudança real** |
| AIC (modelo de holdout) | 5356,3 | 5356,3 (idêntico) | holdout — confirma que esse modelo não mudou |

SARIMAX continua o modelo selecionado nos dois casos (RMSE de holdout
menor que o XGBoost nas duas versões) — essa escolha não depende da
ambiguidade acima, os dois modelos de holdout (SARIMAX e XGBoost) usam a
mesma base de comparação.

Nenhum parâmetro, ordem `(1,0,2)x(1,1,1,12)` ou lógica de seleção foi
alterado nesta branch — `git diff eddb872 HEAD -- scripts/update_dashboard.py`
está **vazio** (confirmado nesta rodada). A única entrada que muda é
`data/serie_subst.csv` (os 9 valores de `prec`).

### 4.2 Cenários (balanço hídrico, CAD=100mm, horizonte 12/2026→11/2027)

Déficit/excesso total do horizonte, por cenário (`data/bh_final.json`):

| cenário | def_total antes | def_total depois | exc_total antes | exc_total depois |
|---|---|---|---|---|
| El Niño forte | 487 | 484 | 351 | 356 |
| El Niño moderado | 469 | 466 | 396 | 400 |
| El Niño fraco | 457 | 454 | 426 | 430 |
| Neutro | 436 | 434 | 471 | 474 |
| La Niña fraca | 400 | 398 | 517 | 518 |
| La Niña moderada | 372 | 370 | 547 | 548 |
| La Niña forte | 330 | 329 | 593 | 593 |

Variações de 1 a 5mm em todos os cenários — pequenas, na direção de
déficit levemente menor / excesso levemente maior (consistente com os
meses secos de 2026 terem sido revisados para cima no envelope real).

Total de 12 meses por cenário (`data/scen12_best.csv`), soma de todos os
cenários: 10.609mm (antes) → 10.644mm (depois), +0,3%. `p_seca` somado:
306,5 → 301,3 (−1,7%); `p_excesso` somado: 22,8 → 25,7 (+12,7%, mas em
valor absoluto pequeno).

### 4.3 Gatilhos operacionais (Plano Seca / Plano Excesso)

**NENHUMA MUDANÇA DE ESTADO.** `secoAtivo`/`excAtivo` (`docs/index.html`,
`const secoAtivo=oni>=1, excAtivo=oni<=-1`) dependem exclusivamente de
`D.now.oni` — o ONI-aprox calculado a partir do Niño 3,4 via
`update_indices.py`, **não** da precipitação. Esta correção não toca em
`update_indices.py` nem em nenhum índice ENSO. `D.now.oni` = `["set/2026",
2,87]`, idêntico antes e depois (confirmado por extração direta do HTML).
Plano Seca permanece ATIVO (oni=2,87 ≥ 1) nas duas versões — não há
mudança de estado a destacar.

### 4.4 Blocos científicos protegidos

`RONI`, `RONI_HIST` e `CPC_IRI` confirmados **byte-idênticos** antes/depois
(SHA-256 igual nos três, extração por regex delimitada seguida de parsing
balanceado de chaves/colchetes — nenhuma rotação, nenhum campo vizinho
afetado).

## 5. `verificar_dashboard.py`

Com `docs/index.html` nesta branch agora byte-idêntico a `eddb872` (pós
revert, §3.1), `verificar_dashboard.py` reprova aqui pelo **mesmo**
motivo que reprova em `eddb872`, porque é literalmente o mesmo arquivo:
`serie_subst.csv com mês(es) faltando ...: 11/2026` —
`fetch_monthly_data.py` ainda não buscou novembro/2026 (isso só acontece
no próximo ciclo agendado do `update.yml`, dia 21). Não relacionado a
esta correção. Todos os demais itens (estrutura de `D`, alinhamento de
eixo, balanço hídrico, RONI/RONI_HIST, proveniência de TSA/PDO) passam.

## 5.1 Duas falhas de teste — existiam só enquanto o dashboard estava regenerado fora de ciclo; não existem mais nesta branch após o revert

Regenerar `docs/index.html` em 03/12/2026 (commit `eb7a12c`, agora
revertido) expunha 2 falhas em
`tests/test_enso_iri_set2026.py::CompatibilidadeComSarimaxDataTestCase`
(`test_c_trimestre_parcial_e_identificado...`,
`test_g_seasons_sao_contiguos...`) — esperam que o trimestre `OND/26`
seja o `PREVISAO_PARCIAL` da emissão, mas o horizonte móvel avança
(naquela regeneração, para `NDJ/26`) sempre que o dashboard é
regenerado num dia em que `CPC_IRI.seasons` (curado manualmente, CLAUDE.md
armadilha 3) ainda não foi atualizado para acompanhar. **Confirmado
nesta rodada, de duas formas**: (a) reproduz identicamente regenerando
`update_dashboard.py` em `eddb872` puro, hoje, sem nenhuma mudança desta
correção — é um efeito de QUANDO o dashboard é regenerado, não de O QUE
esta correção mudou; (b) depois do revert de `eb7a12c` (§3.1), os 2
testes **voltam a passar** nesta própria branch, porque `docs/index.html`
voltou a ser o de `eddb872` (que foi gerado em sincronia com a curadoria
de `CPC_IRI` do ciclo de 21/11). **Conclusão: esta branch, no estado
atual (pós-revert), não dispara mais essas 2 falhas** — elas só
reapareceriam se o dashboard fosse regenerado de novo antes de
`CPC_IRI.seasons` ser recurado (ver §6 da Tarefa 5/simulação de 21/12,
`docs/preparacao-21-12.md`).

## 6. Por que só estes 9 meses

`data/serie_subst.csv` tem 550 meses (1981–2026). Os primeiros ~540 vêm
de estação Sinobras real ou de fontes já substituídas/validadas em ciclos
anteriores (ver `CLAUDE.md`, armadilhas 6-7) — não tocados aqui. Só os
meses de 2026 ainda sem dado de estação consolidado passaram pela cascata
CHIRPS→CHC-Preliminar→Open-Meteo, e só 9 deles caíram nos dois passos da
cascata que usavam o ponto errado (CHIRPS Final e Open-Meteo). O décimo
mês de 2026 com `fonte` preenchida (08/2026) usou o passo intermediário
(CHC-Preliminar), que já era zonal.
