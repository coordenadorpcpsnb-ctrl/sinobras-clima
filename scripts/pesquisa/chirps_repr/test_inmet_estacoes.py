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


class DistanciaBordaEnvelopeTestCase(unittest.TestCase):
    """So com pontos SINTETICOS (longe de qualquer fazenda/estacao
    real) e com o poligono REAL de data/fazendas.geojson (ja publico,
    sem identificacao de fazenda) — nunca imprime/grava o ponto de
    referencia do envelope, so a distancia resultante."""

    def test_a_ponto_bem_longe_cai_em_mais_de_200km(self):
        # (10.0, 10.0) e um ponto arbitrario no meio do Atlantico/Africa,
        # sem relacao com nenhuma fazenda ou estacao real — so para
        # testar o caso "bem fora" do envelope
        d = ie.distancia_borda_envelope_km(10.0, 10.0)
        self.assertGreater(d, 200)
        self.assertEqual(ie.faixa_distancia_envelope(d), '>200km')

    def test_b_faixa_dentro_quando_flag_dentro_e_true(self):
        self.assertEqual(ie.faixa_distancia_envelope(0.0, dentro=True), 'dentro')
        self.assertEqual(ie.faixa_distancia_envelope(123.4, dentro=True), 'dentro')

    def test_c_faixas_por_limite_numerico(self):
        self.assertEqual(ie.faixa_distancia_envelope(49.9), '<50km')
        self.assertEqual(ie.faixa_distancia_envelope(50.0), '50-100km')
        self.assertEqual(ie.faixa_distancia_envelope(150.0), '100-200km')
        self.assertEqual(ie.faixa_distancia_envelope(200.1), '>200km')

    def test_d_distancia_nunca_negativa(self):
        # qualquer ponto sintetico distante — so garante que a funcao
        # nunca devolve negativo (erro de sinal na reprojecao UTM)
        d = ie.distancia_borda_envelope_km(-20.0, -60.0)
        self.assertGreaterEqual(d, 0.0)


class PeriodoCobreQuebraTestCase(unittest.TestCase):
    def test_a_cobertura_completa_1985_2005(self):
        self.assertEqual(ie.periodo_cobre_quebra('1980-01-01', '2010-01-01'), 'completa')

    def test_b_ainda_operante_fim_none_conta_como_completa_se_inicio_cobre(self):
        self.assertEqual(ie.periodo_cobre_quebra('1980-01-01', None), 'completa')

    def test_c_cobertura_parcial_comeca_depois_do_inicio_da_quebra(self):
        self.assertEqual(ie.periodo_cobre_quebra('1995-01-01', '2010-01-01'), 'parcial')

    def test_d_cobertura_parcial_termina_antes_do_fim_da_quebra(self):
        self.assertEqual(ie.periodo_cobre_quebra('1980-01-01', '1990-01-01'), 'parcial')

    def test_e_sem_sobreposicao_nenhuma(self):
        self.assertEqual(ie.periodo_cobre_quebra('2010-01-01', '2020-01-01'), 'nenhuma')

    def test_f_inicio_ausente_ou_ilegivel_e_nenhuma_nunca_presume(self):
        self.assertEqual(ie.periodo_cobre_quebra(None, '2010-01-01'), 'nenhuma')
        self.assertEqual(ie.periodo_cobre_quebra('data-invalida', '2010-01-01'), 'nenhuma')


class ClassificarPrioridadeTestCase(unittest.TestCase):
    def test_a_alta_convencional_cobertura_completa_e_perto(self):
        est = {'tipo': 'Convencional', 'inicio_operacao': '1980-01-01', 'fim_operacao': None}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=150.0), 'ALTA')

    def test_b_alta_tambem_quando_dentro_do_envelope(self):
        est = {'tipo': 'Convencional', 'inicio_operacao': '1970-01-01', 'fim_operacao': '2020-01-01'}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=0.0, dentro=True), 'ALTA')

    def test_c_convencional_mas_longe_demais_nao_e_alta(self):
        est = {'tipo': 'Convencional', 'inicio_operacao': '1980-01-01', 'fim_operacao': None}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=250.0), 'BAIXA')

    def test_d_media_cobertura_parcial_convencional(self):
        est = {'tipo': 'Convencional', 'inicio_operacao': '1995-01-01', 'fim_operacao': None}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=150.0), 'MEDIA')

    def test_e_media_automatica_perto_mesmo_sem_cobrir_a_quebra(self):
        est = {'tipo': 'Automatica', 'inicio_operacao': '2015-01-01', 'fim_operacao': None}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=80.0), 'MEDIA')

    def test_f_baixa_automatica_longe(self):
        est = {'tipo': 'Automatica', 'inicio_operacao': '2015-01-01', 'fim_operacao': None}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=150.0), 'BAIXA')

    def test_g_baixa_sem_cobertura_nenhuma_e_convencional(self):
        est = {'tipo': 'Convencional', 'inicio_operacao': '2010-01-01', 'fim_operacao': None}
        self.assertEqual(ie.classificar_prioridade(est, dist_km=50.0), 'BAIXA')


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
