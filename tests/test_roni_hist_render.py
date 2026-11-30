#!/usr/bin/env python3
"""
tests/test_roni_hist_render.py — Fase ENSO-RONI-MIGRAÇÃO 3B, testes
obrigatórios K/L:

  K. Seleção de período no gráfico histórico RONI (#card-roni-hist) —
     RONI usa trimestres MÓVEIS sobrepostos (12 observações/ano, não
     4), então "2/10/30 anos" são 24/120/360 observações, não
     8/40/120 (achado real da revisão independente — Fase 3B.2,
     Correção 1). Trocar de chip precisa trocar não só a classe `on`
     do botão, mas os DADOS efetivamente enviados ao Chart.js (número
     de labels/valores, primeiro/último trimestre do recorte,
     correspondência com a série original) — a classe CSS sozinha NÃO
     é prova de que o recorte está correto. `tests/
     _playwright_roni_hist_fixture.js` grava cada `new Chart(ctx,
     config)` em `window.__chartCalls` para isto.
  L. Renderização em viewport desktop e mobile — barra superior/card
     RONI/card histórico/monitor legado aparecem sem erro JS nos dois
     tamanhos.

Carrega o docs/index.html REAL (nunca uma cópia reimplementada), com
`const RONI`/`const RONI_HIST` opcionalmente substituídos por
fixtures sintéticas determinísticas (mesma técnica de regex que
scripts/update_indices.py usa em produção) — ver
tests/_playwright_roni_hist_fixture.js.

Roda com:
    python -m unittest tests.test_roni_hist_render -v

Precisa de `node` com o módulo `playwright` instalado — mesmo gate de
tests/test_cpc_sarimax_render.py: fora da CI, pula se não disponível;
dentro da CI (`CI=true`), a ausência nunca é pulada em silêncio — vira
falha explícita, porque ".github/workflows/ci.yml" é responsável por
instalar node/playwright/Chromium antes desta suíte.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
RUNNER = Path(__file__).parent / '_playwright_roni_hist_fixture.js'


def _node_playwright_disponivel():
    if shutil.which('node') is None:
        return False
    r = subprocess.run(['node', '-e', "require('playwright')"],
                        capture_output=True, text=True)
    return r.returncode == 0


_EM_CI = os.environ.get('CI', '').strip().lower() in ('1', 'true', 'yes')

_RONI_FIXTURE = {'seas': 'ASO', 'ano': 2026, 'valor': 1.97, 'atualizado': '23/11/2026'}


def _roni_hist_fixture(n):
    """Série sintética determinística de `n` trimestres consecutivos
    DJF/2020..., só para exercitar o seletor de período/renderização —
    não é dado científico, nunca escrita em disco nem usada fora deste
    processo de teste isolado."""
    temporadas = ['DJF', 'JFM', 'FMA', 'MAM', 'AMJ', 'MJJ', 'JJA', 'JAS',
                  'ASO', 'SON', 'OND', 'NDJ']
    labels, valores = [], []
    ano = 2020
    for i in range(n):
        labels.append(f'{temporadas[i % 12]}/{ano}')
        valores.append(round(-1.0 + 2.0 * (i / max(n - 1, 1)), 2))
        if i % 12 == 11:
            ano += 1
    return {
        'fonte': 'https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt',
        'versao_metodologica': 'ERSSTv6',
        'snapshot_sha256': 'f' * 64,
        'aquisicao_id': '20261127T000000Z',
        'coletado_em_utc': '2026-11-27T00:00:00+00:00',
        'primeiro_trimestre': labels[0],
        'ultimo_trimestre': labels[-1],
        'n_observacoes': n,
        'labels': labels,
        'valores': valores,
    }


def _run(fixture):
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(fixture, f)
        fixture_path = f.name
    try:
        r = subprocess.run(['node', str(RUNNER), fixture_path],
                            capture_output=True, text=True, timeout=60)
    finally:
        Path(fixture_path).unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError(f'playwright runner falhou: {r.stderr}')
    return json.loads(r.stdout)


@unittest.skipUnless(_EM_CI or _node_playwright_disponivel(),
                      'node com módulo playwright não disponível neste ambiente')
class RoniHistRenderTestCase(unittest.TestCase):

    def setUp(self):
        if _EM_CI and not _node_playwright_disponivel():
            self.fail(
                'CI=true mas node/playwright não está disponível — a CI deveria '
                'ter instalado Node.js + Playwright antes desta suíte; isto NÃO '
                'é um skip.')

    def test_k1_card_visivel_com_dados_validos_e_recorte_padrao_30a_e_360_obs(self):
        fixture_hist = _roni_hist_fixture(400)
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': fixture_hist})
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertTrue(r['cardVisible'])
        self.assertIn('400 observações', r['coberturaText'])
        self.assertIn('ERSSTv6', r['metaText'])
        # 4 chips: 2 anos / 10 anos / 30 anos / Histórico completo
        self.assertEqual(r['chipLabelsAntes'], ['2 anos', '10 anos', '30 anos', 'Histórico completo'])
        # default é '30a' -> índice 2 vem 'on', os outros não
        self.assertEqual(r['chipOnAntes'], [False, False, True, False])
        # Correção 1: "30 anos" = 360 observações (trimestres móveis
        # sobrepostos, 12/ano) — NUNCA 120 (que seria 4/ano). O
        # recorte vem do FIM da série persistida, nunca de "hoje".
        cfg = r['chartConfigAntes']
        self.assertEqual(cfg['nLabels'], 360)
        self.assertEqual(cfg['nValoresRoni'], 360)
        self.assertEqual(cfg['primeiroLabel'], fixture_hist['labels'][400 - 360])
        self.assertEqual(cfg['ultimoLabel'], fixture_hist['labels'][-1])
        self.assertEqual(cfg['primeiroValorRoni'], fixture_hist['valores'][400 - 360])
        self.assertEqual(cfg['ultimoValorRoni'], fixture_hist['valores'][-1])

    def test_k2_chip_2anos_envia_exatamente_24_observacoes_do_fim_da_serie(self):
        fixture_hist = _roni_hist_fixture(400)
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': fixture_hist,
                  'clicarChipIndice': 0})  # '2 anos'
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertEqual(r['chipOnDepois'], [True, False, False, False])
        self.assertTrue(r['canvasVisibleDepois'])
        cfg = r['chartConfigDepois']
        self.assertEqual(cfg['nLabels'], 24)
        self.assertEqual(cfg['nValoresRoni'], 24)
        self.assertEqual(cfg['primeiroLabel'], fixture_hist['labels'][400 - 24])
        self.assertEqual(cfg['ultimoLabel'], fixture_hist['labels'][-1])
        self.assertEqual(cfg['primeiroValorRoni'], fixture_hist['valores'][400 - 24])
        self.assertEqual(cfg['ultimoValorRoni'], fixture_hist['valores'][-1])

    def test_k3_chip_10anos_envia_exatamente_120_observacoes(self):
        fixture_hist = _roni_hist_fixture(400)
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': fixture_hist,
                  'clicarChipIndice': 1})  # '10 anos'
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertEqual(r['chipOnDepois'], [False, True, False, False])
        cfg = r['chartConfigDepois']
        self.assertEqual(cfg['nLabels'], 120)
        self.assertEqual(cfg['primeiroLabel'], fixture_hist['labels'][400 - 120])
        self.assertEqual(cfg['ultimoLabel'], fixture_hist['labels'][-1])

    def test_k4_historico_completo_envia_todas_as_921_observacoes_sem_perdas(self):
        fixture_hist = _roni_hist_fixture(921)
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': fixture_hist,
                  'clicarChipIndice': 3})  # 'Histórico completo'
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertEqual(r['chipOnDepois'], [False, False, False, True])
        self.assertTrue(r['canvasVisibleDepois'])
        cfg = r['chartConfigDepois']
        self.assertEqual(cfg['nLabels'], 921)
        self.assertEqual(cfg['primeiroLabel'], fixture_hist['labels'][0])
        self.assertEqual(cfg['ultimoLabel'], fixture_hist['labels'][-1])

    def test_k5_serie_menor_que_o_periodo_selecionado_usa_so_as_observacoes_existentes(self):
        # Teste de aceitação 3 (Fase 3B.2, Seção 10): série com só 50
        # observações, usuário seleciona "10 anos" (120) -> usa as 50
        # existentes, NUNCA preenche lacuna/pad para completar 120.
        fixture_hist = _roni_hist_fixture(50)
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': fixture_hist,
                  'clicarChipIndice': 1})  # '10 anos' (120, > 50 disponíveis)
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        cfg = r['chartConfigDepois']
        self.assertEqual(cfg['nLabels'], 50)
        self.assertEqual(cfg['nValoresRoni'], 50)
        self.assertEqual(cfg['primeiroLabel'], fixture_hist['labels'][0])
        self.assertEqual(cfg['ultimoLabel'], fixture_hist['labels'][-1])

    def test_k6_sem_roni_hist_valido_card_fica_oculto_sem_erro(self):
        # RONI_HIST inválido (labels/valores de tamanhos diferentes) ->
        # _roniHistValido() recusa, card permanece display:none, sem
        # exceção JS — nunca uma falha silenciosa que trava a página.
        hist_invalido = _roni_hist_fixture(5)
        hist_invalido['valores'] = hist_invalido['valores'][:-1]
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': hist_invalido})
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertFalse(r['cardVisible'])

    def test_l1_viewport_desktop_sem_erro_js(self):
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': _roni_hist_fixture(150),
                  'viewport': {'width': 1440, 'height': 900}})
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertTrue(r['cardVisible'])
        self.assertIn('1,97', r['kRoniText'].replace('.', ','))

    def test_l2_viewport_mobile_sem_erro_js(self):
        r = _run({'roni': _RONI_FIXTURE, 'roni_hist': _roni_hist_fixture(150),
                  'viewport': {'width': 390, 'height': 844}})
        self.assertEqual(r['consoleErrors'], [])
        self.assertEqual(r['pageErrors'], [])
        self.assertTrue(r['cardVisible'])
        self.assertTrue(r['kRoniClasseNota'])


if __name__ == '__main__':
    unittest.main()
