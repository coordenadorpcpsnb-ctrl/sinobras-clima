# Inventário de estações meteorológicas de referência (envelope real)

Branch: `claude/chirps-repr-v2` (mesclada com a `main` atual nesta
rodada — ver item 1).

## 1. Estado confirmado nesta rodada

- `main` em `c1a4b32` (confirmado via `git fetch origin main`), contém
  o merge das PRs #80 (correção `FAZENDAS_LAT/LON` → envelope real,
  `scripts/_chirps.py`/`scripts/_openmeteo.py`) e #81 (política de
  privacidade de dados geográficos formalizada em `CLAUDE.md`), mais
  commits de rotina (heartbeat semanal, índices ENSO automáticos).
- `claude/chirps-repr-v2` foi mesclada com a `main` atual nesta rodada
  (merge commit `7d7aa99` de uma rodada anterior desta mesma sessão +
  novo merge trazendo `c1a4b32`), sem rebase/force. `data/serie_subst.csv`,
  `data/master_monthly.csv` e `docs/index.html` confirmados
  **byte-idênticos** aos de `main` depois do merge (SHA-256 comparado
  diretamente).
- **O inventário anterior (calculado contra o ponto obsoleto
  -7.80/-47.95) está invalidado** — este documento usa só a distância
  até a borda do envelope real (`data/fazendas.geojson`).

## 2. Catálogo de estações INMET — obtido manualmente, validado

O responsável do projeto disponibilizou manualmente
`data/pesquisa/chirps_repr/raw_externo/catalogo_inmet_M.json` (convencionais) e
`data/pesquisa/chirps_repr/raw_externo/catalogo_inmet_T.json` (automáticas), commitados diretamente
(`d7d7ee9`, "catálogo INMET obtido manualmente em 08/12/2026",
`apitempo.inmet.gov.br/estacoes/M` e `/estacoes/T`).

**Validação** (`inmet_estacoes.carregar_catalogo()` rodado sobre os
dois arquivos, sem erro):

| arquivo | SHA-256 | n total | tipo confirmado (100% homogêneo) |
|---|---|---|---|
| `catalogo_inmet_M.json` | `3d50c496...` | 85 | Convencional |
| `data/pesquisa/chirps_repr/raw_externo/catalogo_inmet_T.json` | `b405aa70...` | 665 | Automatica |

Proveniência completa (URL, data, SHA-256, contagem por UF) registrada
em `data/pesquisa/chirps_repr/raw_externo/manifesto_catalogo_inmet.json`.

Catálogo total: **750 estações**. Filtrando TO+MA+PA: **82 estações**
(16 convencionais, 66 automáticas).

## 3. Inventário real — TO, MA, PA (82 estações)

Rodado com `scripts/pesquisa/chirps_repr/inventario_estacoes_real.py`
(novo, usa só as funções já existentes e testadas de
`inmet_estacoes.py`: `distancia_borda_envelope_km` — distância até a
**borda** do envelope real, nunca ao centro; `periodo_cobre_quebra`;
`classificar_prioridade`). Resultado completo em
`data/pesquisa/chirps_repr/inventario_estacoes_to_ma_pa.json`.

**Por prioridade: 1 ALTA, 4 MÉDIA, 77 BAIXA.**

### 3.1 Não há mais de uma estação ALTA — e ela está bem posicionada

A única estação **ALTA** (convencional + cobertura completa 1985-2005
+ ≤200km da borda do envelope) é **ARAGUAINA (82659, TO)**: operante
desde 1984-08-20, 87,2km da borda. A segunda convencional mais próxima
com cobertura completa, CONCEIÇÃO DO ARAGUAIA (82861, PA), já salta
para 252,0km — fora da faixa de 200km. Não há ambiguidade aqui: a
lacuna entre a 1ª e a 2ª convencional é grande (87→252km), então
"nenhuma estação ALTA" não se aplica — há exatamente uma, e ela é uma
escolha robusta, não uma borda de critério.

### 3.2 As 4 estações MÉDIA

| código | nome | UF | tipo | situação | início | distância borda | motivo da prioridade MÉDIA |
|---|---|---|---|---|---|---|---|
| A044 | ARAGUATINS | TO | Automatica | Operante | 2009-03-11 | 9,6km | automática muito próxima (<100km) — útil para validar o CHIRPS recente, não a quebra histórica (começou em 2009, não cobre 1985-2005) |
| A021 | ARAGUAINA | TO | Automatica | Operante | 2007-01-25 | 87,2km | mesma razão — co-localizada com a convencional 82659 |
| A225 | IMPERATRIZ | MA | Automatica | Pane | 2008-02-29 | 67,8km | mesma razão; situação **Pane** (não operante no momento) |
| A224 | ESTREITO | MA | Automatica | Operante | 2008-02-26 | 69,6km | mesma razão |

### 3.3 Tabela completa (82 estações, ordenada por prioridade e distância)

| código | nome | UF | tipo | situação | início | fim | cobertura 1985-2005 | distância borda | faixa | prioridade |
|---|---|---|---|---|---|---|---|---|---|---|
| 82659 | ARAGUAINA | TO | Convencional | Operante | 1984-08-20 | — | completa | 87.2km | 50-100km | **ALTA** |
| A044 | ARAGUATINS | TO | Automatica | Operante | 2009-03-11 | — | nenhuma | 9.6km | <50km | MEDIA |
| A225 | IMPERATRIZ | MA | Automatica | Pane | 2008-02-29 | — | nenhuma | 67.8km | 50-100km | MEDIA |
| A224 | ESTREITO | MA | Automatica | Operante | 2008-02-26 | — | nenhuma | 69.6km | 50-100km | MEDIA |
| A021 | ARAGUAINA | TO | Automatica | Operante | 2007-01-25 | — | nenhuma | 87.2km | 50-100km | MEDIA |
| A214 | RONDON DO PARA | PA | Automatica | Pane | 2008-04-16 | — | nenhuma | 100.0km | 100-200km | BAIXA |
| A048 | SANTA FE DO ARAGUAIA | TO | Automatica | Pane | 2016-07-29 | — | nenhuma | 119.0km | 100-200km | BAIXA |
| A205 | CAROLINA | MA | Automatica | Operante | 2007-12-03 | — | nenhuma | 126.1km | 100-200km | BAIXA |
| A252 | DOM ELISEU | PA | Automatica | Operante | 2018-03-07 | — | nenhuma | 169.9km | 100-200km | BAIXA |
| A049 | COLINAS DO TOCANTINS | TO | Automatica | Operante | 2016-11-10 | — | nenhuma | 200.7km | >200km | BAIXA |
| A207 | GRAJAU | MA | Automatica | Operante | 2008-09-09 | — | nenhuma | 201.7km | >200km | BAIXA |
| A230 | SERRA DOS CARAJAS | PA | Automatica | Pane | 2008-09-02 | — | nenhuma | 220.8km | >200km | BAIXA |
| A247 | XINGUARA | PA | Automatica | Pane | 2016-09-10 | — | nenhuma | 223.9km | >200km | BAIXA |
| A238 | BURITICUPU | MA | Automatica | Pane | 2008-09-10 | — | nenhuma | 237.0km | >200km | BAIXA |
| A204 | BALSAS | MA | Automatica | Pane | 2007-10-25 | — | nenhuma | 246.9km | >200km | BAIXA |
| A043 | CAMPOS LINDOS | TO | Automatica | Operante | 2012-10-28 | — | nenhuma | 250.6km | >200km | BAIXA |
| 82861 | CONCEICAO DO ARAGUAIA | PA | Convencional | Operante | 1920-03-18 | — | completa | 252.0km | >200km | BAIXA |
| A241 | CONCEICAO DO ARAGUAIA | PA | Automatica | Pane | 2008-09-03 | — | nenhuma | 257.3km | >200km | BAIXA |
| A235 | NOVO REPARTIMENTO | PA | Automatica | Pane | 2008-07-22 | — | nenhuma | 257.9km | >200km | BAIXA |
| A229 | TUCURUI | PA | Automatica | Operante | 2008-02-29 | — | nenhuma | 271.4km | >200km | BAIXA |
| A254 | REDENCAO | PA | Automatica | Operante | 2019-07-10 | — | nenhuma | 287.4km | >200km | BAIXA |
| A020 | PEDRO AFONSO | TO | Automatica | Operante | 2007-01-22 | — | nenhuma | 292.3km | >200km | BAIXA |
| A221 | BARRA DO CORDA | MA | Automatica | Operante | 2008-03-05 | — | nenhuma | 307.7km | >200km | BAIXA |
| A212 | PARAGOMINAS | PA | Automatica | Operante | 2007-10-17 | — | nenhuma | 319.7km | >200km | BAIXA |
| A256 | SANTA MARIA DAS BARREIRAS | PA | Automatica | Operante | 2020-12-17 | — | nenhuma | 332.1km | >200km | BAIXA |
| A234 | TUCUMA | PA | Automatica | Operante | 2008-07-17 | — | nenhuma | 341.1km | >200km | BAIXA |
| A210 | PACAJA | PA | Automatica | Operante | 2008-02-26 | — | nenhuma | 346.4km | >200km | BAIXA |
| A213 | TOME ACU | PA | Automatica | Operante | 2007-10-13 | — | nenhuma | 348.3km | >200km | BAIXA |
| 82376 | ZE DOCA | MA | Convencional | Operante | 1970-08-24 | — | completa | 381.5km | >200km | BAIXA |
| A255 | ZE DOCA | MA | Automatica | Operante | 2019-09-17 | — | nenhuma | 381.5km | >200km | BAIXA |
| A050 | RIO SONO | TO | Automatica | Operante | 2016-08-02 | — | nenhuma | 394.6km | >200km | BAIXA |
| A220 | BACABAL | MA | Automatica | Operante | 2008-07-08 | — | nenhuma | 396.8km | >200km | BAIXA |
| A041 | MARIANOPOLIS DO TO | TO | Automatica | Operante | 2012-11-23 | — | nenhuma | 404.1km | >200km | BAIXA |
| 82676 | COLINAS | MA | Convencional | Operante | 1976-05-18 | — | completa | 410.8km | >200km | BAIXA |
| A222 | COLINAS | MA | Automatica | Pane | 2008-06-02 | — | nenhuma | 410.8km | >200km | BAIXA |
| 82263 | CAMETA | PA | Convencional | Operante | 1970-04-30 | — | completa | 415.6km | >200km | BAIXA |
| A236 | CAMETA | PA | Automatica | Pane | 2008-06-19 | — | nenhuma | 415.6km | >200km | BAIXA |
| A233 | SANTANA DO ARAGUAIA | PA | Automatica | Pane | 2008-05-29 | — | nenhuma | 419.1km | >200km | BAIXA |
| 83033 | PALMAS | TO | Convencional | Operante | 1993-10-07 | — | parcial | 423.6km | >200km | BAIXA |
| A009 | PALMAS | TO | Automatica | Operante | 2004-12-16 | — | parcial | 423.6km | >200km | BAIXA |
| A216 | SAO FELIX DO XINGU | PA | Automatica | Pane | 2016-11-14 | — | nenhuma | 429.4km | >200km | BAIXA |
| A248 | CAPITAO POCO | PA | Automatica | Operante | 2011-04-17 | — | nenhuma | 456.2km | >200km | BAIXA |
| A201 | BELEM | PA | Automatica | Operante | 2003-01-19 | — | parcial | 479.4km | >200km | BAIXA |
| 83064 | PORTO NACIONAL | TO | Convencional | Operante | 1914-12-31 | — | completa | 486.6km | >200km | BAIXA |
| A202 | CASTANHAL | PA | Automatica | Operante | 2003-01-23 | — | parcial | 490.7km | >200km | BAIXA |
| A051 | PIUM | TO | Automatica | Operante | 2016-04-05 | — | nenhuma | 491.2km | >200km | BAIXA |
| A040 | MATEIROS | TO | Automatica | Operante | 2012-10-24 | — | nenhuma | 508.1km | >200km | BAIXA |
| 82188 | BREVES | PA | Convencional | Operante | 1970-08-31 | — | completa | 519.5km | >200km | BAIXA |
| A228 | BREVES | PA | Automatica | Pane | 2017-10-19 | — | nenhuma | 519.5km | >200km | BAIXA |
| A237 | CAXIAS | MA | Automatica | Operante | 2008-07-12 | — | nenhuma | 528.7km | >200km | BAIXA |
| 82353 | ALTAMIRA | PA | Convencional | Operante | 1927-04-23 | — | completa | 531.0km | >200km | BAIXA |
| 82145 | TRACUATEUA | PA | Convencional | Operante | 1972-09-07 | — | completa | 533.4km | >200km | BAIXA |
| A055 | LAGOA DA CONFUSAO | TO | Automatica | Operante | 2016-11-14 | — | nenhuma | 536.2km | >200km | BAIXA |
| A226 | BRAGANCA | PA | Automatica | Operante | 2008-03-10 | — | nenhuma | 536.6km | >200km | BAIXA |
| 82198 | TURIACU | MA | Convencional | Operante | 1976-07-28 | — | completa | 540.1km | >200km | BAIXA |
| A219 | TURIACU | MA | Automatica | Operante | 2008-06-09 | — | nenhuma | 540.1km | >200km | BAIXA |
| A253 | ALTAMIRA | PA | Automatica | Operante | 2018-10-24 | — | nenhuma | 545.1km | >200km | BAIXA |
| A053 | ALMAS | TO | Automatica | Operante | 2016-03-31 | — | nenhuma | 554.6km | >200km | BAIXA |
| A203 | SAO LUIS | MA | Automatica | Pane | 2003-01-28 | — | parcial | 554.7km | >200km | BAIXA |
| A227 | SOURE | PA | Automatica | Pane | 2008-04-26 | — | nenhuma | 555.5km | >200km | BAIXA |
| A052 | SANTA ROSA DO TOCANTINS | TO | Automatica | Operante | 2015-08-13 | — | nenhuma | 564.4km | >200km | BAIXA |
| A206 | CHAPADINHA | MA | Automatica | Operante | 2008-09-16 | — | nenhuma | 565.5km | >200km | BAIXA |
| A215 | SALINOPOLIS | PA | Automatica | Operante | 2008-06-13 | — | nenhuma | 571.4km | >200km | BAIXA |
| A209 | MEDICILANDIA | PA | Automatica | Operante | 2008-02-16 | — | nenhuma | 589.0km | >200km | BAIXA |
| A038 | DIANOPOLIS | TO | Automatica | Operante | 2008-08-29 | — | nenhuma | 595.7km | >200km | BAIXA |
| A019 | GURUPI | TO | Automatica | Operante | 2006-12-19 | — | nenhuma | 609.8km | >200km | BAIXA |
| A245 | PORTO DE MOZ | PA | Automatica | Operante | 2022-04-06 | — | nenhuma | 619.1km | >200km | BAIXA |
| 83228 | PEIXE | TO | Convencional | Operante | 1975-04-30 | — | completa | 631.9km | >200km | BAIXA |
| A018 | PEIXE | TO | Automatica | Operante | 2006-11-30 | — | nenhuma | 631.9km | >200km | BAIXA |
| 82184 | PORTO DE MOZ | PA | Convencional | Operante | 1928-04-22 | — | completa | 634.6km | >200km | BAIXA |
| A039 | FORMOSO DO ARAGUAIA | TO | Automatica | Operante | 2008-04-26 | — | nenhuma | 639.1km | >200km | BAIXA |
| 83235 | TAGUATINGA | TO | Convencional | Operante | 1915-12-21 | — | completa | 693.0km | >200km | BAIXA |
| A010 | PARANA | TO | Automatica | Operante | 2005-03-03 | — | parcial | 695.4km | >200km | BAIXA |
| A211 | PLACAS | PA | Automatica | Operante | 2008-02-13 | — | nenhuma | 706.1km | >200km | BAIXA |
| A054 | ARAGUACU | TO | Automatica | Operante | 2015-08-18 | — | nenhuma | 712.5km | >200km | BAIXA |
| A239 | MONTE ALEGRE | PA | Automatica | Operante | 2012-07-05 | — | nenhuma | 780.3km | >200km | BAIXA |
| A250 | SANTAREM | PA | Automatica | Operante | 2015-09-01 | — | nenhuma | 816.0km | >200km | BAIXA |
| 82246 | BELTERRA | PA | Convencional | Operante | 1971-07-31 | — | completa | 832.1km | >200km | BAIXA |
| A246 | MINA DO PALITO | PA | Automatica | Operante | 2010-09-27 | — | nenhuma | 851.4km | >200km | BAIXA |
| 82445 | ITAITUBA | PA | Convencional | Operante | 1927-12-31 | — | completa | 889.2km | >200km | BAIXA |
| A231 | ITAITUBA | PA | Automatica | Operante | 2008-02-16 | — | nenhuma | 889.2km | >200km | BAIXA |
| A232 | OBIDOS | PA | Automatica | Pane | 2012-07-04 | — | nenhuma | 928.2km | >200km | BAIXA |

Nenhuma estação ficou sem coordenada válida (`n_sem_coordenada_valida=0`
no JSON de saída).

## 4. Série Tocantinópolis — reclassificada: INDETERMINADA (igual Araguaína/Colinas), sem divergência entre os dois pontos

Coordenadas públicas de município fornecidas pelo responsável do
projeto (permitidas pela política do CLAUDE.md): sede municipal e
centroide do município de Tocantinópolis-TO (fonte: geografos.com.br,
IBGE 1721208). CHIRPS buscado ao vivo nos dois pontos (mesma função
núcleo de produção, `_buscar_prec_chirps_geom`, sem modificação),
540 meses cada, 1981-2025 — salvos em
`chirps_municipio_tocantinopolis_sede.csv` e `..._centroide.csv`,
proveniência no manifesto.

Metodologia idêntica à já usada para Araguaína/Colinas
(`proveniencia_revisao.py::classificar_pluviometro_vs_grade`, critério
documentado no próprio arquivo, reaproveitado sem alteração):

| métrica | sede municipal | centroide do município |
|---|---|---|
| correlação de anomalia, pré-1996 | 0,843 | 0,852 |
| correlação de anomalia, pós-1996 | 0,652 | 0,669 |
| % meses idênticos (±0,5mm) | 2,59% | 2,59% |
| diferença média (mm) | −17,71 | −16,77 |
| freq. zero exato (série municipal) | 1,30% | 1,30% |
| freq. zero exato (CHIRPS do ponto) | 5,56% | 5,00% |
| **classificação** | **INDETERMINADA** | **INDETERMINADA** |

**Não há divergência entre os dois pontos** — ambos convergem para
INDETERMINADA, pelo mesmo motivo (correlação de anomalia pós-1996 caiu
abaixo de 0,80, mas a diferença de frequência de zero exato também não
passa de 10 pontos percentuais — nenhum dos dois critérios "fortes" do
método bate limpo). Resultado consistente com Araguaína (INDETERMINADA,
corr. pós-1996 0,806) e Colinas (INDETERMINADA, corr. pós-1996 0,722) —
nenhuma das 3 séries municipais de `master_monthly.csv` pôde ser
confirmada como pluviômetro real ou grade pura com os critérios deste
projeto.

Contexto adicional (não entra no critério de classificação): a série
`Tocantinopolis` correlaciona 0,919 (pré-1996) e 0,648 (pós-1996) com o
CHIRPS do **envelope das fazendas** — na mesma faixa dos dois pontos
municipais, não mais nem menos parecida.

`data/pesquisa/chirps_repr/resultados_revisao_v2.json::item1_proveniencia_municipal.Tocantinopolis`
atualizado com o detalhe numérico completo dos dois pontos.

## 5. Passo a passo de download no BDMEP (para o usuário)

**Aviso**: baseado no conhecimento geral do portal — **não testado ao
vivo nesta sessão** (`bdmep.inmet.gov.br` bloqueado no proxy). Confirme
cada passo na interface, que pode ter mudado.

1. Acesse `https://bdmep.inmet.gov.br/` e crie uma conta, se ainda não
   tiver.
2. Selecione: **tipo de dado** diário; **variável** precipitação total;
   **período** 01/01/1981 até hoje (ou o máximo disponível, se o
   histórico da estação começar depois); **formato** CSV.
3. **Estações a baixar — lista final, da Tarefa 2** (ALTA + MÉDIA, 5
   estações):
   - `82659` — ARAGUAINA, TO (Convencional) — **ALTA**
   - `A044` — ARAGUATINS, TO (Automática) — MÉDIA
   - `A021` — ARAGUAINA, TO (Automática) — MÉDIA
   - `A225` — IMPERATRIZ, MA (Automática, situação Pane) — MÉDIA
   - `A224` — ESTREITO, MA (Automática) — MÉDIA
4. O BDMEP tipicamente não entrega o arquivo na hora — envia um e-mail
   com link de download depois de processar. Baixe pelo link antes que
   expire.
5. Salve cada arquivo como
   `data/pesquisa/chirps_repr/raw_externo/inmet_<codigo>.csv`
   (ex.: `inmet_82659.csv`, `inmet_A044.csv`).
6. **Falhas longas na série**: não preencher com zero nem interpolar.
   Registre o período de falha e exclua-o da amostra usada no teste
   relativo (CLAUDE.md, armadilhas 4 e 6 — ausência nunca é 0,0).

## 6. Plano da etapa seguinte (só descrito, nada implementado)

Quando os 5 arquivos do BDMEP chegarem:

1. **Controle de qualidade/homogeneidade dos próprios postos** —
   Pettitt/SNHT/Buishand/Mann-Kendall (`homogeneidade.py`, reaproveitar)
   sobre cada série individualmente, para descartar quebras espúrias do
   próprio posto (mudança de instrumento, relocação) antes de usá-lo
   como referência. Atenção especial a 82659 (ARAGUAINA, única ALTA) —
   é a estação que carrega mais peso na decisão H1 vs. H3.
2. **Série de referência regional** — combinar os postos que passarem
   o controle de qualidade (provavelmente 82659 isolado para
   1985-2005, já que é a única com cobertura completa; as 4 MÉDIA só
   ajudam a validar o período recente, pós-2007-2009).
3. **Teste relativo `serie_subst` vs. postos** — reaproveitar
   `teste_relativo_quebra.py` (metodologia já corrigida: Pettitt sobre
   razão/diferença/log-razão, não média simples), trocando a referência
   de CHIRPS/ERA5-Land pelos postos reais.
4. **Veredito final H1/H2/H3** — estado atual: H1 (quebra é artefato de
   composição) **SUSTENTADA MODERADA-FORTE** — significativo contra
   CHIRPS no envelope, não contra ERA5-Land. **Sem pluviômetro real não
   dá para separar H1 de H3** — é exatamente essa ambiguidade que
   ARAGUAINA (82659) pode resolver: se também mostrar a quebra na mesma
   época, favorece H1/H2; se for homogênea no período, favorece H3.
5. **Representatividade do CHIRPS (Etapa E.1)** — com os postos
   validados, viés/correlação de anomalia do CHIRPS (ponto de produção
   corrigido = envelope, desde a PR #80) contra observação real, por
   mês e década.

## 7. Limitações (explícitas, sem suavizar)

- **Só 1 estação ALTA em toda a região TO/MA/PA** — ARAGUAINA (82659).
  O veredito H1 vs. H3 vai depender fortemente da qualidade de um único
  posto; não há segunda fonte independente convencional igualmente
  próxima e com cobertura completa 1985-2005 para corroborar.
- As 4 estações MÉDIA são todas automáticas, começaram em 2007-2009 —
  não ajudam a resolver a quebra de 1985-2005 diretamente, só a validar
  o CHIRPS no período recente.
- **Tocantinópolis permanece INDETERMINADA** (não mais "não
  verificável") — a coordenada chegou e os dois pontos testados
  (sede/centroide) convergem, mas convergem para a mesma ambiguidade já
  vista em Araguaína/Colinas: nenhuma das 3 séries municipais do
  `master_monthly.csv` pôde ser confirmada como pluviômetro real com os
  critérios deste projeto.
- **ANA continua bloqueada** no proxy desta sessão (não retestado agora
  por já ser conhecido de rodadas anteriores).
- **H1 vs. H3 continua indeterminado** — os dados reais do BDMEP (ainda
  não baixados, dependem do usuário) são o próximo passo que pode
  resolver isso.
- Nenhum arquivo de produção (`data/serie_subst.csv`,
  `data/master_monthly.csv`, `docs/index.html`, scripts de produção)
  foi alterado — confirmado por hash idêntico antes/depois do merge com
  a main e depois de todo o trabalho desta rodada.
