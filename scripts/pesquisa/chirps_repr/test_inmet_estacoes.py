#!/usr/bin/env python3
"""Testes de inmet_estacoes.py — Fase CHIRPS-REPR. So dado sintetico/mock
(sem precipitacao real do INMET disponivel nesta fase)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import inmet_estacoes as ie  # noqa: E402


class CatalogoTestCase(unittest.TestCase):
    def test_a_normaliza_campos_e_converte_lat_lon(self):
        bruto = [{'CD_ESTACAO': 'A021', 'DC_NOME': 'ARAGUAINA', 'SG_ESTADO': 'TO',
                  'TP_ESTACAO': 'Automatica', 'CD_SITUACAO': 'Operante',
                  'DT_INICIO_OPERACAO': '2007-01-25', 'DT_FIM_OPERACAO': None,
                  'VL_LATITUDE': '-7.10388888', 'VL_LONGITUDE': '-48.20111111'}]
        out = ie.carregar_catalogo(bruto)
        self.assertEqual(len(out), 1)
        self.assertAlmostEqual(out[0]['lat'], -7.10388888)
        self.assertEqual(out[0]['codigo'], 'A021')

    def test_b_lat_lon_invalido_vira_none_nao_zero(self):
        bruto = [{'CD_ESTACAO': 'X', 'VL_LATITUDE': 'n/d', 'VL_LONGITUDE': None}]
        out = ie.carregar_catalogo(bruto)
        self.assertIsNone(out[0]['lat'])
        self.assertIsNone(out[0]['lon'])


class DistanciaTestCase(unittest.TestCase):
    def test_a_haversine_pontos_identicos_e_zero(self):
        # coordenadas arbitrarias de teste, sem relacao com nenhuma
        # fazenda/propriedade real
        self.assertAlmostEqual(ie.haversine_km(10.0, 20.0, 10.0, 20.0), 0.0, places=6)

    def test_b_faixa_distancia_limites(self):
        self.assertEqual(ie.faixa_distancia(49.9), '<50km')
        self.assertEqual(ie.faixa_distancia(50.0), '50-100km')
        self.assertEqual(ie.faixa_distancia(99.9), '50-100km')
        self.assertEqual(ie.faixa_distancia(200.0), '>200km')

    def test_c_filtrar_candidatos_descarta_fora_do_raio(self):
        catalogo = ie.carregar_catalogo([
            {'CD_ESTACAO': 'PERTO', 'VL_LATITUDE': '-7.9', 'VL_LONGITUDE': '-48.0'},
            {'CD_ESTACAO': 'LONGE', 'VL_LATITUDE': '10.0', 'VL_LONGITUDE': '10.0'},
        ])
        # ponto de referencia arbitrario de teste (nao e coordenada de
        # fazenda), escolhido so para cair perto de 'PERTO' e longe de
        # 'LONGE' no mock acima
        cand = ie.filtrar_candidatos(catalogo, -8.0, -48.0, raio_km=250)
        codigos = [c['codigo'] for c in cand]
        self.assertIn('PERTO', codigos)
        self.assertNotIn('LONGE', codigos)


class ParseSerieMensalTestCase(unittest.TestCase):
    def test_a_mes_completo_soma_corretamente(self):
        # janeiro tem 31 dias — mock com todos presentes
        registros = [{'DT_MEDICAO': f'2020-01-{d:02d}', 'CHUVA': 1.0} for d in range(1, 32)]
        r = ie.parsear_serie_mensal_de_diarios(registros)
        self.assertEqual(r[(2020, 1)], 31.0)

    def test_b_mes_com_dia_faltando_fica_ausente_nunca_zero(self):
        registros = [{'DT_MEDICAO': f'2020-02-{d:02d}', 'CHUVA': 1.0} for d in range(1, 29) if d != 15]
        r = ie.parsear_serie_mensal_de_diarios(registros)
        self.assertIsNone(r[(2020, 2)])

    def test_c_valor_none_no_meio_invalida_o_mes(self):
        registros = [{'DT_MEDICAO': f'2020-03-{d:02d}', 'CHUVA': 1.0} for d in range(1, 32)]
        registros[10]['CHUVA'] = None
        r = ie.parsear_serie_mensal_de_diarios(registros)
        self.assertIsNone(r[(2020, 3)])

    def test_d_valor_negativo_invalida_o_mes(self):
        registros = [{'DT_MEDICAO': f'2020-04-{d:02d}', 'CHUVA': 1.0} for d in range(1, 31)]
        registros[0]['CHUVA'] = -5.0
        r = ie.parsear_serie_mensal_de_diarios(registros)
        self.assertIsNone(r[(2020, 4)])

    def test_e_data_malformada_ignorada_sem_lancar(self):
        registros = [{'DT_MEDICAO': 'nao-e-data', 'CHUVA': 1.0}]
        r = ie.parsear_serie_mensal_de_diarios(registros)
        self.assertEqual(r, {})

    def test_f_zero_legitimo_de_chuva_e_aceito_como_zero(self):
        registros = [{'DT_MEDICAO': f'2020-06-{d:02d}', 'CHUVA': 0.0} for d in range(1, 31)]
        r = ie.parsear_serie_mensal_de_diarios(registros)
        self.assertEqual(r[(2020, 6)], 0.0)


if __name__ == '__main__':
    unittest.main()
