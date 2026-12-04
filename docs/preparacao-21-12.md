# Preparação para o ciclo de 21/12/2026 (`update.yml`)

Esta nota não altera nenhum workflow nem executa nenhuma ação em
produção — é só o diagnóstico de uma simulação isolada e o passo a
passo de uma curadoria manual, para o responsável decidir quem/quando
executa.

## 1. Diagnóstico: `Job B`/`verificar_dashboard.py` falha em 21/12?

**Depende de `CPC_IRI.seasons` ter sido recurado antes dessa data —
não é uma falha automática garantida, mas é o risco real neste
momento (03/12/2026), porque isso ainda não aconteceu.**

Raciocínio (confirmado por simulação em worktree isolado desta branch,
`0b6c4f9`, sem alterar nada em produção):

- `scripts/update_dashboard.py:436` fixa o início do horizonte
  (`H_start`) em `date.today()` — **data do relógio da máquina que
  executa, não a última linha de `serie_subst.csv`**. Rodando em
  qualquer dia de dezembro/2026 (seja 03/12 ou 21/12), `H_start` é
  **o mesmo mês** (dezembro) — confirmado rodando `update_dashboard.py`
  hoje: horizonte `12/2026 → 11/2027`.
- `CPC_IRI.seasons` (curado manualmente, nunca avançado por código —
  `scripts/update_indices.py:803`) está parado desde o ciclo de
  21/11/2026 (primeiro trimestre `ASO/26`, terminando em `10/26`).
- O teste `test_g_seasons_sao_contiguos_desde_o_mes_anterior_ao_horizonte`
  exige que o 1º trimestre de `CPC_IRI.seasons` termine no mês
  imediatamente anterior ao início do horizonte. Hoje isso dá
  `10/26 ≠ 11/26` (o horizonte já avançou um mês desde a última
  curadoria) — **falha, reproduzida em simulação**.
- Se `CPC_IRI.seasons` for recurado para a emissão de dezembro
  **antes** de 21/12 (ver passo a passo abaixo), o 1º trimestre passa a
  terminar em `11/26`, que já é o mês certo para um horizonte iniciado
  em `12/26` — a checagem passa.
- Se **não** for recurado a tempo, a regeneração de 21/12 vai reproduzir
  exatamente a mesma falha que apareceu nesta PR (2 testes +
  `Job B`), só que na execução real de produção.

**Não testável com 100% de certeza hoje** porque depende de uma ação
humana futura (a curadoria) e porque a tentativa de simular
`fetch_monthly_data.py` nesta rodada não completou dentro do tempo
disponível (ClimateSERV demora minutos por chamada, Open-Meteo está
com limite de taxa intermitente nesta sessão — ambos já descritos como
"pode ficar fora do ar ou demorar" no cabeçalho de `_chirps.py`). Isso
não muda o diagnóstico acima, porque buscar novembro/2026 não afeta
`H_start` (que é baseado no relógio, não na última linha da série).

## 2. Passo a passo da curadoria manual de `CPC_IRI.seasons`

**O que já é automático** (não precisa fazer de novo): desde a Fase
ENSO-DADOS/ENSO-AUTO, `scripts/update_indices.py`
(`parse_cpc_probabilidades`, `parse_cpc_diagnostic_discussion_metadata`)
já lê automaticamente, a partir da tabela HTML real do CPC, as
probabilidades por trimestre (`CPC_IRI.cpc`) e os metadados de emissão
(`_meta.cpc_emissao`/`cpc_alert_status`/`cpc_proxima`) — **isso roda
dentro de `indices_semanal.yml`, não precisa de ação manual**, desde
que a lista de trimestres (`CPC_IRI.seasons`) já contenha o trimestre
novo (ver `scripts/update_indices.py:803`: o parser preenche
probabilidades para trimestres que já estão em `seasons`, **nunca
adiciona um trimestre novo à lista**).

**O que continua manual — avançar `CPC_IRI.seasons` em si:**

1. **Quando**: a emissão de dezembro do CPC ENSO Diagnostic Discussion
   normalmente sai na 2ª quinta-feira do mês (janela de lembrete:
   dias 8-14, `lembrete_cpc_thursday.yml`); a do IRI Prediction Plume,
   na 3ª semana (dias 15-21, `lembrete_iri_thursday.yml`). As duas
   Issues de lembrete (tituladas `MM/AAAA`) abrem automaticamente nessas
   janelas — verificar se já foram abertas/fechadas para 12/2026.
2. **Fonte**:
   - CPC: <https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc.shtml>
     (prosa, Synopsis) e
     <https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/ensostuff/ONI_v5.php>-style
     tabela em `.../enso/roni/probabilities/` (tabela numérica, já
     parseada automaticamente — só precisa existir a entrada na lista
     de `seasons` para o parser preencher).
   - IRI: a página do "IRI Prediction Plume"/probabilidades por
     trimestre (prosa/gráfico — CLAUDE.md armadilha 9, sem parser).
3. **Campo a mudar**: em `docs/index.html`, dentro de `const CPC_IRI = {...}`,
   o array `seasons:[...]` — adicionar o(s) trimestre(s) novo(s) que a
   emissão de dezembro trouxer (tipicamente avança a janela em 1,
   mantendo o total de 13 trimestres conforme CLAUDE.md armadilha 3) e
   remover o(s) trimestre(s) mais antigo(s) que saírem da janela de 13.
   **NUNCA estimar um valor que a fonte não publicou** — se o CPC ou o
   IRI não publicarem a tabela em texto para algum trimestre, usar
   `null` nesse campo e rotular a série como da emissão anterior
   (CLAUDE.md armadilha 4), nunca inventar.
4. **Não editar `docs/index.html` à mão além do array `seasons`** —
   depois de ajustar `seasons`, rodar `scripts/update_indices.py` (que
   preenche `CPC_IRI.cpc`/`CPC_IRI.iri` automaticamente para os
   trimestres já presentes em `seasons`) e só então
   `scripts/update_dashboard.py` (que recalcula o horizonte/cenários em
   cima disso).
5. **Validar**: `python scripts/verificar_dashboard.py` — deve dar
   `APROVADO` (ou só avisos ⚠, nunca ❌) antes de qualquer commit/push.
   Se os 2 testes `test_enso_iri_set2026.py` mencionados no §5.1 de
   `docs/correcao-localizacao.md` ainda falharem depois disso, a
   curadoria não avançou `seasons` corretamente — não prosseguir.

Esta nota não decide **quem** faz essa curadoria nem **quando** —
isso é decisão do responsável, fora do escopo desta branch.
