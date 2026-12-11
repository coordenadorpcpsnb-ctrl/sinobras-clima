# Diagnóstico das 3 fontes de precipitação para nov/2026 (PR #85)

Só diagnóstico — nenhuma alteração em `_chirps.py`, `_openmeteo.py` ou
workflows nesta rodada.

## 1. CHC Preliminary — achado real, não "mês ainda não publicado"

`CHC_PRELIM_URL` (`scripts/_chirps.py:45-46`) monta:

```
https://data.chc.ucsb.edu/products/CHIRPS-2.0/prelim/global_monthly/tifs/chirps-v2.0.{ano}.{mes:02d}.tif
```

Testei essa URL exata ao vivo para nov/2026 — **HTTP 404**. Mas testei
também para dez/2025 (mês com mais de 1 ano, deveria existir de sobra)
com o MESMO padrão de URL — **também 404**. Isso já indicava que o
problema não era "mês não publicado".

Naveguei a árvore real do servidor (`data.chc.ucsb.edu/products/`,
listagem de diretório) e confirmei: o caminho real é
`products/CHIRPS/v2.0/...` — **não** `products/CHIRPS-2.0/...`. A URL
correta:

```
https://data.chc.ucsb.edu/products/CHIRPS/v2.0/prelim/global_monthly/tifs/chirps-v2.0.2026.11.tif
```

Testada ao vivo agora: **HTTP 200**, `content-type: image/tiff`,
`content-length: 57612590` (~55MB), `last-modified: Wed, 02 Dec 2026
15:37:11 GMT`. **O arquivo de nov/2026 já está publicado desde
02/12/2026** — 19 dias antes do ciclo de 21/12.

**Conclusão**: `CHC_PRELIM_URL` está com o caminho base errado desde
que foi escrito — toda busca de CHC Preliminary falha com 404 por esse
motivo, nunca por falta de publicação. Isso força a cascata inteira
(CHIRPS Final → CHC Preliminary → Open-Meteo) a sempre cair no último
passo (Open-Meteo), que é o mais frágil a rate-limit. **Correção
proposta para a fase Q2** (não aplicada aqui): trocar
`CHIRPS-2.0/prelim/` por `CHIRPS/v2.0/prelim/` em `CHC_PRELIM_URL`.

## 2. CHIRPS Final — cadência oficial, fonte citada

`data.chc.ucsb.edu/products/CHIRPS/v2.0/README-CHIRPS.txt` (lido ao
vivo agora): *"The final CHIRPS product takes advantage of several
other stations sources and is complete sometime in the third week of
the following month."*

Para nov/2026, isso significa publicação esperada **na 3ª semana de
dezembro/2026** — ou seja, em cima da hora relativa ao ciclo de
21/12/2026 (pode sair antes ou depois do dia 21, a fonte não dá data
exata, só "3ª semana").

## 3. Open-Meteo — 429 persistente, mas de causa incerta para a CI

- Fiz UMA requisição leve (1 ponto, não a grade inteira) após 8s de
  pausa: **ainda HTTP 429**. Confirma que o rate-limit observado em
  rodadas anteriores (`docs/correcao-localizacao.md`) continua
  persistente nesta sessão.
- Contei a grade real de produção: `_openmeteo.py::_grade_pontos_envelope()`
  gera **6 pontos** dentro do envelope atual, pedidos numa **única
  chamada HTTP batch** (`latitude=`/`longitude=` como listas
  separadas por vírgula, não 6 chamadas separadas) — confirmado lendo
  `buscar_prec_openmeteo` (`scripts/_openmeteo.py:208-236`).
- **Não consegui confirmar a política de rate-limit do Open-Meteo**:
  `open-meteo.com` (página de docs) está bloqueado no proxy desta
  sessão (`CONNECT tunnel failed, response 403`) — só
  `archive-api.open-meteo.com` (o endpoint de dados) é alcançável.
  Não force conclusão: o 429 persistente observado aqui pode refletir
  o uso acumulado do IP desta sessão/ambiente de desenvolvimento ao
  longo de várias rodadas desta mesma investigação — **não há como eu
  confirmar, sem acesso à documentação oficial, se um runner de CI
  (IP efêmero e diferente) enfrentaria o mesmo estado**. Trato isso
  como incerteza genuína, não como "resolvido".

## 4. Comportamento previsto de `update.yml` em 21/12 se nov/2026 continuar ausente

Lendo `.github/workflows/update.yml` linha a linha:

- Passo "Buscar dados Open-Meteo (mês anterior)" (`fetch_monthly_data.py`,
  linha 64-67): se as 3 fontes falharem, nov/2026 simplesmente não
  entra em `serie_subst.csv` — nunca um valor inventado (disciplina já
  documentada no projeto).
- Passo "Verificar integridade do dashboard" (`verificar_dashboard.py`,
  linha 85-86): **sem** `continue-on-error`/`if: always()`. Reproduzi
  exatamente este cenário agora mesmo nesta branch: a checagem de
  continuidade de `serie_subst.csv` reprova com `❌ ... mês(es)
  faltando ... 11/2026` → `REPROVADO` → **exit code 1**.
- Como esse passo falha e não tem tratamento especial, o GitHub Actions
  **pula todos os passos seguintes por padrão** (nenhum deles tem
  `if:` que os faria rodar mesmo assim): "Gerar relatório executivo"
  (`gerar_relatorio.py`), "Commit local", "Push", "Revalidar
  integridade", e o deploy do Pages (o `environment: github-pages`/
  `steps.deploy` no topo do arquivo) — **nada disso roda**.
- **E-mail**: `enviar_email.py` **não é chamado em nenhum lugar deste
  workflow** (`grep enviar_email .github/workflows/update.yml` não
  retorna nada) — não é "não enviado por causa da falha", é que esse
  workflow nunca o invoca, com ou sem falha.
- **Resultado líquido**: a execução de `update.yml` fica com ❌ (job
  failed) no painel de Actions, `docs/index.html` e
  `data/serie_subst.csv` continuam exatamente como estavam antes do
  ciclo (nenhum commit, nenhum push), o Pages publicado continua sendo
  a versão anterior (não quebra, só não atualiza) — comportamento
  seguro por desenho, mas significa que a curadoria de CPC_IRI desta
  PR #85 não chega a produção nesse cenário até alguém agir.

## 5. Plano de contingência

**Sem mudar código** (ação operacional, disponível já):
- Se 21/12 falhar por nov/2026 ausente, disparar `update.yml` manualmente
  via `workflow_dispatch` (já suportado, linha 6-11 do arquivo) em um dia
  seguinte, depois que o CHIRPS Final tiver publicado (3ª semana de
  dezembro, ver item 2) ou depois de corrigir o bug do item 1 numa fase
  separada.
- Alternativa mais rápida, sem esperar o CHIRPS Final: corrigir só o
  bug do item 1 (`CHC_PRELIM_URL`) antes de 21/12, numa PR separada —
  como o arquivo de nov/2026 **já existe** no CHC Preliminary desde
  02/12, essa correção isolada provavelmente resolveria a ausência sem
  depender do Open-Meteo nem esperar o CHIRPS Final.

**Para a fase Q2** (correção de código, não aplicada aqui):
- Corrigir `CHC_PRELIM_URL` em `scripts/_chirps.py` (item 1) —
  prioridade alta, é um bug real e concreto, com evidência direta.
- Reforçar o retry/backoff do Open-Meteo (`_requisitar_openmeteo`),
  já identificado como item de prioridade média/baixa na rodada
  SAÚDE-TÉCNICA-Q (PR #84, `docs/diagnostico-operacional-q.md`, item 7).
