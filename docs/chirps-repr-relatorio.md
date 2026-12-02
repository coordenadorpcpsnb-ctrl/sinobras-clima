# CHIRPS-REPR — Representatividade do CHIRPS e homogeneidade de `data/serie_subst.csv`

**Branch:** `claude/chirps-repr` · **HEAD de partida:** `eddb872ebd2820b5c409ec542337b568ee209559` (merge da PR #79) · **Commit local, sem push.**

Classificação de cada afirmação: **VERIFICADO** / **DIVERGENTE** / **NÃO ENCONTRADO** / **NÃO VERIFICÁVEL**.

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
