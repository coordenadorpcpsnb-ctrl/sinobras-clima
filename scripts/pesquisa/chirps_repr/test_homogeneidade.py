#!/usr/bin/env python3
"""
test_homogeneidade.py — Fase CHIRPS-REPR.

Valida homogeneidade.py contra:
 (a) series sinteticas com quebra em posicao CONHECIDA (constructed by
     hand, nao pelas proprias funcoes sob teste);
 (b) series constantes/sem quebra (deve nao apontar quebra falsa
     dominante e p alto);
 (c) para Pettitt, uma segunda implementacao independente (O(n^2) por
     formula direta de postos, escrita separadamente da de producao)
     usada so dentro deste arquivo de teste, para conferencia cruzada.

Roda com:
    python -m unittest scripts.pesquisa.chirps_repr.test_homogeneidade -v
"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import homogeneidade as hom  # noqa: E402


def _pettitt_referencia(x):
    """Segunda implementacao, independente, so para o teste conferir
    a de producao — usa ranks (scipy-like) em vez da soma de sinais
    O(n^2) direta."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    ranks = np.argsort(np.argsort(x)) + 1  # postos 1..n, sem tratamento de empate especial
    Ut = np.array([2 * np.sum(ranks[: t + 1]) - (t + 1) * (n + 1) for t in range(n - 1)])
    K = int(np.max(np.abs(Ut)))
    ponto = int(np.argmax(np.abs(Ut)))
    return K, ponto


class PettittTestCase(unittest.TestCase):

    def test_a_quebra_clara_na_metade_e_detectada_na_posicao_certa(self):
        rng = np.random.RandomState(42)
        serie = np.concatenate([
            rng.normal(10, 1, 30),
            rng.normal(20, 1, 30),
        ])
        K, ponto, p = hom.pettitt(serie)
        self.assertTrue(25 <= ponto <= 34, f"ponto={ponto}, esperado perto de 29")
        self.assertLess(p, 0.01)

    def test_b_serie_sem_quebra_real_tem_p_alto(self):
        rng = np.random.RandomState(1)
        serie = rng.normal(10, 1, 60)
        K, ponto, p = hom.pettitt(serie)
        self.assertGreater(p, 0.05)

    def test_c_concorda_com_implementacao_independente_de_referencia(self):
        rng = np.random.RandomState(7)
        serie = np.concatenate([rng.normal(5, 2, 20), rng.normal(9, 2, 25)])
        K_prod, ponto_prod, _ = hom.pettitt(serie)
        K_ref, ponto_ref = _pettitt_referencia(serie)
        self.assertEqual(K_prod, K_ref)
        self.assertEqual(ponto_prod, ponto_ref)

    def test_d_quebra_no_inicio_e_no_fim_tambem_detectada(self):
        # Pettitt e baseado em postos (so a ORDEM importa, nao a
        # magnitude) -- uma quebra perto da borda tem poder estatistico
        # menor quanto maior o segundo segmento (K~n1*n2 cresce mais
        # devagar que n^3 no denominador da formula assintotica); n
        # total moderado com separacao perfeita ainda cruza o limiar.
        serie = np.array([1.0] * 5 + [2.0] * 10)
        K, ponto, p = hom.pettitt(serie)
        self.assertEqual(ponto, 4)
        self.assertLess(p, 0.05)

    def test_e_n_menor_que_3_lanca(self):
        with self.assertRaises(ValueError):
            hom.pettitt([1.0, 2.0])


class SnhtTestCase(unittest.TestCase):

    def test_a_quebra_clara_eleva_t_e_aponta_posicao_certa(self):
        rng = np.random.RandomState(3)
        serie = np.concatenate([rng.normal(0, 1, 40), rng.normal(5, 1, 40)])
        T, ponto = hom.snht(serie)
        self.assertGreater(T, 20)  # T tipico de quebra forte e bem maior que isso
        self.assertTrue(35 <= ponto <= 44)

    def test_b_serie_homogenea_tem_t_baixo(self):
        rng = np.random.RandomState(4)
        serie = rng.normal(0, 1, 50)
        T, ponto = hom.snht(serie)
        self.assertLess(T, 15)  # limiar critico tabelado ~8-10 p/ n grande; T baixo esperado

    def test_c_desvio_padrao_zero_nao_lanca(self):
        T, ponto = hom.snht(np.ones(10))
        self.assertEqual(T, 0.0)


class BuishandTestCase(unittest.TestCase):

    def test_a_quebra_clara_detectada(self):
        rng = np.random.RandomState(5)
        serie = np.concatenate([rng.normal(0, 1, 30), rng.normal(4, 1, 30)])
        Q, R, ponto = hom.buishand(serie)
        self.assertGreater(Q, 3.0)  # limiar critico tabelado ~1.5-2 p/ Q/sqrt(n) a 5%
        self.assertTrue(25 <= ponto <= 34)

    def test_b_serie_homogenea_q_baixo(self):
        rng = np.random.RandomState(6)
        serie = rng.normal(0, 1, 50)
        Q, R, ponto = hom.buishand(serie)
        self.assertLess(Q / math_sqrt(50), 2.0)


def math_sqrt(v):
    import math
    return math.sqrt(v)


class MannKendallTestCase(unittest.TestCase):

    def test_a_tendencia_crescente_clara_e_detectada(self):
        serie = np.arange(1, 51, dtype=float) + np.random.RandomState(9).normal(0, 0.5, 50)
        S, z, p = hom.mann_kendall(serie)
        self.assertGreater(S, 0)
        self.assertLess(p, 0.01)

    def test_b_serie_sem_tendencia_nao_significativa(self):
        rng = np.random.RandomState(10)
        serie = rng.normal(0, 1, 50)
        S, z, p = hom.mann_kendall(serie)
        self.assertGreater(p, 0.05)

    def test_c_tendencia_decrescente_s_negativo(self):
        serie = np.arange(50, 0, -1, dtype=float)
        S, z, p = hom.mann_kendall(serie)
        self.assertLess(S, 0)


class SenSlopeTestCase(unittest.TestCase):

    def test_a_reta_perfeita_inclinacao_exata(self):
        serie = np.array([2.0 * i + 3 for i in range(20)])
        slope = hom.sen_slope(serie)
        self.assertAlmostEqual(slope, 2.0, places=6)

    def test_b_serie_constante_inclinacao_zero(self):
        serie = np.ones(20) * 5.0
        slope = hom.sen_slope(serie)
        self.assertAlmostEqual(slope, 0.0, places=6)


class MultiplicidadeTestCase(unittest.TestCase):

    def test_a_bonferroni_limiar_correto(self):
        rejeita, limiar = hom.bonferroni([0.001, 0.5, 0.004, 0.9], alpha=0.05)
        self.assertAlmostEqual(limiar, 0.0125)
        # 0.001 <= 0.0125 e 0.004 <= 0.0125 rejeitam; 0.5 e 0.9 nao
        self.assertEqual(rejeita, [True, False, True, False])

    def test_b_fdr_bh_mais_permissivo_que_bonferroni(self):
        p = [0.001, 0.01, 0.02, 0.5, 0.9]
        rejeita_bonf, _ = hom.bonferroni(p, alpha=0.05)
        rejeita_fdr, p_adj = hom.fdr_bh(p, alpha=0.05)
        self.assertGreaterEqual(sum(rejeita_fdr), sum(rejeita_bonf))

    def test_c_fdr_ordem_preservada(self):
        p = [0.9, 0.001, 0.5]
        rejeita, p_adj = hom.fdr_bh(p, alpha=0.05)
        # o menor p bruto deve continuar tendo o menor p ajustado
        self.assertEqual(int(np.argmin(p_adj)), 1)


if __name__ == '__main__':
    unittest.main()
