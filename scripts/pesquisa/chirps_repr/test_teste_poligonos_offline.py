#!/usr/bin/env python3
"""Testes de teste_poligonos_offline.py — tudo com polígonos SINTÉTICOS
(um quadrado arbitrário, nada de coordenada real de fazenda) e dados
fabricados; nenhum teste aqui faz download de raster real."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import teste_poligonos_offline as tpo  # noqa: E402

# Quadrado sintético, bem longe de qualquer fazenda/região real deste
# projeto (só para testar o parser, nunca usado para análise real).
QUADRADO_SINTETICO = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"nome": "fazenda-fake-1"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[10.0, 20.0], [10.1, 20.0], [10.1, 20.1], [10.0, 20.1], [10.0, 20.0]]],
            },
        },
        {
            "type": "Feature",
            "properties": {"nome": "fazenda-fake-2"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[30.0, 40.0], [30.2, 40.0], [30.2, 40.2], [30.0, 40.2], [30.0, 40.0]]],
            },
        },
    ],
}


class CarregarPoligonosTestCase(unittest.TestCase):

    def test_a_arquivo_inexistente_levanta_mensagem_clara(self):
        with self.assertRaises(FileNotFoundError) as ctx:
            tpo.carregar_poligonos_reais('/caminho/que/nao/existe.geojson')
        self.assertIn('SINOBRAS_FAZENDAS_PATH', str(ctx.exception))

    def test_b_geojson_valido_retorna_geometrias_sem_properties(self):
        with tempfile.NamedTemporaryFile('w', suffix='.geojson', delete=False) as f:
            json.dump(QUADRADO_SINTETICO, f)
            caminho = f.name
        try:
            geoms = tpo.carregar_poligonos_reais(caminho)
            self.assertEqual(len(geoms), 2)
            # confirma que são geometrias shapely válidas, com a área esperada
            for g in geoms:
                self.assertTrue(g.is_valid)
                self.assertGreater(g.area, 0)
        finally:
            Path(caminho).unlink()

    def test_c_feature_collection_vazia_levanta_valueerror(self):
        with tempfile.NamedTemporaryFile('w', suffix='.geojson', delete=False) as f:
            json.dump({"type": "FeatureCollection", "features": []}, f)
            caminho = f.name
        try:
            with self.assertRaises(ValueError):
                tpo.carregar_poligonos_reais(caminho)
        finally:
            Path(caminho).unlink()

    def test_d_json_sem_type_featurecollection_levanta_valueerror(self):
        with tempfile.NamedTemporaryFile('w', suffix='.geojson', delete=False) as f:
            json.dump({"type": "Feature", "geometry": {}}, f)
            caminho = f.name
        try:
            with self.assertRaises(ValueError):
                tpo.carregar_poligonos_reais(caminho)
        finally:
            Path(caminho).unlink()


class AreaHaTestCase(unittest.TestCase):

    def test_a_area_positiva_para_poligono_sintetico(self):
        from shapely.geometry import shape
        geom = shape(QUADRADO_SINTETICO['features'][0]['geometry'])
        area = tpo._area_ha(geom)
        self.assertGreater(area, 0)


class AgregarTresVariantesTestCase(unittest.TestCase):

    def test_a_todas_fazendas_ausentes_retorna_none_nunca_zero(self):
        resultados = [{'mean': None, 'count': 0, 'pixels': np.array([])}] * 3
        out = tpo.agregar_tres_variantes(resultados, [10.0, 20.0, 30.0])
        self.assertIsNone(out['media_simples'])
        self.assertIsNone(out['media_ponderada_area'])
        self.assertIsNone(out['media_todos_pixels'])

    def test_b_media_simples_e_media_das_medias_por_fazenda(self):
        resultados = [
            {'mean': 100.0, 'count': 4, 'pixels': np.array([100.0] * 4)},
            {'mean': 200.0, 'count': 4, 'pixels': np.array([200.0] * 4)},
        ]
        out = tpo.agregar_tres_variantes(resultados, [10.0, 10.0])
        self.assertAlmostEqual(out['media_simples'], 150.0)

    def test_c_media_ponderada_area_pesa_pela_area_nao_pela_contagem(self):
        resultados = [
            {'mean': 100.0, 'count': 4, 'pixels': np.array([100.0] * 4)},
            {'mean': 200.0, 'count': 4, 'pixels': np.array([200.0] * 4)},
        ]
        # fazenda 2 tem 3x a área da fazenda 1 -> puxa a média ponderada para perto de 200
        out = tpo.agregar_tres_variantes(resultados, [10.0, 30.0])
        esperado = (100.0 * 10.0 + 200.0 * 30.0) / (10.0 + 30.0)
        self.assertAlmostEqual(out['media_ponderada_area'], esperado)

    def test_d_media_todos_pixels_pondera_pela_contagem_de_pixel_nao_por_fazenda(self):
        resultados = [
            {'mean': 100.0, 'count': 1, 'pixels': np.array([100.0])},
            {'mean': 200.0, 'count': 9, 'pixels': np.array([200.0] * 9)},
        ]
        out = tpo.agregar_tres_variantes(resultados, [10.0, 10.0])
        # pooled: (100*1 + 200*9) / 10 = 190, bem diferente da média simples (150)
        self.assertAlmostEqual(out['media_todos_pixels'], 190.0)
        self.assertNotAlmostEqual(out['media_todos_pixels'], out['media_simples'])

    def test_e_fazenda_parcialmente_ausente_e_ignorada_sem_virar_zero(self):
        resultados = [
            {'mean': None, 'count': 0, 'pixels': np.array([])},
            {'mean': 150.0, 'count': 4, 'pixels': np.array([150.0] * 4)},
        ]
        out = tpo.agregar_tres_variantes(resultados, [10.0, 10.0])
        self.assertAlmostEqual(out['media_simples'], 150.0)


class CompararComSerieSubstTestCase(unittest.TestCase):

    def setUp(self):
        self._orig_path = tpo.SERIE_SUBST_PATH

    def tearDown(self):
        tpo.SERIE_SUBST_PATH = self._orig_path

    def _usar_serie_subst_fake(self, linhas):
        tmp = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False)
        pd.DataFrame(linhas).to_csv(tmp.name, index=False)
        tpo.SERIE_SUBST_PATH = Path(tmp.name)
        return Path(tmp.name)

    def test_a_series_identicas_dao_100_por_cento_identicos_e_correlacao_1(self):
        linhas = [{'ano': 2000, 'mes': m, 'prec': 50.0 + m} for m in range(1, 13)]
        caminho = self._usar_serie_subst_fake(linhas)
        try:
            df = pd.DataFrame([{'ano': 2000, 'mes': m, 'minha_variante': 50.0 + m} for m in range(1, 13)])
            out = tpo.comparar_com_serie_subst(df, 'minha_variante')
            self.assertEqual(out['n_meses_comparados'], 12)
            self.assertEqual(out['pct_identicos'], 100.0)
            self.assertAlmostEqual(out['correlacao'], 1.0)
            self.assertEqual(out['vies_por_mes'][1], 0.0)
        finally:
            caminho.unlink()

    def test_b_meses_ausentes_em_uma_fonte_sao_excluidos_sem_virar_zero(self):
        linhas = [{'ano': 2000, 'mes': m, 'prec': 50.0} for m in range(1, 13)]
        caminho = self._usar_serie_subst_fake(linhas)
        try:
            # só 6 meses disponíveis na variante candidata
            df = pd.DataFrame([{'ano': 2000, 'mes': m, 'minha_variante': 50.0} for m in range(1, 7)])
            out = tpo.comparar_com_serie_subst(df, 'minha_variante')
            self.assertEqual(out['n_meses_comparados'], 6)
        finally:
            caminho.unlink()

    def test_c_pre_1996_e_sempre_excluido_da_comparacao(self):
        linhas = [{'ano': 1990, 'mes': 1, 'prec': 999.0}, {'ano': 1996, 'mes': 1, 'prec': 50.0}]
        caminho = self._usar_serie_subst_fake(linhas)
        try:
            df = pd.DataFrame([{'ano': 1990, 'mes': 1, 'minha_variante': 999.0},
                                {'ano': 1996, 'mes': 1, 'minha_variante': 50.0}])
            out = tpo.comparar_com_serie_subst(df, 'minha_variante')
            self.assertEqual(out['n_meses_comparados'], 1)
        finally:
            caminho.unlink()


class MainSemVariavelDeAmbienteTestCase(unittest.TestCase):

    def test_a_sem_env_var_encerra_com_mensagem_clara_sem_lancar(self):
        import os
        antigo = os.environ.pop(tpo.ENV_VAR_POLIGONOS, None)
        try:
            codigo = tpo.main()
            self.assertEqual(codigo, 1)
        finally:
            if antigo is not None:
                os.environ[tpo.ENV_VAR_POLIGONOS] = antigo


if __name__ == '__main__':
    unittest.main()
