# ENSO-RONI-MIGRAÇÃO — Fase 3B.4: reestruturação visual em 6 abas

Reorganiza a apresentação do dashboard `docs/index.html` em 6 abas
(Visão Geral, Monitor ENSO, Previsão Regional, Balanço Hídrico,
Planejamento Operacional, Dados e Metodologia), substituindo a
navegação lateral de 6 abas anteriores (Monitor ENSO, Previsão 12
meses, Comparativo CPC/IRI, Clima 1981–2025, Balanço Hídrico, Plano
Operacional) por uma navegação horizontal com identidade visual
aprovada (cabeçalho verde, tema claro padrão com alternância para
escuro). **Reorganização de apresentação apenas** — nenhum modelo
científico foi recalculado, nenhuma regra operacional foi alterada,
nenhum dado foi inventado.

## Princípio

A interface distingue 3 níveis de informação: (1) monitoramento global
ENSO — RONI oficial (aba Monitor ENSO); (2) previsão climática regional
— precipitação, anomalias, balanço hídrico (abas Previsão Regional e
Balanço Hídrico); (3) suporte à decisão florestal — regras operacionais
vigentes (aba Planejamento Operacional).

## O que mudou (reorganização, não reescrita)

Todo o `<script>` de dados e lógica (`const D`, `const BH`, `const RONI`,
`const RONI_HIST`, `const CPC_IRI`, `const SARIMAX_DATA`,
`const EMBEDDED_BUNDLE` e as funções `build*()`/`update*()`) foi
preservado **byte a byte**, com apenas 4 adições pontuais:

1. `GRID_COL`/`TXT_COL` (cores de grade/texto dos gráficos) viraram
   `let` em vez de `const`, recalculadas por `applyTheme()` a cada
   troca de tema.
2. O dispatcher de abas (clique no `.nav-btn`) foi simplificado — como
   todo o conteúdo agora é construído eagerly no carregamento (mesmo
   padrão que `fc`/`clima` já seguiam antes desta fase), o clique só
   alterna visibilidade de painel, nunca (re)constrói gráfico. Navegação
   por teclado (setas/Home/End) foi adicionada.
3. `buildFcChips()` ganhou uma chamada a `updateRiscoHidricoCard()`
   (nova), que torna reativo o card "3 · Risco Hídrico" da aba
   Planejamento Operacional — antes mostrava 4 números estáticos presos
   a um cenário/ciclo de emissão antigo, agora usa
   `D.summary[activeSc]`, a mesma fonte já usada pelos KPIs de Previsão
   Regional.
4. Duas funções novas, `buildVisaoGeral()` e `buildDados()`, que só
   leem dados já calculados por outras funções (nunca recalculam nada)
   para popular as 2 abas novas.

Como nenhum destes 4 pontos toca em qualquer `const` de dados, os
contratos de regex usados por `scripts/update_indices.py`,
`scripts/update_dashboard.py`, `scripts/verificar_dashboard.py` e
`scripts/gerar_relatorio.py` continuam funcionando sem nenhum ajuste —
confirmado por execução direta desses scripts contra o novo HTML (ver
relatório de entrega da fase).

## Achados corrigidos nesta fase (Classe E — texto obsoleto)

A auditoria prévia encontrou os seguintes elementos estáticos,
desatualizados e nunca atualizados dinamicamente, cada um já duplicado
por uma versão dinâmica correta em outro lugar da própria página:

- **Banner "EL NIÑO ADVISORY" (aba Monitor, `#cpc-iri-banner`)**:
  texto 100% estático com datas/números de um ciclo de emissão antigo
  (ex.: "ONI MJJ/26 = +1,51°C", "próxima emissão CPC: 10/set/2026"),
  nunca lido nem escrito por nenhuma função JS. Retirado — a mesma
  informação (probabilidades CPC/IRI reais) já aparece corretamente,
  de forma dinâmica, nos cards de probabilidade logo abaixo, agora na
  aba Monitor ENSO.
- **Banner "POSTURA OPERACIONAL ATIVA" (aba Plano)**: mesmo padrão,
  texto estático obsoleto. Retirado pelo mesmo motivo.
- **Card "1 · Semáforo operacional inline" (aba Plano)**: HTML
  totalmente estático com o badge "⚠ ATIVO" hardcoded (sempre mostrava
  Plano Seca como ativo, independentemente do valor real de ONI) e o
  texto "Gatilho: ONI ≥ +1,0°C **em SON**" — uma restrição sazonal que
  contradiz a regra efetivamente implementada no código (sem restrição
  sazonal, conforme a nota já correta no semáforo dinâmico). Em vez de
  corrigir esse card duplicado, ele foi **removido**, e o semáforo
  dinâmico real (`.semaforo-wrap`, antes na aba Monitor) foi movido
  para a aba Planejamento Operacional — eliminando a duplicação e a
  divergência textual de uma vez.
- **`chip-model-status`/`custom-model-stats` (+ `cm-r2`/`cm-rmse`/
  `cm-n`/`cm-mean`)**: elementos totalmente órfãos (nenhuma função JS
  os lê ou escreve — resquício de uma função de importação de CSV já
  descontinuada). Removidos.
- **`#progress-bar`**: elemento órfão (sempre 0%, nunca atualizado por
  nenhuma função). Removido.

Nenhuma substituição global de string "ONI"→"RONI" foi feita em nenhum
momento.

## Estrutura final

| Aba | Conteúdo |
|---|---|
| 01 Visão Geral (nova) | KPIs executivos (RONI, precipitação, disponibilidade hídrica, planejamento), gráfico de precipitação resumido, pontos de atenção, resumo do BH, explicação dos 3 níveis, links |
| 02 Monitor ENSO | Card RONI oficial + histórico completo (seletores 24/120/360/total, linhas ±0,5/1,0/1,5/2,0°C), índices complementares (N34/ONI-aprox/TSA), probabilidades CPC×IRI + trajetória Niño 3,4 |
| 03 Previsão Regional | Precipitação mensal/total por cenário (12 meses), SARIMAX vs. trajetória IRI (trimestral + tabela completa), climatologia 1981–2025 (anual, mensal, composição ENSO, Mann-Kendall) |
| 04 Balanço Hídrico | Resumo rápido por cenário (sincronizado com Previsão Regional), comparação completa (4 gráficos + tabela, cenário próprio), balanço climatológico de referência |
| 05 Planejamento Operacional | Semáforo ENSO (gatilho legado, dinâmico), janela de plantio, risco hídrico (reativo), cadência de monitoramento, logística de insumos |
| 06 Dados e Metodologia (nova) | Rastreabilidade RONI, indicadores complementares, nota de não-exposição do PDO, regra operacional legada, climatologia de referência, modelo SARIMAX, persistência, relatório executivo |

## Testes adaptados

- `tests/_playwright_cmp_fixture.js`: clique em `[data-tab=comparativo]`
  (aba extinta) → `[data-tab=prev]`.
- `tests/_playwright_roni_hist_fixture.js`: adicionada navegação para
  `[data-tab=enso]` antes de interagir com `#roni-hist-chips` (antes
  clicava num elemento oculto por padrão, já que a aba inicial mudou).
- `tests/_playwright_ui_smoke.js` e `tests/test_ui_listener_orfao.py`:
  lista `TABS` atualizada para os 6 novos ids.

Nenhuma asserção científica foi removida ou enfraquecida.

## Pendências/limitações conhecidas (fora do escopo desta fase)

- Divergência textual pré-existente entre R²=0,78 (cabeçalho) e
  R²=0,80 (aba Dados e Metodologia) para o mesmo modelo SARIMAX — não
  resolvida por exigir reexecução do modelo.
- PDO não exposto no dashboard (rastreado no pipeline, nunca esteve em
  `const D`/`const BH`) — não implementado nesta fase.
- Algumas cores de destaque (alertas/avisos) permanecem com valores
  hexadecimais fixos otimizados para o tema escuro original; no tema
  claro o contraste é adequado mas não foi auditado pixel a pixel.
