# Inventário de estações meteorológicas de referência (envelope real)

Branch: `claude/chirps-repr-v2` (mesclada com a `main` atual nesta
rodada — ver item 1).

## 1. Estado confirmado nesta rodada

- `main` em `a0e5eca` (confirmado via `git fetch origin main`), contém
  o merge das PRs #80 (correção `FAZENDAS_LAT/LON` → envelope real,
  `scripts/_chirps.py`/`scripts/_openmeteo.py`) e #81 (política de
  privacidade de dados geográficos formalizada em `CLAUDE.md`).
- `claude/chirps-repr-v2` foi mesclada com a `main` atual nesta rodada
  (merge commit `7d7aa99`, sem rebase/force). Sem conflitos — a v2
  nunca tocou nos arquivos que a correção #80/#81 mudaram.
  `data/serie_subst.csv`, `data/master_monthly.csv` e
  `docs/index.html` confirmados **byte-idênticos** aos de `main`
  depois do merge (SHA-256 comparado diretamente).
- **O inventário anterior (calculado contra o ponto obsoleto
  -7.80/-47.95) está invalidado** — este documento usa só a distância
  até a borda do envelope real (`data/fazendas.geojson`).

## 2. Catálogo de estações INMET — AUSENTE, bloqueado

Confirmei agora (`git ls-tree -r HEAD --name-only | grep -i catalog`,
`find . -iname "*catalogo*inmet*"`) que **não existe nenhum catálogo
real de estações INMET salvo em nenhum arquivo** deste repositório, em
nenhuma rodada anterior. O que existe é só
`scripts/pesquisa/chirps_repr/inmet_estacoes.py::carregar_catalogo()`
— um parser, testado **somente com JSON sintético/mock**
(`test_inmet_estacoes.py`), nunca executado contra uma resposta real
salva em disco. A consulta ao vivo de uma rodada anterior (que
retornou HTTP 200 com JSON completo de `/estacoes/T` e `/estacoes/M`)
nunca foi persistida em arquivo — por isso ficou irrecuperável.

Nesta rodada, **uma nova tentativa de consulta foi bloqueada pela
política do ambiente** (informado pelo usuário) — não tentei consultar
de novo nem contornar de nenhuma forma. Tentei ainda, para a Tarefa 3,
geocodificar o município de Tocantinópolis via duas fontes públicas
não relacionadas ao INMET/ANA (IBGE `servicodados.ibge.gov.br` e
Nominatim/OpenStreetMap) — **ambas bloqueadas pelo proxy da sessão**
(`curl: (56) CONNECT tunnel failed, response 403` — "host not allowed
for this session" em ambos os casos, log completo disponível no
histórico desta sessão). Não é o mesmo bloqueio documentado para
ANA/INMET, mas tem o mesmo efeito prático: nenhuma fonte de
geocodificação pública está acessível nesta sessão agora.

**Consequência**: a Tarefa 2 (inventário de estações reais) e a parte
da Tarefa 3 que dependia de buscar CHIRPS no ponto de Tocantinópolis
ficam **bloqueadas por falta de dado real** — não forcei nenhuma
estação, código ou coordenada inventada.

### 2.a) Passo a passo para o usuário obter o catálogo manualmente

1. Catálogo de estações (convencionais e automáticas): acesse, num
   navegador comum fora deste ambiente,
   `https://apitempo.inmet.gov.br/estacoes/T` (automáticas) e
   `https://apitempo.inmet.gov.br/estacoes/M` (convencionais) — cada
   uma devolve um JSON com a lista completa de estações do Brasil
   (código, nome, UF, tipo, situação, datas de operação, lat/lon).
   Alternativa com interface gráfica: `https://bdmep.inmet.gov.br/`
   tem um mapa/lista de estações convencionais; `https://mapas.inmet.gov.br/`
   também lista estações automáticas e convencionais por filtro de UF.
2. Salve o JSON bruto (ou exporte como CSV, se a interface gráfica
   oferecer) em:
   - `data/pesquisa/chirps_repr/raw_externo/catalogo_inmet_automatica.json`
     (conteúdo de `/estacoes/T`)
   - `data/pesquisa/chirps_repr/raw_externo/catalogo_inmet_convencional.json`
     (conteúdo de `/estacoes/M`)
3. Não precisa filtrar por UF antes de salvar — o parser
   (`inmet_estacoes.carregar_catalogo()`) e a função de distância
   (`distancia_borda_envelope_km()`, ver item 3 abaixo) filtram depois,
   por distância real ao envelope, não por UF (uma estação no
   Maranhão ou Pará perto da borda do envelope é tão válida quanto uma
   no Tocantins).
4. Assim que esse(s) arquivo(s) existir(em), a Tarefa 2 pode ser
   refeita com estações reais — a metodologia já está escrita e
   testada (item 3 abaixo), falta só o catálogo.

## 3. Metodologia de inventário — pronta e testada, aguardando o catálogo

Adicionado a `scripts/pesquisa/chirps_repr/inmet_estacoes.py` (commit
`<ver abaixo>`), sem alterar as funções já existentes:

- `distancia_borda_envelope_km(lat, lon)`: distância em km do ponto até
  a **borda** do polígono do envelope real (`data/fazendas.geojson`,
  via `_farm_geometry.poligono()`), não até o centro/centroide. Ponto
  dentro do polígono → `0.0`. Reprojeta para UTM 23S (mesma zona que
  `_farm_geometry.area_ha()` já usa) antes de medir, para a distância
  ser em metros/km reais, não graus. **Nunca imprime nem grava o
  ponto/linha de referência do envelope usado no cálculo — só o número
  de distância resultante por estação**, conforme a restrição desta
  tarefa.
- `faixa_distancia_envelope(dist_km, dentro=False)`: `'dentro'`,
  `'<50km'`, `'50-100km'`, `'100-200km'`, `'>200km'` — as faixas
  exatas pedidas.
- `periodo_cobre_quebra(inicio_operacao, fim_operacao)`: classifica a
  cobertura temporal da estação em relação à janela 1985-2005
  (atravessa a quebra de setembro de `serie_subst.csv`) em `'completa'`
  / `'parcial'` / `'nenhuma'`. Ano ausente/ilegível em
  `inicio_operacao` → `'nenhuma'` (nunca presume cobertura sem dado).
- `classificar_prioridade(estacao, dist_km, dentro=False)`: ALTA
  (convencional + cobertura completa 1985-2005 + ≤200km) / MÉDIA
  (cobertura parcial ≤200km, OU automática <100km) / BAIXA (resto) —
  exatamente os critérios pedidos pelo usuário.

**28 testes** em `test_inmet_estacoes.py` (11 já existentes + 17 novos
nesta rodada: `DistanciaBordaEnvelopeTestCase` ×4,
`PeriodoCobreQuebraTestCase` ×6, `ClassificarPrioridadeTestCase` ×7),
**só com coordenadas sintéticas/arbitrárias** (ex.: `(10.0, 10.0)`, sem
relação com fazenda/estação real) — nunca testado com estação real,
porque nenhuma existe nesta sessão ainda.

**Tabela de estações reais: BLOQUEADA.** Sem o catálogo (item 2), não
há nenhuma estação real para classificar. Não finjo que esta tarefa
foi cumprida — a função está pronta, testada, e vai gerar a tabela
real assim que o usuário fornecer `catalogo_inmet_*.json`/`.csv`.

## 4. Série Tocantinópolis — BLOQUEADA (mesma causa: sem coordenada verificável)

A reclassificação da série `Tocantinopolis` de `data/master_monthly.csv`
pedia buscar CHIRPS no ponto público do município, pela mesma
metodologia já usada para Araguaína/Colinas
(`proveniencia_revisao.py`, releu antes de escrever qualquer coisa
nova — reaproveitada, não duplicada). Isso exige a coordenada pública
do município de Tocantinópolis-TO.

**Não existe essa coordenada em nenhum arquivo do repositório**
(confirmado por busca — a rodada anterior já havia documentado isso
exatamente: `resultados_revisao_v2.json:68`, classificação "NAO
VERIFICAVEL (nenhuma coordenada publica de referencia disponivel...)").
Tentei obter a coordenada agora via duas fontes públicas de
geocodificação (IBGE, Nominatim/OpenStreetMap) — **ambas bloqueadas
pelo proxy desta sessão** (ver item 2). Não tenho uma fonte verificável
nesta sessão para essa coordenada, e **não vou inventar um número de
memória como se fosse confirmado** — isso contrariaria a disciplina
deste projeto (nunca gravar dado não verificado como se fosse real).

**Classificação da série Tocantinópolis permanece: NÃO VERIFICÁVEL**
— sem mudança desde a rodada anterior, pela mesma causa raiz (ausência
de fonte de geocodificação acessível nesta sessão). Quando o usuário
tiver a coordenada pública do município (ex.: confirmando no IBGE ou
em qualquer fonte cartográfica pública fora deste ambiente), a mesma
metodologia já escrita para Araguaína/Colinas pode ser aplicada em
poucos minutos — não é um bloqueio de método, é só de dado de entrada.

## 5. Passo a passo de download no BDMEP (para o usuário)

**Aviso**: o que segue é baseado no conhecimento geral de como o
portal público do BDMEP funciona — **não foi testado ao vivo nesta
sessão** (o domínio `bdmep.inmet.gov.br` está bloqueado no proxy, ver
`docs/chirps-repr-relatorio.md:340`). Confirme cada passo na própria
interface, que pode ter mudado.

1. Acesse `https://bdmep.inmet.gov.br/` e crie uma conta (login
   gratuito), se ainda não tiver.
2. Na tela de solicitação de dados, selecione:
   - **Tipo de dado**: diário (não mensal — o projeto precisa de
     cobertura dia a dia para aplicar a mesma regra de "mês incompleto
     = ausente, nunca zero" já usada em todo este projeto).
   - **Variável**: precipitação total (ou "chuva"/"precipitação",
     dependendo do rótulo exato da interface).
   - **Período**: 01/01/1981 até a data de hoje (ou o máximo
     disponível para a estação, se o histórico começar depois de
     1981).
   - **Formato**: CSV.
   - **Estação(ões)**: as estações classificadas ALTA e MÉDIA na
     Tarefa 2 — essa lista específica de códigos só existe depois que
     o catálogo real (item 2) permitir rodar o inventário de verdade.
3. O BDMEP tipicamente **não entrega o arquivo na hora** — ele envia
   um e-mail com um link de download depois de processar a
   solicitação (isso é o comportamento conhecido do portal, mas
   confirme no momento, já que não pude testar ao vivo aqui). Quando o
   e-mail chegar, baixe o CSV pelo link antes que ele expire (prazos de
   link de download costumam ser limitados).
4. Salve cada arquivo baixado como:
   `data/pesquisa/chirps_repr/raw_externo/inmet_<codigo>.csv`
   (um arquivo por estação, `<codigo>` = o código INMET de 4
   caracteres, ex. `A021`).
5. **Falhas longas na série**: não preencher com zero nem interpolar
   nesta fase. Registre o período de falha (datas de início/fim do
   buraco) e **exclua esse período da amostra** usada no teste
   relativo — mesma disciplina já seguida em todo o projeto (CLAUDE.md,
   armadilhas 4 e 6: ausência nunca é 0,0, nunca é uma afirmação
   silenciosa).

## 6. Plano da etapa seguinte (só descrito, nada implementado)

Quando os dados de estação (BDMEP) chegarem:

1. **Controle de qualidade/homogeneidade dos próprios postos** — rodar
   Pettitt/SNHT/Buishand/Mann-Kendall (já implementados e validados em
   `scripts/pesquisa/chirps_repr/homogeneidade.py`, reaproveitar sem
   reescrever) sobre cada série de estação individualmente, para
   descartar quebras espúrias do próprio posto (mudança de instrumento,
   relocação) antes de usá-lo como referência.
2. **Série de referência regional** — combinar os postos que passarem
   o controle de qualidade (provavelmente média simples ou ponderada
   por completude, a decidir conforme quantos postos sobreviverem ao
   item 1).
3. **Teste relativo `serie_subst` vs. postos** — reaproveitar
   `scripts/pesquisa/chirps_repr/teste_relativo_quebra.py` (metodologia
   já corrigida: Pettitt sobre a série de razão/diferença/log-razão,
   não teste de média simples — ver cabeçalho do próprio arquivo), só
   trocando a referência de CHIRPS/ERA5-Land pelos postos reais.
4. **Veredito final H1/H2/H3** — estado atual (branch
   `claude/chirps-repr-v2`, `data/pesquisa/chirps_repr/resultados_teste_relativo_quebra.json`):
   H1 (quebra é artefato de composição da série) **SUSTENTADA
   MODERADA-FORTE** — o teste relativo é significativo contra CHIRPS no
   envelope mas não contra ERA5-Land. **Sem pluviômetro real não é
   possível separar H1 de H3** (inomogeneidade do próprio CHIRPS) —
   é exatamente essa ambiguidade que os dados de estação resolvem: se
   o posto real também mostrar a quebra na mesma época, favorece H1/H2
   (sinal real ou de composição, não do produto de satélite); se o
   posto real for homogêneo no período, favorece H3 (o problema é do
   CHIRPS, não da série).
5. **Métricas de representatividade do CHIRPS (Etapa E.1 do plano
   original)** — com os postos validados, calcular viés/correlação de
   anomalia do CHIRPS (ponto de produção corrigido = envelope, desde a
   PR #80) contra observação real, por mês e por década — a pergunta
   original da fase CHIRPS-REPR ("o CHIRPS representa bem a
   precipitação real da região?"), ainda não respondida com dado de
   estação de verdade.

## 7. Limitações (explícitas, sem suavizar)

- **Catálogo INMET real: ausente.** Nenhuma estação real foi
  inventariada nesta rodada — só a metodologia (testada com dado
  sintético) ficou pronta.
- **Tocantinópolis: NÃO VERIFICÁVEL**, mesma causa de rodadas
  anteriores (sem coordenada pública verificável nesta sessão) — IBGE e
  Nominatim também bloqueados pelo proxy, não é mais só um problema de
  catálogo INMET ausente.
- **ANA continua bloqueada** no proxy desta sessão (confirmado em
  rodadas anteriores, não retestado agora por já ser conhecido).
- **H1 vs. H3 continua indeterminado** — a única forma de resolver é
  com dado de posto real, que esta rodada não conseguiu obter nem
  parcialmente.
- Nenhum arquivo de produção (`data/serie_subst.csv`,
  `data/master_monthly.csv`, `docs/index.html`, scripts de produção)
  foi alterado — confirmado por hash idêntico antes/depois do merge
  com a main e depois do trabalho desta rodada.
