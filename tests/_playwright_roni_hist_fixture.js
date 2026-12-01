#!/usr/bin/env node
/*
 * tests/_playwright_roni_hist_fixture.js — Fase ENSO-RONI-MIGRAÇÃO 3B,
 * testes obrigatórios K/L: seleção de período/renderização do gráfico
 * histórico RONI (#card-roni-hist) e renderização desktop/mobile da
 * barra superior/card RONI/monitor legado, sobre uma cópia de
 * docs/index.html (nunca uma reimplementação da página) com
 * `const RONI`/`const RONI_HIST` opcionalmente substituídos por
 * fixtures sintéticas — mesma técnica de regex que
 * scripts/update_indices.py usa em produção, e mesmo padrão já
 * estabelecido por tests/_playwright_cmp_fixture.js.
 *
 * Uso: node _playwright_roni_hist_fixture.js <fixture.json>
 * fixture.json: {
 *   "roni": {...} | null,        // substitui const RONI, se presente
 *   "roni_hist": {...} | null,   // substitui const RONI_HIST, se presente
 *   "viewport": {"width":..,"height":..} | null,
 *   "clicarChipIndice": <int> | null   // índice do chip a clicar (0-based)
 * }
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const { chromium } = require('playwright');

async function main() {
  const fixturePath = process.argv[2];
  if (!fixturePath) {
    console.error('uso: node _playwright_roni_hist_fixture.js <fixture.json>');
    process.exit(2);
  }
  const fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
  const dashboardPath = path.join(__dirname, '..', 'docs', 'index.html');
  let html = fs.readFileSync(dashboardPath, 'utf8');

  /* Mesma disciplina de _playwright_cmp_fixture.js: sem acesso de rede
     ao CDN do Chart.js neste ambiente, e isso não importa para o que
     estes testes verificam (seleção de período, visibilidade do card,
     ausência de erro JS) — remove o <script src> externo e injeta um
     stub mínimo de `Chart`. */
  html = html.replace(/<script src="https:\/\/cdnjs\.cloudflare\.com[^"]*"><\/script>\n?/g, '');

  if (fixture.roni) {
    html = html.replace(/const RONI = \{[^}]*\};/, `const RONI = ${JSON.stringify(fixture.roni)};`);
  }
  if (fixture.roni_hist) {
    html = html.replace(/const RONI_HIST = \{[^}]*\};/,
      `const RONI_HIST = ${JSON.stringify(fixture.roni_hist)};`);
  }

  const tmpFile = path.join(os.tmpdir(), `roni-hist-fixture-${process.pid}-${Date.now()}.html`);
  fs.writeFileSync(tmpFile, html, 'utf8');

  const launchOpts = { headless: true };
  if (process.env.PLAYWRIGHT_CHROMIUM_PATH) {
    launchOpts.executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH;
  }
  const browser = await chromium.launch(launchOpts);
  const contextOpts = {};
  if (fixture.viewport) contextOpts.viewport = fixture.viewport;
  const context = await browser.newContext(contextOpts);
  const page = await context.newPage();
  /* ENSO-RONI-MIGRAÇÃO 3B.2, Correção 1: o stub antigo (construtor
     vazio) não permitia confirmar QUAIS dados o código efetivamente
     enviou ao Chart.js — só a classe CSS do botão, que prova a
     intenção de seleção, nunca o recorte real. Este stub grava cada
     `new Chart(ctx, config)` em `window.__chartCalls`, para o runner
     inspecionar depois (labels, valores do dataset 'RONI', 1º/último
     trimestre do recorte) — nunca confiar só no botão "on". */
  await page.addInitScript(() => {
    window.__chartCalls = [];
    window.Chart = class {
      constructor(ctx, config) { window.__chartCalls.push(config); }
      destroy() {}
    };
  });
  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', msg => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });
  page.on('pageerror', err => { pageErrors.push(String(err)); });

  try {
    await page.goto('file://' + tmpFile, { waitUntil: 'load', timeout: 15000 });
    await page.waitForTimeout(150); // DOMContentLoaded/buildRoniHistChart() assíncronos

    /* Fase ENSO-RONI-MIGRAÇÃO 3B.4: #card-roni-hist/#roni-hist-chips
       agora vivem na aba "Monitor ENSO" (data-tab=enso), não mais na
       aba inicial — buildRoniHistChart() já roda eagerly no load
       (dado pronto independente da aba visível), mas os elementos só
       ficam clicáveis/visíveis depois de abrir a aba correta. */
    await page.click('.nav-btn[data-tab="enso"]');
    await page.waitForTimeout(50);

    const cardVisible = await page.$eval('#card-roni-hist',
      el => getComputedStyle(el).display !== 'none').catch(() => null);
    const kRoniText = await page.$eval('#k-roni', el => el.textContent).catch(() => null);
    const kRoniClasseNota = await page.$eval('#k-roni-classe-nota', el => el.textContent).catch(() => null);
    const coberturaText = await page.$eval('#roni-hist-cobertura', el => el.textContent).catch(() => null);
    const metaText = await page.$eval('#roni-hist-meta', el => el.textContent).catch(() => null);
    const chipLabelsAntes = await page.$$eval('#roni-hist-chips button', bs => bs.map(b => b.textContent));
    const chipOnAntes = await page.$$eval('#roni-hist-chips button',
      bs => bs.map(b => b.classList.contains('on')));

    const extrairConfigRoniChart = () => page.evaluate(() => {
      /* Outros gráficos da página (previsão, clima, índices
         complementares) também chamam `new Chart(...)` — alguns via
         setTimeout(0) na inicialização, que pode rodar ANTES desta
         leitura. Pegar cegamente a ÚLTIMA entrada de __chartCalls
         pegaria o gráfico errado (achado real ao escrever este
         teste). Busca de trás para frente pela ÚLTIMA config que tem
         um dataset rotulado 'RONI' — é sempre a do próprio
         buildRoniHistChart(), mesmo com outros gráficos construídos
         depois. */
      const chamadas = window.__chartCalls || [];
      let cfg = null;
      for (let i = chamadas.length - 1; i >= 0; i--) {
        if ((chamadas[i].data.datasets || []).some(d => d.label === 'RONI')) {
          cfg = chamadas[i];
          break;
        }
      }
      if (!cfg) return null;
      const dsRoni = (cfg.data.datasets || []).find(d => d.label === 'RONI');
      return {
        nLabels: cfg.data.labels.length,
        nValoresRoni: dsRoni ? dsRoni.data.length : null,
        primeiroLabel: cfg.data.labels[0],
        ultimoLabel: cfg.data.labels[cfg.data.labels.length - 1],
        primeiroValorRoni: dsRoni ? dsRoni.data[0] : null,
        ultimoValorRoni: dsRoni ? dsRoni.data[dsRoni.data.length - 1] : null,
      };
    });
    const chartConfigAntes = await extrairConfigRoniChart();

    let chipOnDepois = null;
    let canvasVisibleDepois = null;
    let chartConfigDepois = null;
    if (Number.isInteger(fixture.clicarChipIndice)) {
      const chips = await page.$$('#roni-hist-chips button');
      if (chips[fixture.clicarChipIndice]) {
        await chips[fixture.clicarChipIndice].click();
        await page.waitForTimeout(100);
      }
      chipOnDepois = await page.$$eval('#roni-hist-chips button',
        bs => bs.map(b => b.classList.contains('on')));
      canvasVisibleDepois = await page.$eval('#c-roni-hist',
        el => getComputedStyle(el).display !== 'none').catch(() => null);
      chartConfigDepois = await extrairConfigRoniChart();
    }

    console.log(JSON.stringify({
      consoleErrors, pageErrors, cardVisible, kRoniText, kRoniClasseNota,
      coberturaText, metaText, chipLabelsAntes, chipOnAntes, chipOnDepois,
      chartConfigAntes, chartConfigDepois,
      canvasVisibleDepois,
    }));
  } finally {
    await browser.close();
    fs.unlinkSync(tmpFile);
  }
}

main().catch(err => { console.error(err.stack || String(err)); process.exit(1); });
