# CHIRPS-REPR — Representatividade do CHIRPS e homogeneidade de `data/serie_subst.csv`

**Branch:** `claude/chirps-repr-v2` · **HEAD de partida desta rodada:** `eddb872ebd2820b5c409ec542337b568ee209559` (merge da PR #79).

Classificação de cada afirmação: **VERIFICADO** / **DIVERGENTE** / **NÃO ENCONTRADO** / **NÃO VERIFICÁVEL**.

---

## 0. ATUALIZAÇÃO — o ponto de produção está fora do envelope real das fazendas

> **ALERTA (ponto de parada do item 2 disparado — viés MENSAL, não anual)**:
> o viés anual entre o ponto de produção (A) e o envelope real zonal (B) é
> pequeno (+2,3%, dentro do limiar de 10%), mas **6 dos 12 meses excedem o
> limiar de 20%** — maio (-29%), julho (-55%, base baixa), setembro
> (+22%), outubro (+22%), novembro (+32%) e dezembro (+34%). Setembro a
> dezembro — justamente a janela onde a decisão de plantio se concentra —
> têm o produto (A) sistematicamente **mais chuvoso** que a área real (B),
> na mesma direção do viés OND já documentado em `CLAUDE.md` (armadilha
> 7), mas agora medido entre dois pontos de grade **sem nenhuma estação
> real envolvida** — ou seja, parte do viés "CHIRPS vs. estação" atribuído
> à armadilha 7 pode ser, na verdade, viés de localização, não (só) viés
> do produto de satélite. Isso **não estava isolado antes** desta rodada.

Esta seção **supera o veredito da rodada anterior** (seções 1-11, abaixo,
preservadas como registro histórico): aquela rodada usou
`FAZENDAS_LAT/LON = -7.80/-47.95` como se fosse o centroide real das
fazendas. Não é — está fora do envelope real (`data/fazendas.geojson`).
Por restrição explícita desta fase, nenhuma coordenada de fazenda, do
centroide ou do envelope aparece neste documento, em nenhuma saída ou em
mensagem de commit — nem a associação com os municípios das fazendas, só
"envelope das fazendas"/"região do envelope".

### 0.1 Origem da constante e classificação — **ERRO PROVÁVEL**

**VERIFICADO.** `FAZENDAS_LAT=-7.80`/`FAZENDAS_LON=-47.95` foi introduzida
em `d463f5a` ("atualização23", 28/07/2026, autor `coordenadorpcpsnb-ctrl`),
em `scripts/update_indices.py` à época, com o comentário:
```
# Referência: centroide das 34 fazendas Sinobras — Norte TO
FAZENDAS_LAT = -7.80    # centroide das fazendas Sinobras (Norte TO)
```
Esse comentário apresenta o valor **como** o centroide real, sem qualquer
menção a deslocamento deliberado por privacidade. O mesmo texto se repete,
idêntico, em todas as cópias/refatorações subsequentes da constante
(`_chirps.py:48-49`, `_openmeteo.py:15-16`, `scripts/_chirps_v3.py:115-116`
etc.) — nenhuma delas introduz uma justificativa de ofuscação, em ~26
commits que tocam a constante (`git log --all -S"FAZENDAS_LAT"`).

Evidência corroborante, já registrada pelo próprio projeto em rodada
anterior de pesquisa: `scripts/nmme_auditoria_chirps_sinobras.py:547-607,858`
e `scripts/chirps_v3_piloto.py` observam que -7,80/-47,95 são múltiplos
exatos de 0,05° (a resolução nativa do grid CHIRPS) — "o ponto cai
exatamente numa quina" — tratado ali como curiosidade de alinhamento de
pixel, nunca como indício de deslocamento intencional. Um valor redondo
desse tipo é estatisticamente improvável como centroide geodésico de um
polígono irregular de 34 fazendas — mais consistente com placeholder
aproximado do que com cálculo real.

`CLAUDE.md:385` (onde a constante está documentada) foi escrita por
`57c3afb` (10/09/2026, autor "Claude") — só documentou o valor
pré-existente, não o derivou nem o explicou.

**Classificação: ERRO PROVÁVEL**, não OFUSCAÇÃO DOCUMENTADA. Não é ERRO
CONFIRMADO porque a intenção de quem escreveu `d463f5a` não pode ser
provada sem perguntar diretamente — mas a ausência total de qualquer
rationale de ofuscação em todos os commits que tocam a constante, mais o
próprio projeto já ter notado e descartado o padrão numérico suspeito como
"curiosidade de pixel" (não como privacidade), tornam OFUSCAÇÃO
DOCUMENTADA insustentável pela evidência disponível neste repositório.

### 0.2 Consumidores e dependência de `serie_subst.csv`/`master_monthly.csv`

| Arquivo | Linhas | Uso | Caminho até produção? |
|---|---|---|---|
| `scripts/_chirps.py` | 48-49, 343 | Define a constante; `buscar_prec_chirps` | **Sim** — estágio 1 da cascata |
| `scripts/_openmeteo.py` | 15-16, 139 | Define a constante; `buscar_prec_openmeteo` | **Sim** — estágio 3 da cascata e fallback de `update_dashboard.py` |
| `scripts/fetch_monthly_data.py` | 54-55, 288, 317 | Chama `buscar_prec_chirps`/`buscar_prec_openmeteo` | **Sim** — caminho direto para `serie_subst.csv`, via `update.yml` dia 21 |
| `scripts/update_dashboard.py` | 31, 35, 55-64 | Importa `buscar_prec_openmeteo`; estende a série antes de treinar SARIMAX/recalcular BH | **Sim** — fallback, só dispara se a série estiver desatualizada |
| `scripts/_chirps_v3.py`, `chirps_v3_piloto.py`, `nmme_*.py`, `chirps_v3_sensibilidade_espacial.py` | (ver inventário completo da rodada) | Redefine/usa a constante em pilotos/pesquisa | Não — sem caminho até `docs/index.html` ou os modelos de produção |
| `CLAUDE.md` | 385 | Documenta | — |
| `data/master_monthly.csv` | — | **NÃO depende** | **Não** — ver abaixo |

**VERIFICADO — `data/master_monthly.csv` não depende da constante.**
`scripts/update_indices.py::atualizar_master_monthly()` (linhas 1545-1627)
só grava `nino34`/`oni`/`tsa`/`pdo` para meses novos; o próprio docstring
afirma: "Colunas que não vêm dessa fonte (estações, clim, anom, soi) ficam
vazias — não inventadas." Confirmado nos dados: as colunas
`Araguaina`/`Colinas`/`Tocantinopolis`/`prec_reg` têm seu último valor em
12/2025; as 10 linhas seguintes (01/2026-10/2026) estão vazias nessas 4
colunas — não há nenhum caminho de código até `FAZENDAS_LAT/LON`.

**Achado novo — dentro da própria cascata, um estágio já usa o envelope
real, outro não.** `scripts/_chirps.py::buscar_prec_chc_preliminar_zonal`
(linha 378) calcula zonal stats com `_farm_geometry.poligono()` — o
envelope real, não a constante. Confirmado em `data/serie_subst.csv`: das
550 linhas, só 10 (01/2026-10/2026) têm `fonte` preenchida — são as únicas
já buscadas pelo pipeline ao vivo (as 540 anteriores já existiam no
primeiro commit do repositório, fora do escopo de código auditável).
Dessas 10: 09/2026 (`CHIRPS`) e 10/2026 (`OpenMeteo-ERA5`) usam o ponto
ERRADO; **08/2026 (`CHC-Preliminar`) já usa o envelope real** — mesmo mês
da cascata, dois métodos de georreferenciamento diferentes.

### 0.3 Comparação A (ponto de produção) vs. B (zonal, envelope real) vs. C (centroide_envelope)

Obtido nesta rodada: CHIRPS completo 1981-2025 no envelope real zonal (B,
`buscar_prec_chirps_zonal`, reaproveitada sem alteração) e no centroide do
envelope (C, via `_geometria_ponto`+`_buscar_prec_chirps_geom`, também
reaproveitadas) — ambas em blocos de ~10 anos, 540/540 meses obtidos. O
centroide foi calculado em memória (shapely) e nunca impresso/gravado —
só usado para montar a geometria da chamada.

**Viés mensal A vs. B (CHIRPS, climatologia 1981-2025, n=45 anos):**

| Mês | A (ponto produção) mm | B (zonal envelope) mm | Viés | % sobre B |
|---|---|---|---|---|
| jan | 265,8 | 263,7 | +2,1mm | +0,8% |
| fev | 261,5 | 290,7 | -29,2mm | -10,0% |
| mar | 278,4 | 312,3 | -34,0mm | -10,9% |
| abr | 219,0 | 228,0 | -9,1mm | -4,0% |
| mai | 64,8 | 91,9 | -27,0mm | **-29,4%** |
| jun | 13,8 | 16,4 | -2,6mm | -15,8% |
| jul | 2,2 | 4,9 | -2,7mm | **-54,8%** (base muito baixa) |
| ago | 8,4 | 9,5 | -1,1mm | -11,3% |
| set | 44,3 | 36,4 | +7,9mm | **+21,7%** |
| out | 133,6 | 109,9 | +23,7mm | **+21,5%** |
| nov | 195,8 | 148,0 | +47,8mm | **+32,3%** |
| dez | 250,9 | 187,3 | +63,6mm | **+33,9%** |
| **Anual** | 1.738,4 | 1.698,9 | +39,5mm | **+2,3%** |

A vs. C (centroide — ponto único, não zonal) dá o mesmo padrão
(set +19,8%, out +11,9%, nov +30,4%, dez +36,5%, anual +2,1%) —
confirma que o padrão não é artefato da escolha zonal-vs-ponto, é do
deslocamento espacial em si.

**P10/P50/P90 (CHIRPS, n=45 anos):**

| Período | A P10/P50/P90 (mm) | B P10/P50/P90 (mm) |
|---|---|---|
| set-out | 107,6 / 178,6 / 245,1 | 83,3 / 136,4 / 219,9 |
| out-dez | 454,7 / 557,4 / 751,7 | 299,8 / 424,9 / 580,0 |

O ponto de produção superestima a cauda baixa (P10) de out-dez em
quase 155mm sobre o que a área real registraria — relevante para o
cenário "seco" do balanço hídrico.

**Alerta de ponto de parada (item 2): DISPAROU — critério mensal, não
anual.** Viés anual +2,3% (abaixo do limiar de 10%), mas 6/12 meses
excedem o limiar de 20% (mai, jul, set, out, nov, dez). Conclusão do item
2 aqui, como instruído; seguindo para os itens 3-5.

### 0.4 Correspondência de `serie_subst` pós-1996 com o envelope — achado central desta rodada

**VERIFICADO**, 360 meses comparados (1996-2025) em cada caso:

| Referência | % meses idênticos (±0,5mm) | Correlação de anomalia |
|---|---|---|
| B — zonal envelope real (CHIRPS) | **21,9%** | **0,995** |
| C — centroide envelope (CHIRPS) | 13,6% | 0,988 |
| A — ponto de produção, CHIRPS (o mesmo usado por `fetch_monthly_data.py`) | **5,6%** | **0,745** |
| C — centroide envelope (ERA5-Land) | 4,7% | 0,707 |

`serie_subst.csv` pós-1996 é **dramaticamente mais parecida com o
envelope real** (corr. anomalia 0,995) do que com o próprio ponto que a
produção usa para buscar dados hoje (corr. anomalia 0,745). Isso é
evidência direta e nova de que, qualquer que tenha sido o processo que
montou/atualizou `serie_subst.csv` historicamente, ele está **muito mais
alinhado com a área real das fazendas do que com `FAZENDAS_LAT/LON`** —
reforça que a constante errada é um artefato recente/pontual do código
(provavelmente introduzido isoladamente em `d463f5a`, sem nunca ter sido
usada para montar o histórico), não a referência que gerou a série. Não é
suficiente para provar a origem exata (ver seção 6, herdada, sobre
"NÃO VERIFICÁVEL que serie_subst seja idêntica a uma captura única de
hoje") — mas muda a leitura de qual ponto espacial é mais plausível como
referência histórica real.

ERA5-Land no centroide (obtido depois, nesta mesma rodada, após retentativa
por rate limit do Open-Meteo) correlaciona PIOR com `serie_subst`
(0,707) que o próprio CHIRPS no ponto errado (0,745) — não contradiz o
achado acima, é o viés de **produto** já documentado em `CLAUDE.md`
(armadilha 7: ERA5 subestima sistematicamente, razão mediana 0,882,
contra 0,998 do CHIRPS) somando-se ao viés de localização, não
cancelando-o.

### 0.5 Veredito H1/H2/H3 — revisado com a referência correta

**Teste absoluto (Pettitt/SNHT/Buishand+MK/Sen) em B e C, setembro:**
nenhum dos dois atinge significância Bonferroni (p=0,0225, limiar
0,0042) — mesmo padrão da rodada anterior (quebra significativa só em
`serie_subst`, ausente nas referências independentes absolutas). SNHT
aponta ano de quebra 1993 em ambos (coincide com a hipótese), mas sem
limiar de significância formal aplicado aqui. MK mostra tendência de
queda significativa em setembro tanto em B (p=0,0032) quanto em C
(p=0,0028) — mesmo achado "separado" já visto nas 3 séries municipais na
rodada anterior.

**Teste relativo (Pettitt na razão `serie_subst`/referência) — MUDA de
resultado com a referência correta.** Contra B (zonal, correta): set
p=0,0103 (sig. FDR, não Bonferroni), **out p=0,00117 (sig. Bonferroni)**,
**nov p=0,0000490 (sig. Bonferroni)**. Contra C (centroide): mesmo padrão
(out p=0,00027, nov p=0,00082, ambos sig. Bonferroni). Isso é o
**oposto** do resultado da rodada anterior (nenhuma das 6 variantes
testadas contra o ponto errado/ERA5-Land foi significativa, p>0,08 em
todas). **Contra ERA5-Land no centroide (C), o teste relativo
continua NÃO significativo** (set p=0,177, out p=0,339, nov p=0,651,
todos p>0,08) — a corroboração nova é específica do CHIRPS (zonal e
centroide), ausente via ERA5-Land mesmo com a referência espacial
corrigida.

**Ressalva honesta, não escondida**: B/C têm tendência de queda
*monotônica* significativa em setembro (MK), não necessariamente uma
quebra pontual — uma razão com tendência no denominador pode produzir um
"ponto de quebra" no teste de Pettitt sem que exista uma quebra
discreta real em `serie_subst`. Este round não separou tendência de
quebra na série relativa (exigiria remover a tendência de B/C antes do
Pettitt, não feito aqui) — por isso a evidência relativa nova é tratada
como corroboração **parcial**, não confirmação definitiva.

- **H1 (artefato de composição): SUSTENTADA (MODERADA-FORTE)** — elevada
  de "SUSTENTADA (MODERADA)". Mudou porque: (a) o teste absoluto
  permanece como na rodada anterior (quebra robusta só em `serie_subst`);
  (b) o teste relativo, que antes **não corroborava** (testado contra o
  ponto errado), agora **corrobora em out/nov mesmo após Bonferroni**,
  testado contra a referência metodologicamente correta (envelope real);
  (c) a correspondência pós-1996 (seção 0.4) é evidência adicional,
  independente, de que a série historicamente não foi montada a partir do
  ponto que a produção usa hoje. Não elevada a "FORTE" pela ressalva de
  tendência-vs-quebra acima, não resolvida nesta rodada.
- **H2 (clima real): INDETERMINADA.** Inalterado — sem pluviômetro real.
- **H3 (CHIRPS inomogêneo): INDETERMINADA.** Inalterado.

**Diferença explícita em relação ao veredito anterior**: a rodada
anterior (seção 6, abaixo) classificou H1 como "SUSTENTADA (MODERADA)"
com o teste relativo **não corroborando**. Esta rodada mantém a
classificação geral na mesma faixa textual mas com **mais força
interna** (teste relativo agora corrobora com a referência certa) —
registrado como upgrade dentro da faixa "moderada", não um salto para
"forte", pela ressalva de tendência.

### 0.6 Inventário de estações — NÃO REFEITO NUMERICAMENTE nesta rodada

**NÃO VERIFICÁVEL.** Uma tentativa de reconsultar o catálogo de estações
do INMET (só metadado — nome/lat/lon/situação, não dado de precipitação)
foi bloqueada pelo classificador de permissão do ambiente desta sessão
("[Unauthorized Access]"), a mesma barreira já documentada em rodada
anterior para dados de precipitação, agora também para o catálogo. Sem
recapturar o catálogo, não há como recalcular distâncias numéricas/faixas
contra o envelope real com confiança nesta rodada — inventar uma
distância a partir de memória não verificada violaria a regra de não
inventar dados.

**O que é seguro afirmar sem dado novo**: toda a tabela de distâncias da
seção 4.1 (abaixo) foi calculada contra o ponto ERRADO — deve ser tratada
como **DIVERGENTE** até ser recalculada contra o envelope real. A
direção da correção não pode ser presumida (alguns candidatos podem ficar
mais perto, outros mais longe) sem o catálogo e o cálculo reais.
**Ação recomendada para a próxima rodada com rede/permissão disponível**:
reobter o catálogo INMET (metadado) e recalcular haversine contra o
centroide em memória, sem gravar a coordenada em nenhum arquivo — só as
faixas (<50/50-100/100-200km) e a prioridade recalculada.

### 0.7 Impacto estimado e plano de correção (3 opções, não implementado)

**Impacto real medido, não hipotético**: dos 550 meses de
`serie_subst.csv`, só 10 (01/2026-10/2026) foram de fato buscados pelo
pipeline ao vivo (ver 0.2). Desses, 9 usam o ponto ERRADO (8 `CHIRPS` +
1 `OpenMeteo-ERA5`); 1 (`CHC-Preliminar`, 08/2026) já usa o envelope real.
`update_dashboard.py` tem o mesmo fallback de ponto errado disponível
para estender a série antes de treinar o SARIMAX/recalcular o BH, mas só
dispara quando a série está desatualizada. Downstream, por ordem de
exposição: climatologia de referência (todo o BH e os cenários) >
SARIMAX (treina sobre a série completa, incluindo os meses no ponto
errado) > gatilhos SECA/EXCESSO (dependem de ONI/RONI, não de
precipitação — impacto indireto, menor).

| Opção | Como | Prós | Contras | Privacidade | Esforço |
|---|---|---|---|---|---|
| (i) Ponto corrigido | Trocar a constante nos 3 módulos | Mudança mínima | Ainda é ponto único (mesma limitação que motivou o zonal); versionar o valor novo exige cuidado para não expor a localização real em comentário | **Risco alto** se commitado com comentário que o rotule como fazenda real | Baixo |
| (ii) Média zonal do envelope | Trocar `buscar_prec_chirps`/`buscar_prec_openmeteo` por `buscar_prec_chirps_zonal` (já em produção via CHC-Preliminar) | Reaproveita código já provado; não expõe nenhuma coordenada nova (polígono já é público no repo); resolve a limitação estrutural do ponto único | ClimateSERV zonal é mais lento/instável (visto nesta pesquisa: blocos de ~10 anos, retentativas); Open-Meteo não tem equivalente zonal nativo | **Nenhum risco novo** | Médio |
| (iii) Média ponderada por pixel/área (polígonos reais) | Adaptar `teste_poligonos_offline.py` (já escrito, não executado) | Mais fiel à área real das 34 fazendas | Exige os 37 polígonos reais, que o projeto decidiu não versionar (armadilha 8) — precisaria de mecanismo de segredo/arquivo externo persistente | **Mais delicado** | Alto |

**Testes de regressão por opção**: (i) precisa de novo fixture em
`tests/test_fetch_fallback.py`; (ii) precisa rodar
`test_teste_poligonos_offline.py`-style e os 3 modos de falha de
`test_fetch_fallback.py` contra `buscar_prec_chirps_zonal`, que hoje
"continua fora do pipeline automático... ainda não foi testado sob os
três modos de falha" (armadilha 8); (iii) toda a suíte de
`test_teste_poligonos_offline.py` (14 testes) já existe, mas precisa de
infraestrutura nova para rodar automaticamente com o arquivo externo.

**Recomendação preliminar (não decidida)**: (ii) reaproveita mais código
já em produção (o próprio CHC-Preliminar) com o menor risco de
privacidade — mas a escolha final e a implementação ficam para uma fase
de correção separada, só quando autorizada.

### 0.8 Limitações e lacunas desta rodada

- INMET (catálogo de estações) — nova tentativa bloqueada pelo
  classificador de permissão do ambiente; sem recálculo numérico de
  distâncias/faixas (seção 0.6).
- ERA5-Land no centroide do envelope: a primeira tentativa retornou HTTP
  429 (rate limit); obtida com sucesso numa retentativa (540/540 meses)
  ainda nesta rodada — correlaciona pior com `serie_subst` que o CHIRPS
  no ponto errado (viés de produto do ERA5, já documentado na armadilha
  7, somado ao viés de localização) e o teste relativo contra ela não é
  significativo em nenhum mês (ver 0.5) — a corroboração nova do teste
  relativo é específica do CHIRPS.
- Open-Meteo não tem equivalente de API zonal (só ponto) — a comparação
  B (zonal) só foi possível para CHIRPS, não para ERA5-Land.
- O teste relativo novo (0.5) não separa tendência monotônica de quebra
  pontual na série relativa — ressalva já registrada, não resolvida.
- Mesma limitação de rodadas anteriores: ANA continua bloqueada; H2/H3
  continuam sem confirmação por pluviômetro real.
- Esta atualização não foi aplicada a nenhum arquivo de produção, modelo,
  cenário, balanço hídrico, gatilho, dashboard ou PR — só pesquisa.

### 0.9 Commit, varredura e hashes protegidos

Ver rodapé do relatório (seção "Registro desta rodada", ao final do
documento) para hash do(s) commit(s), resultado da varredura de
privacidade e confirmação dos hashes protegidos antes/depois.

---

## 0bis. VEREDITO FINAL — com dados reais INMET/BDMEP (04–08/12/2026)

**Esta seção substitui, para fins de decisão, o veredito H1 SUSTENTADA
(MODERADA-FORTE) da seção 1/6 abaixo** — aquele veredito foi calculado
só entre fontes de satélite (CHIRPS × ERA5-Land), sem nenhum pluviômetro
real. Esta rodada finalmente teve acesso a 5 estações INMET reais
(catálogo disponibilizado manualmente em `d7d7ee9`, dados diários do
BDMEP disponibilizados em `b2d73c9`) e o resultado muda a conclusão.
As seções 1-11 abaixo ficam preservadas como registro histórico do que
foi concluído com a evidência disponível em cada momento — não foram
apagadas, mas **não são mais a conclusão vigente**.

### 0bis.1 Controle de qualidade (diário → mensal)

5 estações: `82659` (ARAGUAINA/TO, convencional, 1984–2026), `A021`
(ARAGUAINA/TO, automática, 2007+), `A044` (ARAGUATINS/TO, automática,
2009+, **9,6km da borda do envelope — a mais próxima**), `A224`
(ESTREITO/MA, automática, 2008+), `A225` (IMPERATRIZ/MA, automática,
situação **Pane**, 2008+). Parser e QC em
`scripts/pesquisa/chirps_repr/qc_inmet_real.py`: mês só é aceito se
**todos** os dias do calendário tiverem valor válido (mesma disciplina
de `_chirps.py`/`_openmeteo.py` de produção); `null` nunca vira zero;
sequência ≥5 dias com o mesmo valor não-zero é tratada como sensor
travado (excluída); valor ≥30mm seguido de ≥3 dias em 0/`null` com pelo
menos 1 `null` bruto no meio é tratado como acumulado de falha
(excluído) — limiares documentados no docstring do script, nunca
aplicados silenciosamente.

| estação | dias brutos | % ausente (bruto) | meses válidos | período válido |
|---|---|---|---|---|
| 82659 | — | 0,09% | 497 | 1984-09 a 2026-11 |
| A021 | — | 25,34% | 121 | 2007-02 a 2026-11 |
| A044 | — | 28,27% | 128 | 2009-04 a 2026-11 |
| A224 | — | 31,66% | 129 | 2008-04 a 2026-11 |
| A225 | — | 20,95% | 156 | 2008-04 a 2024-10 |

(`data/pesquisa/chirps_repr/raw_externo/qc_resumo_inmet_real.json`;
séries mensais em `inmet_<codigo>_mensal.csv` no mesmo diretório.)
`82659` tem **246/252 meses válidos (97,6%) em 1985-2005** — cobertura
excelente para testar a quebra. As 4 automáticas começam em 2007-2009,
**não cobrem o período da quebra** — usadas só para representatividade
recente do CHIRPS (0bis.3), nunca para o teste de quebra.

### 0bis.2 Homogeneidade de `82659`

**Limitação central, declarada e não contornada**: nenhuma estação
vizinha tem cobertura comparável (as 4 automáticas começam 23-25 anos
depois) — a homogeneidade de `82659` **não pode ser verificada por
dupla-massa/comparação com posto vizinho** nesta rodada. Testada só
internamente e contra satélite no mesmo ponto
(`scripts/pesquisa/chirps_repr/homogeneidade_82659.py`,
`data/pesquisa/chirps_repr/homogeneidade_82659.json`):

- Série anual (34 anos completos, 1985-2025): Pettitt K=94, **p=0,54**
  (não significativo).
- Acumulado ago-nov anual (41 anos): Pettitt K=102, **p=0,83** (não
  significativo).
- Contra CHIRPS no **mesmo ponto** da própria estação (486 meses
  sobrepostos, 1984-2025), Pettitt na diferença mês a mês ago-nov:
  p entre 0,57 e 1,0 em todos os 4 meses — nenhuma quebra detectada.
- Contra ERA5-Land no mesmo ponto: **indisponível nesta rodada**
  (Open-Meteo com rate-limit/conexão instável persistente mesmo com
  retry e backoff de até 60s — registrado como lacuna, não forçado).

`82659` aparece internamente homogênea pelos testes aplicáveis, mas a
ausência de um vizinho de cobertura comparável é uma limitação real,
não resolvida.

### 0bis.3 Veredito H1/H2/H3 — com `82659` (único posto com cobertura do período)

Teste relativo (Pettitt sobre a diferença `posto - fonte`, mês a mês
ago-nov, `scripts/pesquisa/chirps_repr/veredito_h1h2h3.py`,
`data/pesquisa/chirps_repr/veredito_h1h2h3_dados_reais.json`), com
Bonferroni/FDR sobre os 12 testes (3 fontes × 4 meses):

| fonte vs. 82659 | ago (p) | set (p) | out (p) | nov (p) |
|---|---|---|---|---|
| `serie_subst` | 0,79 | 0,23 | 0,30 | 0,14 |
| CHIRPS-envelope | 0,59 | 1,00 | 0,11 | 1,00 |
| ERA5Land-envelope | 0,12 | 0,84 | 1,00 | 0,17 |

**Nenhum dos 12 testes é significativo a p<0,05** (o menor é p=0,11) —
nem antes nem depois de Bonferroni/FDR. Interessante: o ano apontado
pelo teste `serie_subst` vs. `82659` em setembro é **1996**, bem
próximo do ano historicamente suspeito — mas com p=0,23, não é
estatisticamente significativo dado o ruído da comparação (87km de
distância, 1 único posto).

**Veredito**: nenhuma das 3 fontes mostra quebra relativa
estatisticamente significativa contra o único pluviômetro real
disponível. Lido pela regra pedida (quebra só em `serie_subst` → H1;
em todas → H2; só em CHIRPS/ERA5 e ausente no posto → H3; resto →
INDETERMINADO), o padrão observado é **nenhuma quebra significativa em
nenhuma fonte** → **INDETERMINADO**, não H1.

**Isso NÃO é a mesma coisa que "H1 rejeitada"**: ausência de
significância com 1 único posto a 87km é evidência fraca, não prova de
ausência de quebra. O veredito correto, honesto com o tamanho da
amostra, é: **a suspeita de H1 (artefato de composição), sustentada
nas rodadas anteriores só por comparação satélite-satélite, não se
confirma contra o único pluviômetro real disponível — mas a amostra
(n=1 posto) é pequena demais para a rejeitar com confiança também.
Classificação final: INDETERMINADO**, revisando para baixo a
classificação anterior de SUSTENTADA (MODERADA-FORTE).

### 0bis.4 Representatividade do CHIRPS (Etapa E.1) — com dados reais

CHIRPS no ponto de cada estação vs. a série mensal real (QC aplicado),
`scripts/pesquisa/chirps_repr/representatividade_chirps.py`,
`data/pesquisa/chirps_repr/representatividade_chirps_estacoes.json`:

| estação | dist. envelope | n meses | correlação | RMSE | KGE | acerto seco/chuvoso |
|---|---|---|---|---|---|---|
| **A044** (Araguatins) | **9,6km** | 126 | 0,912 | 52,0mm | **0,906** | 92,1% |
| 82659 (Araguaína) | 87,2km | 486 | 0,918 | 52,1mm | 0,891 | 91,4% |
| A021 (Araguaína) | 87,2km | 119 | 0,911 | 54,8mm | 0,889 | 94,1% |
| A225 (Imperatriz, Pane) | 67,8km | 156 | 0,842 | 72,8mm | 0,749 | 93,6% |
| A224 (Estreito) | 69,6km | 128 | 0,772 | 79,4mm | 0,517 | 85,9% |

**A044, a estação mais próxima do envelope real (9,6km), tem a melhor
representatividade do CHIRPS entre as 5** (KGE=0,906) — um resultado
tranquilizador para o uso do CHIRPS no envelope. `A224` (Estreito) é a
pior (KGE=0,517), com viés forte e positivo em jan-mar (+83 a +109mm) —
sinal de que o CHIRPS pode superestimar bastante em alguns pontos
específicos fora do envelope, não generalizável para a região toda.

Viés por mês de `82659` com CHIRPS no próprio ponto: positivo em
jan-mai (+0,5 a +12,2mm), negativo em jun-dez (−2,5 a −14,9mm) — mais
forte em out-dez, mesma direção (CHIRPS mais baixo que a estação) já
registrada anteriormente neste relatório para outras comparações.

**POD/FAR de dia de chuva e data de início da chuvosa (pedido para
A044): não calculado nesta rodada.** A função núcleo de produção
reaproveitada aqui (`_buscar_prec_chirps_geom`) só agrega e devolve
totais mensais, por desenho — não preserva o registro diário bruto.
Calcular POD/FAR exigiria uma chamada separada ao ClimateSERV
preservando os dados diários, fora do que as funções de produção já
existentes expõem. Registrado como lacuna explícita
(`representatividade_chirps.py::pod_far_chuva`), não estimado nem
contornado.

### 0bis.5 Recomendação

**Como H1 não foi confirmada nem rejeitada com confiança (INDETERMINADO,
não SUSTENTADA)**, não se recomenda nenhum tratamento/homogeneização de
`data/serie_subst.csv` nesta fase — seria uma correção para um problema
que os dados disponíveis não confirmam existir. Se o usuário quiser
reduzir essa incerteza no futuro, o caminho mais direto é: (a) obter
mais estações convencionais de cobertura longa na região (não
automáticas, que não cobrem o período da quebra), e/ou (b) obter dados
de 1-2 postos ANA (pluviométricos, história mais longa que o INMET
convencional em algumas regiões) quando o bloqueio de rede permitir.
Nenhuma mudança de código/dados de produção é proposta aqui.

**Resumo executivo (linguagem acessível)**: investigamos se uma
mudança estranha nos dados de chuva históricos (por volta de 1994-96)
era um problema real do clima, do satélite que usamos, ou simplesmente
um erro de como os dados antigos foram montados. Com satélites, a
pior hipótese (erro de montagem) parecia a mais provável. Mas quando
comparamos com um posto de chuva real (87km da área das fazendas, o
único com histórico longo que conseguimos acesso até agora), essa
mudança não aparece de forma clara — o que quer dizer que ainda não
temos certeza do que causou aquele comportamento estranho há 30 anos.
A boa notícia prática: o satélite (CHIRPS) que o painel usa hoje
concorda bem com o posto de chuva real MAIS PRÓXIMO da área das
fazendas (9,6km), o que dá confiança de que os números atuais do
painel são razoáveis — a incerteza é só sobre um trecho antigo e
específico da série histórica (1994-96), que não afeta a previsão
usada para decidir a época de plantio hoje.

### 0bis.6 Verificações desta rodada

Hashes de `data/serie_subst.csv`/`data/master_monthly.csv`/
`docs/index.html` confirmados idênticos antes/depois (nada em produção
tocado). Varredura de privacidade (itens proibidos da política
vigente: polígono individual de fazenda, nome de fazenda, série por
fazenda, credencial) sem ocorrências. Coordenadas das 5 estações e do
município de Tocantinópolis usadas livremente — são dado público de
estação/município, permitido pela política do CLAUDE.md. Catálogos
INMET movidos de `scripts/pesquisa/chirps_repr/` para
`data/pesquisa/chirps_repr/raw_externo/` por organização (mesmo
conteúdo/hash, só o caminho).

---

## 1. Resumo executivo

A série histórica de chuva usada no sistema (`data/serie_subst.csv`) tem uma quebra estatística real em setembro, por volta de 1994 — isso já era sabido. A pergunta desta fase era: essa quebra é um **sinal climático real**, um **problema do próprio CHIRPS** (satélite), ou um **artefato de como a série foi montada** (emenda de fontes diferentes)? A resposta, com os dados disponíveis nesta rodada, aponta para **artefato de composição (H1)**: quando comparamos a mesma série com CHIRPS completo e com outra reanálise (ERA5-Land) no mesmo ponto, nenhuma das duas mostra quebra no mesmo ano — os sinais fracos que elas têm aparecem em anos diferentes e dispersos (2006, 1990, 2002, 1989), e desaparecem depois de corrigir para múltiplos testes. Isso é consistente com a quebra vir de uma **troca de fonte dentro da própria `serie_subst.csv`** por volta de 1996, não de um evento climático real nem de um defeito do satélite. Não foi possível confirmar isso com pluviômetros de verdade nesta rodada — a ANA continua bloqueada e o INMET só deu acesso ao catálogo de estações, não aos dados de chuva. **Achado novo e relevante para decisão**: as 3 séries "municipais" usadas para a parte antiga da série (1981-1995) são estatisticamente indistinguíveis de dados de satélite/grade (correlação >0,88 com CHIRPS), não de pluviômetro — reforça que rotular esse trecho como "MERRA-2" ou "estação" no README é uma afirmação não sustentada pelos dados do próprio repositório.

## 2. HEAD de partida e verificação de rede

| Item | Status |
|---|---|
| HEAD main confirmado | `eddb872ebd2820b5c409ec542337b568ee209559` — **VERIFICADO**, sem commits posteriores no momento do início |
| Branch `claude/chirps-repr` criada a partir desse HEAD | **VERIFICADO** |
| CHIRPS / ClimateSERV | **ACESSÍVEL** |
| Open-Meteo archive (ERA5-Land) | **ACESSÍVEL** |
| Copernicus CDS / MERRA-2 (GES DISC) | **BLOQUEADA** (fora de escopo desta fase, por decisão prévia) |
| ANA (Hidroweb, hidrowebservice) | **BLOQUEADA** — confirmado de novo nesta rodada (403 no proxy, com e sem User-Agent de navegador) |
| INMET `apitempo.inmet.gov.br` — catálogo de estações | **ACESSÍVEL** (precisa de User-Agent de navegador; o padrão do curl era rejeitado pelo próprio servidor do INMET) |
| INMET `apitempo.inmet.gov.br` — endpoint de dados históricos | **BLOQUEADA na prática** — devolve HTTP 204 vazio mesmo para estação/período válidos, com sinais de proteção anti-bot do próprio INMET (cookies de sessão, CSP do domínio). Não foi contornado, por instrução explícita. |
| BDMEP (`bdmep.inmet.gov.br`) | **BLOQUEADA** no proxy |

## 3. Composição de `serie_subst.csv` e causa da defasagem

**Composição histórica: NÃO VERIFICÁVEL pelo histórico git deste repositório.** O primeiro commit do repositório (`e00984e`, 20/07/2026) já contém `data/serie_subst.csv` completo, 1981-2025 (540 meses), **sem coluna de fonte** — ou seja, a emenda entre o trecho pré-1996 e o pós-1996 não deixou nenhum rastro de commit neste repositório; ela já existia pronta antes do repositório começar a ser versionado. O mesmo vale para as 3 colunas municipais de `data/master_monthly.csv` (mesmo commit `e00984e`). Isso **confirma e reforça** um achado documentado em fase anterior (`docs/nmme-fase2c2-auditoria-observacional-historica.md:38`): o rótulo "MERRA-2" do `README.md` é a única evidência disponível para a origem do trecho pré-1996, e **não é verificável a partir deste repositório**.

**Mecanismo de atualização atual — VERIFICADO:** `scripts/fetch_monthly_data.py` roda via `.github/workflows/update.yml` (dia 21 do mês) e `indices_semanal.yml`, com cascata CHIRPS Final → CHC-Preliminar → Open-Meteo ERA5-Land (`scripts/fetch_monthly_data.py:20-46`). O último mês real em `data/serie_subst.csv` nesta branch é **10/2026** (`out/2026, fonte=OpenMeteo-ERA5`).

**Causa da defasagem reportada por `verificar_dashboard.py` sem a flag — VERIFICADO:** o verificador exige continuidade até o mês anterior ao mês corrente; hoje (02/12/2026) isso exige novembro/2026, que ainda não foi publicado por nenhuma das 3 fontes da cascata — gap normal do calendário operacional (`update.yml` só roda dia 21), não um bug. Confirmado rodando o verificador real: `REPROVADO` sem a flag, `APROVADO` com ela, igual ao comportamento já documentado.

## 4. Inventário de postos e proveniência das séries municipais

### 4.1 Postos INMET candidatos (metadado apenas — sem dado de precipitação disponível nesta rodada)

| Código | Nome | UF | Tipo | Situação | Início | Faixa* | Prioridade |
|---|---|---|---|---|---|---|---|
| 82659 | Araguaína | TO | Convencional | Operante | 1984-08 | 50-100km | **ALTA** — cobre quase toda a janela crítica 1985-2005 |
| 82861 | Conceição do Araguaia | PA | Convencional | Operante | 1920-03 | 100-200km | **ALTA** — registro centenário |
| A021 | Araguaína | TO | Automática | Operante | 2007-01 | 50-100km | MÉDIA — só pós-2007, não cobre a quebra |
| A049 | Colinas do Tocantins | TO | Automática | Operante | 2016-11 | 50-100km | ver nota abaixo |
| A205/A020/A224/A043 | Carolina/Pedro Afonso/Estreito/Campos Lindos | MA/TO/MA/TO | Automática | Operante | 2007-2012 | 50-200km | BAIXA — recentes demais |
| A048, A241, A225 | Santa Fé do Araguaia, Conceição do Araguaia (automática), Imperatriz | TO/PA/MA | Automática | **Pane** | — | — | excluídas |

*Faixa de distância ao centroide das fazendas, nunca o valor exato, por restrição explícita desta fase.

**Descartados por instrução direta** (centro/sul do TO, fora da região de interesse): Porto Nacional, Palmas, Taguatinga, Peixe.

**Achado**: **nenhuma estação chamada "Tocantinópolis" ou "Marabá" existe em nenhum dos dois catálogos INMET** (busca por nome exato nos 665+ registros de `/estacoes/T` e `/estacoes/M`) — **VERIFICADO** (ausência confirmada, não lacuna de busca).

### 4.2 ANA

**NÃO ENCONTRADO / NÃO VERIFICÁVEL** — a API e o portal da ANA permaneceram bloqueados nesta sessão mesmo após a tentativa de liberação; nenhum catálogo de posto ANA pôde ser consultado.

### 4.3 Proveniência das 3 séries municipais — REVISADO (v2)

**A classificação da rodada anterior era metodologicamente fraca**: usava correlação BRUTA entre a série municipal e o CHIRPS do ponto das **fazendas** (não do município), e correlação bruta capta sobretudo a sazonalidade comum a qualquer série de chuva regional — não distingue pluviômetro de satélite. Esta revisão busca CHIRPS real no **ponto de cada município** (coordenadas públicas de estação INMET, não de fazenda — `scripts/pesquisa/chirps_repr/raw_externo/chirps_municipio_*.csv`, 540 meses cada, nova aquisição desta rodada) e usa correlação de **anomalia** (climatologia removida), % de meses idênticos, distribuição das diferenças e frequência de zero exato — critério documentado em `scripts/pesquisa/chirps_repr/proveniencia_revisao.py::classificar_pluviometro_vs_grade`.

| Série | Corr. anomalia 1981-95 | Corr. anomalia 1996-presente | % meses idênticos (±0,5mm) | Zero exato (série / CHIRPS no município) | Classificação |
|---|---|---|---|---|---|
| Araguaína | 0,919 | 0,806 | 4,6% | 1,3% / 5,4% | **INDETERMINADA** |
| Colinas | 0,922 | 0,722 | 5,6% | 4,6% / 6,1% | **INDETERMINADA** |
| Tocantinópolis | — | — | — | — | **NÃO VERIFICÁVEL** (nenhuma estação INMET com esse nome existe em nenhum catálogo consultado — sem coordenada pública confiável para buscar CHIRPS no ponto certo nesta sessão) |

**Por que INDETERMINADA, não DERIVADA DE GRADE**: a correlação de anomalia é alta nos dois subperíodos (≥0,80, favorece "grade"), mas apenas 4,6-5,6% dos meses batem dentro de ±0,5mm e a série municipal tem uma frequência de zero exato MENOR que o CHIRPS no mesmo ponto (favorece nem "grade pura" nem "pluviômetro típico" — o padrão esperado de pluviômetro é mais zeros exatos que satélite, não menos). Os dois critérios não convergem — por isso a classificação honesta é INDETERMINADA, revertendo a conclusão forte da rodada anterior. **DIVERGENTE em relação ao relatório anterior.**

**Mantido**: a estação automática A049 (Colinas do Tocantins) só começa em 2016-11 — **não pode** ser a fonte da coluna "Colinas" de `master_monthly.csv`, que tem dados desde 1981. **VERIFICADO.**

## 5. Homogeneidade por fonte e mês

Ver `data/pesquisa/chirps_repr/resultados_homogeneidade.json` para a tabela completa (12 meses × 3 fontes + diagnóstico municipal). Destaques Ago-Nov:

| Fonte | Set — p bruto | Set — p FDR | Set — Bonferroni sig. | Ano de quebra |
|---|---|---|---|---|
| `serie_subst` | 0,0028 | 0,0336 | **Sim** | ~1994 |
| CHIRPS completo | 0,0381 | 0,228 | Não | ~2006 |
| ERA5-Land | 0,0115 | 0,138 | Não | ~2002 |

Nenhuma das 3 séries municipais (diagnóstico, não confirmadas posto) mostra quebra em 1994-96 em setembro — seus próprios sinais (alguns significativos) aparecem em 2002-2006, e todas têm tendência de queda significativa (Mann-Kendall p<0,002) ao longo de todo o período 1981-2025 — um achado separado, possivelmente real, que não se confunde com a quebra pontual de `serie_subst`.

**Teste relativo** (`serie_subst` ÷ CHIRPS completo, mesmo ponto): a razão mês a mês **não** mostra quebra significativa em nenhum mês Ago-Nov (p>0,08 em todos, mesmo sem correção) — resultado mais fraco/ambíguo que o teste absoluto, registrado honestamente sem forçar uma leitura única.

**Subperíodos (anual, `serie_subst`)**: 1981-1995 média 1.706,5mm / DP 294,0mm; 1996-2025 média 1.718,2mm / DP 227,7mm — médias quase iguais, DP cai ~23% — reproduz exatamente o achado da auditoria anterior.

## 6. Veredito H1/H2/H3 — REVISADO (v2)

**Origem exata do trecho pós-1996 — item novo desta revisão**: comparando `serie_subst` pós-1996 mês a mês contra 3 candidatos obtidos/já existentes (CHIRPS ponto de produção via `buscar_prec_chirps` — a MESMA função usada por `fetch_monthly_data.py`; CHIRPS v3 no mesmo ponto; ERA5-Land via Open-Meteo), **nenhum bate com frequência suficiente**: no máximo 5,6% dos meses idênticos a ±0,5mm (CHIRPS ponto de produção), apesar de correlação bruta alta (0,89-0,92) nos três. **Conclusão: NÃO VERIFICÁVEL que `serie_subst` pós-1996 seja idêntico a nenhuma captura única de CHIRPS/ERA5 feita hoje** — mas a correlação alta e o padrão sazonal de viés (ver seção 9) são consistentes com a origem declarada ser CHIRPS (ou algo muito próximo), só que **acumulado operacionalmente mês a mês ao longo de ~29 anos** (cascata CHIRPS Final → CHC-Preliminar → ERA5-Land, cada mês possivelmente capturado num momento diferente, e o próprio CHIRPS é reprocessado/revisado ao longo do tempo pelo provedor) — não uma captura estática. Isso explica por que uma busca de hoje não reproduz os valores históricos, sem precisar presumir erro de recorte/versão.

**Teste relativo — refeito corretamente nesta revisão**: a rodada anterior testou se a MÉDIA da razão `serie_subst/CHIRPS` era diferente de 1 (teste de viés constante). O teste correto para H1 é se há uma QUEBRA (Pettitt) na série relativa em si, por volta de 1994-96 — refeito com diferença simples, razão direta e log-razão, contra CHIRPS e contra ERA5-Land, ago-nov (`scripts/pesquisa/chirps_repr/teste_relativo_quebra.py`). **Nenhum dos 8 testes é significativo**, nem bruto nem após Bonferroni/FDR (todos p>0,08). Achado qualitativo: contra **CHIRPS**, os anos de quebra mais prováveis (mesmo não significativos) caem em 1993/1997/1998 — perto da janela hipotética; contra **ERA5-Land**, caem espalhados e longe (1988, 1990, 2002, 2011, 2017) — corroboração fraca para H1 via CHIRPS, ausente via ERA5-Land.

- **H1 (artefato de composição): SUSTENTADA (MODERADA)** — rebaixada de "preliminarmente sustentada" para "moderada". A evidência mais forte continua sendo o teste **absoluto**: quebra robusta em setembro (sobrevive a Bonferroni e FDR) só em `serie_subst`, ausente/em anos diferentes em CHIRPS completo e ERA5-Land absolutos (achado da rodada anterior, mantido). O teste **relativo**, que poderia confirmar de forma mais direta, não atinge significância em nenhuma das 6 variantes novas — mas isso tem explicação plausível (a referência CHIRPS/ERA5 de hoje diverge muito da `serie_subst` histórica por razões de vintage/reprocessamento, não só por causa de uma eventual quebra, o que derruba o poder estatístico do teste relativo). Não é "forte" porque falta confirmação direta; não é "indeterminada" porque a evidência absoluta central continua de pé e não foi contradita por nenhuma nova análise.
- **H2 (clima real): INDETERMINADA.** Inalterado — sem pluviômetro real disponível nesta rodada.
- **H3 (CHIRPS inomogêneo): INDETERMINADA.** Inalterado — sinais fracos próprios do CHIRPS não batem com 1994-96 especificamente, mas também não descartados com confiança.

## 7. Representatividade do CHIRPS

**Não concluída nesta rodada** — a Etapa E.1 completa (viés/RMSE/correlação/KGE contra postos reais) depende de dado real de ANA/INMET, que não está disponível. Fica pendente para quando os arquivos manuais chegarem.

O que *foi* possível calcular (Etapa F, abaixo) é a diferença entre `serie_subst` e CHIRPS no mesmo ponto — não é "representatividade contra posto", é só a magnitude da diferença entre as duas séries de grade/compostas já existentes.

## 8. Plano de validação com as 6 estações Sinobras

Não implementado (conforme instruído). Plano:

- **Variáveis**: precipitação (prioridade), temperatura, umidade relativa, se disponíveis — tudo em frequência diária bruta.
- **QC obrigatório**: faixa física plausível (precipitação ≥0 e <500mm/dia como limite de sanidade), consistência temporal (sem saltos impossíveis), **dado ausente nunca vira zero** — mesma disciplina já usada em `_chirps.py`/`_openmeteo.py`.
- **Métricas de avaliação**: POD (probability of detection) e FAR (false alarm rate) para acerto de evento de chuva (dia com/sem chuva); viés diário e decendial (10 dias) contra CHIRPS/ERA5-Land no mesmo período; erro na data estimada de início da estação chuvosa.
- **Amostra mínima**: pelo menos 1 estação completa por 12 meses corridos antes de qualquer conclusão de viés sazonal — amostra menor serve só para checagem de sanidade (QC), nunca para conclusão de representatividade.
- **O que o usuário precisa fornecer**: documentação da API das 6 estações (endpoints, formato de resposta, frequência de atualização real). Credenciais **somente via GitHub Secret** — nome sugerido: `SINOBRAS_WEATHER_API_KEY` (ou um por estação, se a API exigir). Nunca em código, log ou arquivo versionado.

## 9. Impacto estimado e recomendação

Com H1 sustentada preliminarmente, construí a comparação `serie_subst` vs. CHIRPS completo no mesmo ponto (ver `data/pesquisa/chirps_repr/proveniencia_e_impacto.json`):

| Mês | `serie_subst` (mm) | CHIRPS (mm) | Diferença | % |
|---|---|---|---|---|
| Set | 41,7 | 44,3 | +2,6mm | +6,4% |
| Out | 119,7 | 133,6 | +13,8mm | +11,5% |
| Nov | 159,2 | 195,8 | +36,6mm | +23,0% |
| Dez | 199,9 | 250,9 | +51,0mm | +25,5% |

Isso **reproduz exatamente** o viés out-nov-dez de superestimativa do CHIRPS já documentado em `CLAUDE.md`, armadilha 7 (seção "O viés que IMPORTA de verdade é out-nov-dez") — e essa é a direção perigosa: um CHIRPS "mais puro" mostraria **mais** chuva em out-nov-dez do que a série atual, o que poderia levar a uma leitura de solo mais úmido do que a realidade na janela de decisão de plantio. **Esse viés não é mais lido como contradição com "serie_subst=CHIRPS"** (seção 6): é consistente com a `serie_subst` ser um mosaico operacional acumulado ao longo de anos, cujos valores individuais divergem de qualquer captura única de CHIRPS feita hoje, mesmo que a origem declarada seja a mesma fonte. **Recomendação, mantida: não substituir `serie_subst.csv` por CHIRPS puro sem calibração/correção explícita do viés out-nov-dez, e sem confirmar H2/H3 com pluviômetro real primeiro.** Componentes de produção afetados, por ordem de exposição: climatologia de referência (usada em todo o balanço hídrico e nos cenários) > SARIMAX (usa a série completa como treino) > gatilhos SECA/EXCESSO (dependem de ONI/RONI, não diretamente da série de precipitação, impacto indireto menor). Nenhum arquivo de produção foi alterado.

## 10. Correções de documentação necessárias (não aplicadas nesta fase — fora do escopo de arquivos autorizado)

| Arquivo:linha | Texto atual | Sugestão |
|---|---|---|
| `README.md:18` | `serie_subst.csv # Série histórica (MERRA-2 1981-1995 + Sinobras 1996-hoje)` | Acrescentar nota: "— proveniência do trecho 1981-1995 não comprovada pelo repositório; ver docs/chirps-repr-relatorio.md" |
| `README.md:104` | `Série: MERRA-2 (1981–1995) + Sinobras 34 FAZs (1996–hoje)` | Mesma ressalva |
| `CLAUDE.md:138` | `...que a série tem estação Sinobras, contra as duas fontes:` | Trocar "estação Sinobras" por algo como "a série de referência atual (origem exata não documentada neste repositório — ver docs/chirps-repr-relatorio.md)" |

## 11. Limitações e lacunas

- ANA permaneceu bloqueada mesmo após tentativa de liberação do ambiente — H2/H3 continuam sem poder ser decididas com pluviômetro real.
- INMET: catálogo de estações obtido, mas nenhum dado real de precipitação — o endpoint de dados está protegido por mecanismo anti-bot do próprio INMET, não contornado por instrução explícita.
- Nenhuma estação INMET encontrada em Tocantinópolis ou Marabá — se esses municípios importam especificamente, só a ANA (quando acessível) ou download manual podem resolver.
- Teste relativo (razão `serie_subst`/CHIRPS) não confirmou a quebra com a mesma força que o teste absoluto — nuance registrada, não escondida.
- Etapa E.1 (representatividade formal do CHIRPS contra posto real) não pôde ser feita nesta rodada.
- Não foi extraída uma série zonal completa de CHIRPS 1981-2025 (só a de produção, ponto único) — comparação ponto vs. zonal completa fica para quando houver tempo/necessidade de rede adicional.
- Correção de documentação (seção 10) foi só identificada, não aplicada — fora do escopo de arquivos autorizado para esta fase.
- **Novo nesta revisão (v2)**: a reclassificação de Araguaína/Colinas para INDETERMINADA usou CHIRPS real no ponto de cada município (nova aquisição, `raw_externo/chirps_municipio_*.csv`) — mais rigoroso que a rodada anterior, mas ainda não prova nem descarta pluviômetro real; só uma comparação direta contra o próprio posto INMET (82659 Araguaína, convencional, dado real indisponível nesta sessão) resolveria isso com confiança.
- A origem exata do trecho pós-1996 de `serie_subst.csv` permanece NÃO VERIFICÁVEL como "igual a uma fonte específica capturada hoje" — só verificável em princípio se o projeto já registrasse qual estágio da cascata (CHIRPS Final/Preliminar/ERA5) forneceu cada mês histórico, o que não existe (coluna `fonte` vazia para 530+ dos 550 meses).
- O teste relativo revisado (quebra via Pettitt) não é significativo em nenhuma variante — a classificação SUSTENTADA (MODERADA) de H1 depende principalmente do teste absoluto; se alguém encontrar uma referência menos ruidosa que um CHIRPS capturado hoje (ex.: pluviômetro real, Etapa C pendente), isso pode mudar a classificação em qualquer direção.

---

## Registro desta rodada (ponto de produção fora do envelope real)

- **Commits**: `d7ecfd6640a31cae69061f961b9d4a3569dd7f89` (diagnóstico principal) e `459e1ab` (ERA5-Land no centroide, retentativa), branch `claude/chirps-repr-v2`.
- **Varredura de privacidade**: `git log -p eddb872..HEAD -- data/pesquisa scripts/pesquisa docs/chirps-repr-relatorio.md docs/chirps-repr-teste-offline.md`, par lat/lon dentro do envelope real (`data/fazendas.geojson`) + buffer de 50km, bbox calculado em memória — **0 ocorrências**. Busca complementar por nome de município das fazendas no mesmo diff — **0 ocorrências**.
- **Hashes protegidos, antes e depois do commit — idênticos**:
  - `data/serie_subst.csv`: `22412b724841925ef07a75d763c5dc52b54ab8c3057f146ed04fb90ce3ef552d`
  - `data/master_monthly.csv`: `631bf12589ed522ccedecde12602f53576786525704fe4a6a02e115080880528`
  - `docs/index.html`: `17005f29596aa51e9abb7f68c36b7db435f20c2ad408c54552c9387ad4fed341`
- Nenhum arquivo de produção, modelo, cenário, balanço hídrico, gatilho, workflow ou PR foi tocado nesta rodada.

---

## Conclusões e uso operacional (fechamento da fase CHIRPS-REPR)

Esta seção fecha a investigação da quebra de setembro, depois de três
rodadas sucessivas que trouxeram dados cada vez mais rigorosos: satélite
contra satélite (rodadas anteriores), depois satélite contra o único
posto convencional real disponível na região (`82659`, ARAGUAINA/TO,
~87km da borda do envelope — ver `data/pesquisa/chirps_repr/raw_externo/`
e `veredito_h1h2h3_dados_reais.json`), e por fim homogeneidade mensal e
poder estatístico desse mesmo posto (`homogeneidade_mensal_82659.json`,
`poder_estatistico_82659.json`).

**O que é confiável:**

- **CHIRPS no envelope real das fazendas** (`data/fazendas.geojson`,
  zonal) continua a fonte primária correta para o pipeline de produção
  — nenhum achado desta fase muda essa recomendação, que já estava em
  produção desde a correção de localização (`claude/fix-localizacao-envelope`,
  armadilha 10 do `CLAUDE.md`).
- A concordância regional do CHIRPS contra estações reais é, em geral,
  **boa**: das 5 estações com dado diário real comparado nesta fase,
  `A044` (Araguatins, 9,6km do envelope — a mais próxima) teve a melhor
  concordância (KGE=0,906, correlação=0,912, ver
  `representatividade_chirps_estacoes.json`); mesmo a pior (`A224`,
  Estreito, KGE=0,517) não indica problema estrutural, só maior ruído
  local.
- A homogeneidade mensal absoluta do posto `82659` **não aponta nenhuma
  quebra significativa** em ago/set/out/nov no período completo
  1984-2026 (Pettitt/SNHT/Buishand, Bonferroni e FDR — nenhum mês
  sobrevive a correção; o mais próximo, out, tem p=0,09 sem correção e
  aponta ano de quebra 2014, não 1994-96).

**O que permanece incerto:**

- A causa exata da quebra de setembro (e, em menor grau, outubro) em
  `data/serie_subst.csv` em 1994-96 **continua INDETERMINADA** entre as
  3 hipóteses (H1 artefato de composição, H2 sinal climático real, H3
  inomogeneidade do próprio CHIRPS). Isso não mudou nesta rodada final.
- A simulação de poder estatístico explica **por quê**: em setembro, a
  magnitude real do "excesso" de queda em `serie_subst` (acima do que o
  posto mostra) é de 25,1mm, mas o teste só teria 80% de poder para
  detectar quebras a partir de ~97mm nesta amostra; em outubro, 2,7mm
  observado contra ~48mm necessário. Ou seja: **a amostra (1 único
  posto, a 87km) é pequena demais para decidir isso com confiança — não
  é que não haja efeito, é que não há rede de postos suficiente para
  medi-lo**. Essa é a conclusão central desta fase.
- Setembro e outubro são, adicionalmente, os meses onde o posto e
  `serie_subst` mais DIVERGEM em magnitude de queda (set: posto -9,7%
  vs. `serie_subst` -50,0%; out: -25,5% vs. -25,4%, estas sim muito
  parecidas) — outubro é mais consistente com H2 (sinal real) que
  setembro, mas nenhum dos dois atinge significância estatística.

**Recomendações (sem alterar produção nesta fase):**

1. **Manter `data/serie_subst.csv` como está.** Nenhuma correção,
   homogeneização ou substituição é justificada agora — o veredito é
   INDETERMINADO, não SUSTENTADO, e qualquer correção sem causa
   identificada arriscaria introduzir um viés novo no lugar de um
   antigo.
2. **Considerar comunicar setembro/outubro com faixa de incerteza**, em
   vez de valor único, em material executivo que dependa fortemente
   desses meses — a climatologia desse trimestre tem incerteza adicional
   não resolvida por esta investigação.
3. **Validação contínua futura**: se a Sinobras disponibilizar as 6
   estações climáticas próprias mencionadas em rodadas anteriores, ou
   se o INMET licenciar/liberar novos postos na região do Bico do
   Papagaio, repetir este teste relativo — com mais de 1 posto, o poder
   estatístico sobe e o veredito pode finalmente ser decidido. `A044`
   (Araguatins) é o melhor candidato de comparação contínua disponível
   hoje, dada a proximidade e o KGE.
4. Esta fase de pesquisa (branch `claude/chirps-repr-v2`) fica preservada
   na `main` via PR de documentação (ver changelog do repositório) —
   nenhum arquivo de produção é afetado por essa preservação.

## Adendo — composição documentada do baseline (achado posterior, fase SAÚDE-TÉCNICA-Q)

A composição real de `data/serie_subst.csv` está documentada em
`docs/nmme-fase2c2-piloto-cobertura-observacional.md` e
`docs/nmme-fase2c2-auditoria-chirps-sinobras.md` (fase NMME/C3S,
anterior e independente desta fase CHIRPS-REPR): o trecho ≤1995 é
reanálise **MERRA-2**; o trecho 1996+ é **média zonal de CHIRPS por
polígono de cada fazenda**, informada diretamente pelo responsável
pelos dados — não confirmada como leitura de pluviômetro. A Etapa A
desta fase classificou essa composição como **NÃO VERIFICÁVEL** por ter
buscado só código e histórico git do próprio repositório, sem acesso a
essa documentação da fase NMME/C3S.

Isso reinterpreta, sem contradizer, o achado central da Seção acima: a
correlação de anomalia de 0,995 entre `serie_subst` (pós-1996) e o
CHIRPS do envelope confirma a **correspondência espacial** da série com
a área real das fazendas — não é uma validação independente do CHIRPS,
já que as duas séries comparadas têm a mesma origem de satélite. A
única validação independente de fato, em toda esta fase, foi contra as
estações INMET reais (`A044` Araguatins, KGE 0,906 — a melhor das 5;
demais estações com KGE entre 0,517 e 0,891). O teste da quebra de
setembro/outubro usou só o posto `82659` (o único com cobertura
1985-2005), com poder estatístico insuficiente para a magnitude
observada — ver Seção anterior.

A composição agora documentada (média zonal por polígono, não ponto
único) **aumenta a plausibilidade física da hipótese H1** (um artefato
de composição é mais fácil de explicar se a série é ela própria uma
agregação espacial com metodologia não totalmente documentada,
reprocessada ao longo de décadas) — mas **o veredito estatístico
permanece INDETERMINADO**: plausibilidade física maior não é evidência
estatística nova, e esta fase não reabre o teste de quebra à luz desse
achado.

A baixa coincidência numérica exata entre `serie_subst` e o CHIRPS de
ponto único/zonal do envelope (≤5,6% dos meses idênticos, ver Seções
anteriores) é compatível com essa composição por polígonos individuais
(uma agregação por 34 polígonos específicos não precisa coincidir
numericamente com um ponto único ou com o envelope agregado de forma
diferente) — a confirmação definitiva dessa hipótese específica só é
possível com o teste offline contra os polígonos reais, já preparado e
documentado em `docs/chirps-repr-teste-offline.md`, nunca executado
nesta fase.

Resumo executivo (1 página, linguagem não-técnica): `docs/chirps-repr-resumo-executivo.md`.
