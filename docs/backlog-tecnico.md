# Backlog técnico

Itens de acompanhamento identificados durante a auditoria independente da
Fase ENSO-RONI-MIGRAÇÃO 3B.4 (PR #79). Nenhum destes itens é corrigido
nesta PR — este arquivo só registra o que existe e o que falta decidir.

## 1. Testes que escrevem em arquivos reais do repositório fora de CI

`tests/test_gerar_relatorio.py::test_c_main_roda_de_ponta_a_ponta` invoca
`scripts/gerar_relatorio.py` via `subprocess.run(..., cwd=ROOT)`, que
sobrescreve `docs/relatorio-executivo.docx` de verdade. Um teste de
`tests/test_cfsv2_diagnostico_previsibilidade_2c3e.py` chama
`executar_diagnostico_2c3e()` (`scripts/cfsv2_diagnostico_previsibilidade_2c3e.py`),
que sobrescreve `data/cfsv2_diagnostico_2c3e/diagnostico_habilidade.json` e
`inventario_metodos.json` (só o campo `data_geracao_utc` muda). Pré-existente,
não introduzido por nenhuma fase RONI. Em CI (container efêmero) isso não
tem efeito observável, mas é risco real para quem rodar a suíte localmente.

**Ação sugerida:** isolar os dois testes com `tmp_path`/`monkeypatch` do
diretório de saída, em vez de operar sobre o `ROOT` real do repositório.

## 2. Duplicação da regra de gatilho SECA/EXCESSO

A fórmula `secoAtivo=oni>=1, excAtivo=oni<=-1` (mesma fonte, `D.now.oni[1]`)
aparece em dois lugares no `docs/index.html`: `buildMonitor()` e, desde a
Fase 3B.4, também em `buildVisaoGeral()` (variável local, mesmo cálculo).
Não é um critério novo nem incorreto, mas é duplicação.

**Ação sugerida:** centralizar o cálculo numa única função/constante
reaproveitada pelas duas builds, em vez de repetir a expressão.

## 3. Status de `data/model_ranking.json`

**ÓRFÃO.** Não é lido por nenhum script (`grep -rn "model_ranking.json"
scripts/ tests/ docs/` não retorna nenhuma ocorrência). Foi introduzido
por um commit isolado (`974f952`, "Update", 13/08/2026) direto na main,
sem relação com a migração RONI nem com a branch de benchmark exploratório.

O ranking de produção real é `EMBEDDED_BUNDLE.meta_best.model_ranking`
(extraído de `docs/index.html`, gerado por `scripts/update_dashboard.py`),
com apenas 2 modelos comparados: `SARIMAX(N34+TSA+PDO)` (selecionado) vs.
`XGBoost(ENSO+Saz+Lags)`.

**Decisão a tomar (fora desta PR):** manter `data/model_ranking.json` por
valor histórico, marcado explicitamente como legado/não utilizado, ou
removê-lo. Não deve ser citado em material executivo como se fosse o
ranking de produção.

## 4. Mapa dos três artefatos de ranking/benchmark

Para evitar confusão futura — três nomes parecidos, três conteúdos e
origens diferentes:

| Artefato | Caminho | Origem | Uso real |
|---|---|---|---|
| Ranking de produção | `EMBEDDED_BUNDLE.meta_best.model_ranking` (dentro de `docs/index.html`) | Gerado a cada execução de `scripts/update_dashboard.py` (comparação SARIMAX × XGBoost, `HOLDOUT=36`) | **Este é o usado em produção.** |
| Campo morto | `EMBEDDED_BUNDLE.model_ranking` (nível superior, fora de `meta_best`) | Hardcoded como `[]` em `scripts/update_dashboard.py` | Nunca populado, nunca lido. |
| Arquivo órfão | `data/model_ranking.json` | Commit isolado `974f952`, direto na main | Não lido por nenhum script (ver item 3). |
| Benchmark exploratório (Fase 1.1/1.2) | `data/model_benchmark_results.json` (commits `856ac15`/`354a50e`) | Branch `claude/backtest-fase1-validacao` | **Nunca mesclada à main** — não existe no checkout atual. |

## 5. Branch `claude/backtest-fase1-validacao` (commits `354a50e`/`856ac15`)

Contém os números "119 origens", "357 origens", "27 modelos", RMSE
62,28/62,47/62,82 citados em discussões anteriores sobre benchmark. Essa
branch **nunca foi mesclada** à main e seus resultados **não foram
auditados** nesta fase.

**Ação sugerida:** não usar esses números em material executivo ou de
decisão até que uma auditoria dedicada confirme a metodologia e os
resultados dessa branch.

## 6. Correção do ponto de produção (`FAZENDAS_LAT/LON`) — 03/12/2026

`FAZENDAS_LAT, FAZENDAS_LON = -7.80, -47.95` (gravado em `d463f5a` como
"centroide das 34 fazendas") estava a ~230km do envelope real
(`data/fazendas.geojson`) — ERRO PROVÁVEL, sem justificativa de
privacidade no histórico. Corrigido na branch
`claude/fix-localizacao-envelope`: `buscar_prec_chirps()` e
`buscar_prec_openmeteo()` passaram a usar o envelope real; 9 dos 550
meses de `data/serie_subst.csv` (todos de 2026) foram reprocessados.
Ver `docs/correcao-localizacao.md` para a tabela completa antes/depois e
`CLAUDE.md`, armadilha 10, para o relato permanente. Diagnóstico original
na branch de pesquisa `claude/chirps-repr-v2` (não mesclada).

Itens relacionados ainda não decididos/resolvidos por essa correção:
- `scripts/_chirps_v3.py`, `nmme_*.py` e `chirps_v3_*.py` (fora do
  pipeline automático) continuam referenciando `FAZENDAS_LAT/LON` para
  comparação histórica — não são produção, não foram alterados.
- A representatividade do próprio CHIRPS/ERA5-Land contra estações
  reais (ANA/INMET) continua não verificada — bloqueada por acesso de
  rede, ver histórico da fase CHIRPS-REPR.

## 7. Política de privacidade formalizada — 04/12/2026

Política de privacidade formalizada; referências pré-existentes a
municípios e coordenadas públicas aceitas. Ver `CLAUDE.md`, seção
"Política de privacidade de dados geográficos".
