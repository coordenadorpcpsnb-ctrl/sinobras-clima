#!/usr/bin/env python3
"""Testes de proveniencia_revisao.py, Fase CHIRPS-REPR v2, com series
sinteticas de valor conhecido -- nunca reaproveita a funcao de producao
para testar a si mesma."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import proveniencia_revisao as pr  # noqa: E402


def _serie(anos, valores_por_mes_ano):
    """Monta DataFrame [ano, mes, v] a partir de dict {(ano,mes): valor}."""
    rows = [(a, m, v) for (a, m), v in valores_por_mes_ano.items()]
    return pd.DataFrame(rows, columns=['ano', 'mes', 'v'])


class AnomaliaMensalTestCase(unittest.TestCase):
    def test_a_remove_climatologia_do_proprio_mes(self):
        # mes 1 sempre 100, mes 2 sempre 200 -- anomalia deve ser 0 em tudo
        d = {(a, 1): 100.0 for a in range(1981, 1991)}
        d.update({(a, 2): 200.0 for a in range(1981, 1991)})
        df = _serie(None, d)
        anom = pr.anomalia_mensal(df, 'mes', 'v')
        self.assertTrue(np.allclose(anom, 0.0))

    def test_b_desvio_de_um_ano_aparece_na_anomalia(self):
        d = {(a, 1): 100.0 for a in range(1981, 1991)}
        d[(1985, 1)] = 150.0  # um ano com desvio de +50 em relacao a climatologia do mes
        df = _serie(None, d).sort_values(['ano', 'mes']).reset_index(drop=True)
        anom = pr.anomalia_mensal(df, 'mes', 'v')
        idx_1985 = df.index[df['ano'] == 1985][0]
        self.assertAlmostEqual(anom[idx_1985], 50.0 * 9 / 10, places=3)  # climatologia inclui o proprio 1985


class CorrelacaoAnomaliaPorSubperiodoTestCase(unittest.TestCase):
    def test_a_duas_series_identicas_tem_correlacao_1_nos_dois_subperiodos(self):
        vals = {(a, m): 10 * m + (a % 3) for a in range(1981, 2011) for m in range(1, 13)}
        a = _serie(None, vals).rename(columns={'v': 'va'})
        b = a.rename(columns={'va': 'vb'})
        out = pr.correlacao_anomalia_por_subperiodo(a, b, 'va', 'vb', split_year=1996)
        self.assertAlmostEqual(out['pre']['correlacao_anomalia'], 1.0, places=6)
        self.assertAlmostEqual(out['pos']['correlacao_anomalia'], 1.0, places=6)

    def test_b_series_sem_relacao_tem_correlacao_baixa(self):
        rng = np.random.default_rng(42)
        anos = list(range(1981, 2011))
        va = {(a, m): float(rng.normal()) for a in anos for m in range(1, 13)}
        vb = {(a, m): float(rng.normal()) for a in anos for m in range(1, 13)}
        a = _serie(None, va).rename(columns={'v': 'va'})
        b = _serie(None, vb).rename(columns={'v': 'vb'})
        out = pr.correlacao_anomalia_por_subperiodo(a, b, 'va', 'vb', split_year=1996)
        self.assertLess(abs(out['pre']['correlacao_anomalia']), 0.4)

    def test_c_amostra_insuficiente_reportada_sem_lancar(self):
        vals = {(2020, m): 5.0 for m in range(1, 6)}  # só 5 meses, sempre pos-1996
        a = _serie(None, vals).rename(columns={'v': 'va'})
        b = a.rename(columns={'va': 'vb'})
        out = pr.correlacao_anomalia_por_subperiodo(a, b, 'va', 'vb', split_year=1996)
        self.assertIsNone(out['pre']['correlacao_anomalia'])
        self.assertIn('insuficiente', out['pre']['motivo'])


class PctMesesIdenticosTestCase(unittest.TestCase):
    def test_a_series_identicas_sao_100_por_cento(self):
        a = pd.Series([1.0, 2.0, 3.0, 4.0])
        self.assertEqual(pr.pct_meses_identicos(a, a.copy()), 100.0)

    def test_b_series_totalmente_diferentes_sao_0_por_cento(self):
        a = pd.Series([1.0, 2.0, 3.0])
        b = pd.Series([100.0, 200.0, 300.0])
        self.assertEqual(pr.pct_meses_identicos(a, b), 0.0)


class FreqZeroExatoTestCase(unittest.TestCase):
    def test_a_pluviometro_simulado_tem_muitos_zeros(self):
        s = pd.Series([0.0] * 60 + [10.0] * 40)  # 60% zero exato, estilo posto em mes seco
        r = pr.freq_zero_exato(s)
        self.assertAlmostEqual(r['pct_zero_exato'], 60.0)

    def test_b_grade_simulada_quase_nunca_bate_zero_exato(self):
        s = pd.Series([0.3, 0.1, 0.05, 1.2, 2.3] * 20)  # nunca exatamente 0
        r = pr.freq_zero_exato(s)
        self.assertEqual(r['pct_zero_exato'], 0.0)


class TesteRelativoTestCase(unittest.TestCase):
    def test_a_denominador_quase_zero_vira_nan_na_razao_mas_diferenca_fica(self):
        a = pd.Series([5.0, 10.0])
        b = pd.Series([0.1, 20.0])  # primeiro mes com b quase zero
        r = pr.teste_relativo(a, b, zero_tol=1.0)
        self.assertTrue(np.isnan(r['razao'].iloc[0]))
        self.assertFalse(np.isnan(r['diferenca'].iloc[0]))
        self.assertEqual(r['n_meses_denominador_proximo_de_zero_descartados_da_razao'], 1)

    def test_b_log_razao_zero_quando_series_identicas(self):
        a = pd.Series([10.0, 20.0, 30.0])
        b = pd.Series([10.0, 20.0, 30.0])
        r = pr.teste_relativo(a, b, zero_tol=1.0)
        self.assertTrue(np.allclose(r['log_razao'], 0.0))


class ClassificarTestCase(unittest.TestCase):
    def test_a_grade_forte(self):
        c = pr.classificar_pluviometro_vs_grade(0.9, 0.85, pct_identicos=20,
                                                 pct_zero_candidata=2, pct_zero_referencia=1)
        self.assertEqual(c, 'DERIVADA DE GRADE')

    def test_b_pluviometro_forte(self):
        c = pr.classificar_pluviometro_vs_grade(0.5, 0.6, pct_identicos=5,
                                                 pct_zero_candidata=25, pct_zero_referencia=3)
        self.assertEqual(c, 'PROVAVELMENTE PLUVIOMETRO')

    def test_c_conflito_vira_indeterminada(self):
        # correlacao alta (parece grade) mas zero muito mais frequente (parece pluviometro)
        c = pr.classificar_pluviometro_vs_grade(0.9, 0.9, pct_identicos=20,
                                                 pct_zero_candidata=25, pct_zero_referencia=3)
        self.assertTrue(c.startswith('INDETERMINADA'))

    def test_d_amostra_insuficiente_vira_indeterminada(self):
        c = pr.classificar_pluviometro_vs_grade(None, 0.9, pct_identicos=20,
                                                 pct_zero_candidata=2, pct_zero_referencia=1)
        self.assertTrue(c.startswith('INDETERMINADA'))


if __name__ == '__main__':
    unittest.main()
