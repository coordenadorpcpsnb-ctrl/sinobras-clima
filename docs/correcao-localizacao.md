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

## 4. Impacto medido (antes = `main`/`eddb872` sem a correção; depois = esta branch)

Gerado rodando `update_dashboard.py` nas duas versões (mesmo código, só
os 9 valores de entrada e a geometria de busca mudam) e comparando os
artefatos de saída.

### 4.1 Ajuste do modelo (holdout, `HOLDOUT=36` meses)

| | antes | depois |
|---|---|---|
| SARIMAX RMSE | 55,2mm | **48,3mm** |
| SARIMAX MAE | 39,6mm | 34,1mm |
| SARIMAX R² | 0,8181 | 0,8588 |
| XGBoost RMSE | 82,7mm | 79,9mm |
| β₁ (N34) | −17,7442 | −17,3874 |
| β₂ (TSA) | 17,6882 | 17,3757 |
| β₃ (PDO) | 4,9153 | 4,7321 |
| AIC | 5750,1 | 5742,0 |

O RMSE do SARIMAX melhora (55,2mm → 48,3mm) — esperado: a série de
treino agora tem os 9 meses mais recentes mais próximos do valor real do
envelope, em vez de um ponto a 230km de distância. SARIMAX continua o
modelo selecionado nos dois casos (RMSE menor que o XGBoost).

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

Reprova nas duas versões (antes E depois) pelo **mesmo** motivo, não
relacionado a esta correção: `serie_subst.csv com mês(es) faltando ...:
11/2026` — a execução deste trabalho ocorreu em 03/12/2026, e
`fetch_monthly_data.py` ainda não buscou novembro/2026 (isso só acontece
no próximo ciclo agendado do `update.yml`, dia 21). Confirmado rodando
`verificar_dashboard.py` num worktree isolado em `eddb872` (sem nenhuma
alteração desta branch): reprova com a mesma mensagem. **Esta correção
não introduz nenhuma inconsistência nova** — todos os demais itens
(estrutura de `D`, alinhamento de eixo, balanço hídrico, RONI/RONI_HIST,
proveniência de TSA/PDO) passam igual nas duas versões.

## 5.1 Duas falhas de teste pré-existentes, fora de escopo

Regenerar `docs/index.html` hoje (03/12/2026) também expõe 2 falhas em
`tests/test_enso_iri_set2026.py::CompatibilidadeComSarimaxDataTestCase`
(`test_c_trimestre_parcial_e_identificado...`,
`test_g_seasons_sao_contiguos...`) — hardcodam que o trimestre
`OND/26` é o `PREVISAO_PARCIAL` da emissão, mas o horizonte móvel
avançou (hoje é `NDJ/26`) desde a última curadoria manual de
`CPC_IRI.seasons` (CLAUDE.md armadilha 3). **Confirmado não relacionado
a esta correção**: reproduzido identicamente regenerando
`update_dashboard.py` em `main`/`eddb872` sem nenhuma mudança desta
branch — qualquer regeneração feita hoje, com ou sem a correção de
localização, dispara a mesma falha. Fora do escopo desta correção
(exigiria nova curadoria manual de `CPC_IRI`, não uma mudança de
geometria de busca). Não alteradas aqui.

## 6. Por que só estes 9 meses

`data/serie_subst.csv` tem 550 meses (1981–2026). Os primeiros ~540 vêm
de estação Sinobras real ou de fontes já substituídas/validadas em ciclos
anteriores (ver `CLAUDE.md`, armadilhas 6-7) — não tocados aqui. Só os
meses de 2026 ainda sem dado de estação consolidado passaram pela cascata
CHIRPS→CHC-Preliminar→Open-Meteo, e só 9 deles caíram nos dois passos da
cascata que usavam o ponto errado (CHIRPS Final e Open-Meteo). O décimo
mês de 2026 com `fonte` preenchida (08/2026) usou o passo intermediário
(CHC-Preliminar), que já era zonal.
