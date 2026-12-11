#!/usr/bin/env python3
"""
tests/test_chc_prelim_url.py — formato da URL do CHC Preliminary.

Impede a regressão corrigida no hotfix claude/hotfix-chc-prelim: o
caminho ".../products/CHIRPS-2.0/prelim/..." dava HTTP 404 (confirmado
ao vivo para vários meses de 2026, inclusive um mês — ago/2026 — que
tinha sido obtido com sucesso por essa mesma função em 11/09/2026,
sugerindo reorganização do diretório do lado do servidor, sem
redirect). Caminho correto, testado ao vivo: ".../products/CHIRPS/v2.0/
prelim/...". Nenhuma chamada de rede aqui — só valida a string montada.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))
import _chirps  # noqa: E402


class CHCPrelimUrlTestCase(unittest.TestCase):

    def test_a_segmento_de_diretorio_e_chirps_barra_v2_0(self):
        self.assertIn('/products/CHIRPS/v2.0/prelim/', _chirps.CHC_PRELIM_URL)
        self.assertNotIn('/products/CHIRPS-2.0/', _chirps.CHC_PRELIM_URL)

    def test_b_url_final_formatada_para_um_mes_conhecido(self):
        url = _chirps.CHC_PRELIM_URL.format(ano=2026, mes=11)
        self.assertEqual(
            url,
            'https://data.chc.ucsb.edu/products/CHIRPS/v2.0/prelim/'
            'global_monthly/tifs/chirps-v2.0.2026.11.tif')

    def test_c_mes_de_um_digito_fica_com_zero_a_esquerda(self):
        url = _chirps.CHC_PRELIM_URL.format(ano=2026, mes=1)
        self.assertIn('chirps-v2.0.2026.01.tif', url)


if __name__ == '__main__':
    unittest.main()
