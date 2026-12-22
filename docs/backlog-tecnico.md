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

## 3. Status de `data/model_ranking.json` — LEGADO

**LEGADO (decisão tomada em 09/12/2026 — mantido, não removido).** Não é
lido por nenhum script (`grep -rn "model_ranking.json" scripts/ tests/
docs/` não retorna nenhuma ocorrência). Foi introduzido por um commit
isolado (`974f952`, "Update", 13/08/2026) direto na main, sem relação
com a migração RONI nem com a branch de benchmark exploratório.

O ranking de produção real é `EMBEDDED_BUNDLE.meta_best.model_ranking`
(extraído de `docs/index.html`, gerado por `scripts/update_dashboard.py`),
com apenas 2 modelos comparados: `SARIMAX(N34+TSA+PDO)` (selecionado) vs.
`XGBoost(ENSO+Saz+Lags)`.

O arquivo é mantido por valor histórico, explicitamente marcado como
legado/não utilizado em produção. **Nunca citar `data/model_ranking.json`
em material executivo como se fosse o ranking de produção** — usar
sempre `EMBEDDED_BUNDLE.meta_best.model_ranking`.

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
- ~~A representatividade do CHIRPS/ERA5-Land contra estações reais
  continua não verificada~~ — **atualizado em 09/12/2026**: foi
  verificada com dados reais do BDMEP (5 estações INMET, catálogo e
  CSVs diários fornecidos manualmente), ver `docs/chirps-repr-relatorio.md`
  e item 8 abaixo.

## 7. Política de privacidade formalizada — 04/12/2026

Política de privacidade formalizada; referências pré-existentes a
municípios e coordenadas públicas aceitas. Ver `CLAUDE.md`, seção
"Política de privacidade de dados geográficos".

## 8. Incerteza da climatologia de setembro — não tratar como resolvida

A fase CHIRPS-REPR (ver `docs/chirps-repr-relatorio.md`, seção
"Conclusões e uso operacional") concluiu o veredito H1/H2/H3 da quebra
de setembro/1994-96 em `data/serie_subst.csv` como **INDETERMINADO** —
não por ausência de efeito, mas por falta de poder estatístico (amostra
de 1 único posto INMET real, a 87km do envelope; simulação de poder
mostrou que a magnitude real observada fica bem abaixo do mínimo
detectável a 80% de poder, tanto em setembro quanto em outubro).

**Nenhuma correção de `serie_subst.csv` foi feita nem é recomendada
agora.** Recomendação em vigor: comunicar setembro/outubro com faixa de
incerteza, não valor único, em qualquer material executivo que dependa
fortemente desses meses. Validação contínua futura com `A044`
(Araguatins, melhor KGE das 5 estações testadas) se mais postos vierem
a existir.

## 9. `FAZENDAS_LAT`/`FAZENDAS_LON` seguem importadas por scripts de auditoria — esperado

`scripts/_chirps_v3.py`, `nmme_*.py` e `chirps_v3_*.py` (fora do
pipeline automático) continuam importando `FAZENDAS_LAT`/`FAZENDAS_LON`
de `scripts/_chirps.py`/`scripts/_openmeteo.py` para comparação
histórica com execuções anteriores desses scripts de auditoria. Isso é
**esperado, não um bug a corrigir** — nenhum desses scripts participa do
pipeline de produção (`fetch_monthly_data.py`/`update_dashboard.py`),
que já usa exclusivamente o envelope real (`data/fazendas.geojson`)
desde a correção da armadilha 10. As constantes em si permanecem nos
dois módulos, comentadas como obsoletas (ver `CLAUDE.md` armadilha 10),
só por essa razão de compatibilidade com os scripts de auditoria.
