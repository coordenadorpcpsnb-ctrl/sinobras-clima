#!/usr/bin/env python3
"""
tests/test_localizacao_envelope.py — impede a regressão corrigida em
claude/fix-localizacao-envelope: FAZENDAS_LAT/FAZENDAS_LON (-7.80,
-47.95) era um ponto a ~230km do envelope real das fazendas
(data/fazendas.geojson), gravado por erro em d463f5a (ver
docs/correcao-localizacao.md e CLAUDE.md, armadilha 10).

Não usa nenhuma coordenada real de fazenda nos asserts — só compara
contra o próprio polígono de data/fazendas.geojson (já público,
versionado desde antes desta correção) e contra inspeção de código
fonte. Nenhuma requisição de rede real: climateserv.api.request_data
e urllib.request.urlopen são substituídos por monkeypatch.

Roda com:
    python3 -m unittest tests.test_localizacao_envelope -v
"""

import ast
import inspect
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from shapely.geometry import Point, Polygon

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import _chirps                       # noqa: E402
import _openmeteo as om              # noqa: E402
import _farm_geometry as geo         # noqa: E402


class _FakeResponse:
    """Stand-in mínimo para o objeto devolvido por urlopen (suporta
    `with ... as r: r.read()`)."""

    def __init__(self, payload):
        self._payload = json.dumps(payload).encode('utf-8')

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _nomes_referenciados_no_corpo(func):
    """Nomes de variável (ast.Name) realmente usados no CÓDIGO da
    função — não no docstring (que é só um nó Constant/Expr, não
    Name). Permite documentar o erro histórico em prosa sem que o
    teste de regressão dispare em falso positivo."""
    arvore = ast.parse(inspect.getsource(func))
    return {n.id for n in ast.walk(arvore) if isinstance(n, ast.Name)}


class FonteCodigoNaoUsaMaisPontoFixoTestCase(unittest.TestCase):
    """Inspeção estática: as funções de produção não podem voltar a
    referenciar FAZENDAS_LAT/FAZENDAS_LON no próprio CÓDIGO (fora do
    docstring) — só o envelope (via _farm_geometry) pode decidir a
    geometria."""

    def test_buscar_prec_chirps_nao_usa_fazendas_lat_lon(self):
        nomes = _nomes_referenciados_no_corpo(_chirps.buscar_prec_chirps)
        self.assertNotIn('FAZENDAS_LAT', nomes)
        self.assertNotIn('FAZENDAS_LON', nomes)
        self.assertIn('anel_simplificado', nomes)

    def test_buscar_prec_openmeteo_nao_usa_fazendas_lat_lon(self):
        nomes = _nomes_referenciados_no_corpo(om.buscar_prec_openmeteo)
        self.assertNotIn('FAZENDAS_LAT', nomes)
        self.assertNotIn('FAZENDAS_LON', nomes)
        self.assertIn('_grade_pontos_envelope', nomes)

    def test_grade_pontos_envelope_nao_usa_fazendas_lat_lon(self):
        nomes = _nomes_referenciados_no_corpo(om._grade_pontos_envelope)
        self.assertNotIn('FAZENDAS_LAT', nomes)
        self.assertNotIn('FAZENDAS_LON', nomes)

    def test_buscar_prec_chirps_zonal_nao_usa_fazendas_lat_lon(self):
        nomes = _nomes_referenciados_no_corpo(_chirps.buscar_prec_chirps_zonal)
        self.assertNotIn('FAZENDAS_LAT', nomes)
        self.assertNotIn('FAZENDAS_LON', nomes)
        self.assertIn('buscar_prec_chirps', nomes)

    def test_buscar_prec_chc_preliminar_zonal_nao_usa_fazendas_lat_lon(self):
        nomes = _nomes_referenciados_no_corpo(_chirps.buscar_prec_chc_preliminar_zonal)
        self.assertNotIn('FAZENDAS_LAT', nomes)
        self.assertNotIn('FAZENDAS_LON', nomes)
        self.assertIn('poligono', nomes)


class ChirpsUsaGeometriaDoEnvelopeTestCase(unittest.TestCase):
    """Captura o anel/geometria realmente enviado ao ClimateSERV e
    confirma que está dentro (ou na borda) do envelope real — nunca a
    caixa pequena ao redor do ponto antigo."""

    def test_anel_enviado_e_o_anel_do_envelope_real(self):
        anel_esperado, _ = geo.anel_simplificado()
        capturado = {}

        def _fake_request_data(dataset, stat, ini, fim, geom, *args, **kwargs):
            capturado['geom'] = geom
            return {'data': []}

        with patch.object(_chirps.api, 'request_data', side_effect=_fake_request_data):
            _chirps.buscar_prec_chirps(2024, 1, 2024, 1)

        self.assertIn('geom', capturado, "buscar_prec_chirps não chamou o ClimateSERV")
        self.assertEqual(
            capturado['geom'], anel_esperado,
            "buscar_prec_chirps deveria enviar exatamente o anel de "
            "_farm_geometry.anel_simplificado(), não outra geometria")

        # nenhum vértice do anel enviado pode ser o ponto antigo (nem a
        # caixa de 0.01° ao redor dele, que teria amplitude bem menor
        # que o envelope real)
        poly_envelope = geo.poligono()
        for lon, lat in capturado['geom']:
            self.assertTrue(
                Point(lon, lat).distance(poly_envelope) < 0.05,
                f"vértice do anel enviado ({lon},{lat}) está fora do "
                f"envelope real (distância > ~5km) — pode ser regressão "
                f"para o ponto antigo")

    def test_buscar_prec_chirps_e_zonal_retornam_o_mesmo_valor(self):
        """As duas funções agora fazem a mesma busca espacial — zonal é
        só um alias de rótulo (ver docstring de buscar_prec_chirps_zonal)."""
        resposta = {
            'data': [
                {'year': 2024, 'month': 1, 'day': d, 'value': {'avg': 1.0}}
                for d in range(1, 32)
            ]
        }
        with patch.object(_chirps.api, 'request_data', return_value=resposta):
            df_ponto = _chirps.buscar_prec_chirps(2024, 1, 2024, 1)
            df_zonal = _chirps.buscar_prec_chirps_zonal(2024, 1, 2024, 1)

        self.assertEqual(df_ponto.iloc[0]['prec'], df_zonal.iloc[0]['prec'])
        self.assertEqual(df_ponto.iloc[0]['fonte'], 'CHIRPS')
        self.assertEqual(df_zonal.iloc[0]['fonte'], 'CHIRPS-zonal')


class GradePontosEnvelopeTestCase(unittest.TestCase):
    """_grade_pontos_envelope() nunca pode devolver um ponto fora do
    polígono real — essa é a garantia central contra a regressão."""

    def test_todos_os_pontos_da_grade_estao_dentro_do_envelope(self):
        poly = geo.poligono()
        pontos = om._grade_pontos_envelope()
        self.assertGreaterEqual(len(pontos), 1)
        for lat, lon in pontos:
            self.assertTrue(
                poly.contains(Point(lon, lat)) or poly.touches(Point(lon, lat)),
                f"ponto da grade ({lat},{lon}) fora do envelope real")

    def test_fallback_com_poligono_estreito_ainda_fica_dentro_dele(self):
        """Com um polígono sintético bem mais estreito que o
        espaçamento inicial (0.1°), a redução adaptativa de
        espaçamento (ou o fallback de centroide) ainda tem que
        devolver um ponto dentro do próprio polígono sintético — nunca
        fora dele, nunca o ponto antigo."""
        estreito = Polygon([(10.0, 20.0), (10.01, 20.0), (10.01, 20.01), (10.0, 20.01)])
        with patch.object(geo, 'poligono', return_value=estreito):
            pontos = om._grade_pontos_envelope()
        self.assertGreaterEqual(len(pontos), 1)
        for lat, lon in pontos:
            self.assertTrue(
                estreito.buffer(1e-6).contains(Point(lon, lat)),
                f"ponto de fallback ({lat},{lon}) fora do polígono sintético estreito")


class OpenMeteoUsaGradeDoEnvelopeTestCase(unittest.TestCase):
    """Confirma que buscar_prec_openmeteo monta a URL com a grade
    inteira (todos os pontos, não o ponto antigo) e agrega corretamente."""

    def test_url_contem_todos_os_pontos_da_grade_e_media_e_calculada(self):
        pontos = om._grade_pontos_envelope()
        n = len(pontos)

        tempos = [f'2024-01-{d:02d}' for d in range(1, 32)]
        urls_chamadas = []

        def _fake_urlopen(req, timeout=30):
            urls_chamadas.append(req.full_url)
            # cada ponto devolve um valor diário diferente (índice do
            # ponto + 1), para confirmar que a média de fato combina
            # os pontos e não só repete um deles
            respostas = [
                {'daily': {'time': tempos, 'precipitation_sum': [float(i + 1)] * len(tempos)}}
                for i in range(n)
            ]
            return _FakeResponse(respostas)

        with patch.object(om.urllib.request, 'urlopen', side_effect=_fake_urlopen):
            df = om.buscar_prec_openmeteo(2024, 1, 2024, 1)

        self.assertEqual(len(urls_chamadas), 1, "deveria ser UMA chamada batch, não uma por ponto")
        url = urls_chamadas[0]
        self.assertEqual(url.count(','), 2 * (n - 1), "a URL deveria listar os n pontos da grade")

        media_esperada = round(sum(range(1, n + 1)) / n, 1)
        self.assertEqual(len(df), 1)
        self.assertAlmostEqual(df.iloc[0]['prec'], media_esperada * 31, places=1)
        self.assertEqual(df.iloc[0]['fonte'], 'OpenMeteo-ERA5')

    def test_mes_incompleto_em_um_ponto_invalida_o_mes_inteiro(self):
        """Se SÓ UM ponto da grade não tiver o mês completo, o mês não
        pode ser aceito com a média dos pontos restantes."""
        pontos = om._grade_pontos_envelope()
        n = len(pontos)
        if n < 2:
            self.skipTest("envelope atual só gera 1 ponto na grade — nada a combinar")

        tempos_completos = [f'2024-01-{d:02d}' for d in range(1, 32)]

        def _fake_urlopen(req, timeout=30):
            respostas = []
            for i in range(n):
                if i == 0:
                    # primeiro ponto com um dia faltando
                    t = tempos_completos[:-1]
                    v = [1.0] * len(t)
                else:
                    t = tempos_completos
                    v = [1.0] * len(t)
                respostas.append({'daily': {'time': t, 'precipitation_sum': v}})
            return _FakeResponse(respostas)

        with patch.object(om.urllib.request, 'urlopen', side_effect=_fake_urlopen):
            df = om.buscar_prec_openmeteo(2024, 1, 2024, 1)

        self.assertTrue(df.empty, "mês incompleto em um único ponto deveria invalidar o mês inteiro")


if __name__ == '__main__':
    unittest.main()
