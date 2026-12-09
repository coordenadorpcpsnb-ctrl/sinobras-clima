# Diagnóstico operacional — itens 4 a 8 (SAÚDE-TÉCNICA-Q)

Só diagnóstico e proposta — nenhuma mudança aplicada em workflows,
`docs/index.html`, `_chirps.py` ou `_openmeteo.py` nesta rodada. Base
para uma fase de implementação futura, depois de 21/12/2026.

| # | Problema | Causa | Proposta | Risco | Arquivos afetados | Prioridade |
|---|---|---|---|---|---|---|
| 4 | GitHub Pages — 2 falhas recentes em "Publicar dashboard" (runs `47375436444` 04/12, `46900367897` 02/12) | **Não é "Multiple artifacts named 'github-pages'"** — essa mensagem não aparece em nenhum dos 2 logs reais. O que ocorre é diferente em cada run: (04/12) `actions/deploy-pages` reporta `"Deployment failed, try again later"` depois de criar o deployment com sucesso; (02/12) `deploy-pages` busca o artefato `github-pages` ~1s depois do `upload-pages-artifact` ter confirmado sucesso ("Artifact github-pages has been successfully uploaded!") e recebe `"No artifacts named 'github-pages' were found for this workflow run"` — atraso de propagação/consistência eventual na própria API de artifacts do GitHub, não uma colisão entre workflows (que `concurrency: group: pages` + `queue: max` já mitigam) | Envolver o passo `deploy-pages` (e, se persistir, também `upload-pages-artifact`) num retry curto (2-3 tentativas, espera ~15-30s) nos 3 workflows do grupo `pages`; alternativa mais simples: `sleep 10-15` entre upload e deploy para dar tempo à API indexar o artefato | Baixo — só resiliência adicional, workflow um pouco mais longo, sem mudança de comportamento funcional | `.github/workflows/update.yml`, `indices_semanal.yml`, `publicar.yml` | MÉDIA — falha rara, autocorrige na próxima execução enfileirada (`queue: max`), nunca corrompe dado, só atrasa a publicação visual |
| 5 | Horário real de disparo dos workflows agendados muito diferente do cron nominal (15h UTC) | **Confirmado, não é erro de configuração**: 100% das execuções recentes de `indices_semanal.yml`, `lembrete_cpc_thursday.yml`, `lembrete_iri_thursday.yml` e `update.yml` têm `event: schedule` (nenhum manual/`workflow_dispatch`), com horário real variando de ~01h a ~22h UTC — ex. `update.yml` no dia 21 rodou às 19h04 (out/26), 19h50 (set/26) e 20h43 UTC (nov/26), nunca às 15h nominal. É deriva documentada do agendador do GitHub Actions sob carga (comportamento da plataforma, não deste repositório) | Não mudar o cron (não resolveria deriva de infraestrutura, que é do lado do GitHub). A lógica de janela ordinal dos lembretes (CLAUDE.md armadilha 9) já é tolerante a isso por desenho. Único ajuste real recomendado: ao planejar algo que dependa de "update.yml roda às 15h UTC do dia 21" (ex. prazo de curadoria do CPC_IRI), considerar margem de atraso de até ~6h, como observado historicamente | Nenhum (diagnóstico puro, nenhuma mudança de código) | Nenhum | BAIXA — informativo, não é defeito a corrigir |
| 6 | Curadoria manual de `CPC_IRI.seasons` deixa o Job B vermelho quando atrasa em relação ao horizonte móvel (já vivido nesta fase, PR #80/#83) | O bloqueio real vem de 2 `assert` rígidos em `tests/test_enso_iri_set2026.py` (`test_c_trimestre_parcial...`, `test_g_seasons_sao_contiguos...`), não de uma checagem dentro de `verificar_dashboard.py` propriamente — esse script já tem o padrão ⚠ tolerante para outras condições parciais de CPC_IRI (ex. "trimestre sem previsão regional SARIMAX"), só não para a contiguidade seasons×horizonte | (a) Suavizar os 2 testes para o mesmo padrão ⚠ tolerante já usado em `verificar_dashboard.py`, reservando ❌ só para inconsistência estrutural real; (b) automação da extração — **descartada**, CPC/IRI publicam só prosa/figura, CLAUDE.md já documenta por quê não automatizar; (c) Issue automática complementar quando o desalinhamento for detectado (além dos lembretes de janela já existentes) | (a): médio, se o critério "é só falta de curadoria recente" vs. "é erro real de alinhamento" não for bem calibrado — risco de mascarar um problema genuíno; (c): baixo, só avisa, não resolve a CI vermelha em si | `tests/test_enso_iri_set2026.py`, possivelmente `scripts/verificar_dashboard.py` | MÉDIA — já causou atraso real nesta fase, mas tem contorno manual conhecido (regenerar/curar antes do ciclo, ver `docs/preparacao-21-12.md`) |
| 7 | HTTP 429 (rate limit) na busca em grade do Open-Meteo — observado persistente por ~40min numa rodada de pesquisa (`docs/correcao-localizacao.md`) | `_requisitar_openmeteo` (`scripts/_openmeteo.py:180-202`) já tem retry (3 tentativas, backoff linear 5s→10s, ~15s de espera total) — insuficiente para um episódio de rate-limit prolongado | Aumentar tentativas e/ou teto do backoff (ex. exponencial com jitter, mais tentativas); lembrar que é o **último passo** da cascata (CHIRPS Final → CHC-Preliminar → Open-Meteo) — se esgotar as tentativas, o mês só fica ausente e é recuperado no ciclo seguinte (falha segura por desenho do projeto, nunca inventa zero) | Baixo | `scripts/_openmeteo.py` | BAIXA/MÉDIA — já falha com segurança; melhorar reduz a frequência de meses temporariamente ausentes, não é crítico |
| 8 | Regra dos gatilhos (`secoAtivo`/`excAtivo`) duplicada em `docs/index.html` | Mesma fórmula exata (`oni>=1`/`oni<=-1`) implementada 2x: `buildMonitor()` (`docs/index.html:1680`) e `buildVisaoGeral()` (`docs/index.html:3196`, Fase 3B.4) — duplicação de conveniência ao implementar a 2ª build, sem extrair o cálculo já existente | Extrair para uma função única, ex. `function calcularGatilhos(oni){ return {secoAtivo: oni>=1, excAtivo: oni<=-1}; }`, chamada pelas duas builds — diff textual abaixo, **não aplicado nesta rodada** | Baixo — refatoração trivial, mesma fórmula preservada, sem mudar a regra | `docs/index.html` | BAIXA — manutenção/duplicação de código, não é bug funcional |

## Diff sugerido — item 8 (NÃO aplicado)

```diff
+ // Fonte única da regra dos gatilhos (CLAUDE.md "Convenções") — usada
+ // por buildMonitor() e buildVisaoGeral(); nunca duplicar a fórmula.
+ function calcularGatilhos(oni){
+   return { secoAtivo: oni>=1, excAtivo: oni<=-1 };
+ }

  function buildMonitor(){
    ...
-   const secoAtivo=oni>=1, excAtivo=oni<=-1;
+   const {secoAtivo, excAtivo} = calcularGatilhos(oni);
    ...
  }

  function buildVisaoGeral(){
    ...
-   const secoAtivo = oni>=1, excAtivo = oni<=-1;
+   const {secoAtivo, excAtivo} = calcularGatilhos(oni);
    ...
  }
```

## Diff sugerido — item 4 (NÃO aplicado, ilustrativo)

```diff
  - name: Preparar artefato do Pages
    uses: actions/upload-pages-artifact@v3.0.1
    with:
      path: docs/

+ - name: Aguardar propagação do artefato antes do deploy
+   run: sleep 15

  - name: Publicar no GitHub Pages
    id: deploy
    uses: actions/deploy-pages@v4.0.5
```
