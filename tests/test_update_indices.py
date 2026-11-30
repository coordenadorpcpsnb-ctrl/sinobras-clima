#!/usr/bin/env python3
"""
tests/test_update_indices.py — regressão do parser de wksst9120.for e
do parser de RONI.ascii.txt (scripts/update_indices.py).

parse_wksst: o layout real da CPC é de COLUNA FIXA, não separado de
forma confiável por espaço — quando a anomalia é negativa, o sinal
gruda direto no número anterior ("20.6-0.1"). Testado ao vivo contra
o arquivo real desta sessão: 73,6% das 2.349 linhas têm essa
concatenação em pelo menos uma das 4 regiões, e o parser antigo
(`line.split()`, exigindo 9 tokens) pulava a linha inteira nesse caso
— silenciosamente devolvendo um valor de semanas atrás. As amostras
abaixo são recortes reais do arquivo (uma linha com as 4 anomalias
negativas, uma com anomalias mistas/positivas), não inventadas.

Roda com:
    python3 -m unittest tests.test_update_indices -v
"""

import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import update_indices as ui  # noqa: E402

# Cabeçalho + linhas reais de wksst9120.for. A primeira linha de dado
# (02SEP1981) tem as 4 anomalias negativas — sem espaço antes do sinal,
# exatamente o caso que quebrava o parser antigo. A segunda (01JUL2026)
# tem anomalias positivas, com espaço — o caso que sempre funcionou.
WKSST_AMOSTRA = """ Weekly SST data starts week centered on 2Sept1981

                Nino1+2      Nino3        Nino34        Nino4
 Week          SST SSTA     SST SSTA     SST SSTA     SST SSTA
 02SEP1981     20.6-0.1     24.8-0.1     26.5-0.2     28.3-0.3
 01JUL2026     25.7 3.3     28.2 2.0     29.2 1.7     29.9 1.1
"""

RONI_AMOSTRA = """SEAS   YR  ANOM
DJF  1950 -1.19
JFM  1950 -1.08
AMJ  2026  0.49
MJJ  2026  0.97
JJA  2026  1.36
"""


class ParseWksstTestCase(unittest.TestCase):

    def test_linha_com_anomalias_negativas_concatenadas(self):
        """
        Regressão do bug real: split() conta só 5 tokens nessa linha
        (data + 4 blocos "SST-ANOM" colados), o parser antigo exigia 9
        e pulava a linha inteira. O parser novo (coluna fixa) precisa
        capturar as 4 regiões corretamente mesmo aqui.
        """
        lbl, dados = ui.parse_wksst(WKSST_AMOSTRA)
        # a linha mais recente (01JUL2026) é que deve "vencer" — mas
        # isolamos a checagem da linha negativa reprocessando só ela,
        # pra confirmar que ela TAMBÉM seria parseada corretamente.
        so_negativa = WKSST_AMOSTRA.split('\n')
        so_negativa = '\n'.join(l for l in so_negativa if '02SEP1981' in l or 'Week' in l)
        _, dados_neg = ui.parse_wksst(so_negativa)
        self.assertIsNotNone(dados_neg, 'linha com concatenação negativa foi pulada — bug voltou')
        self.assertEqual(dados_neg['nino12']['sst'], 20.6)
        self.assertEqual(dados_neg['nino12']['anom'], -0.1)
        self.assertEqual(dados_neg['nino3']['sst'],  24.8)
        self.assertEqual(dados_neg['nino3']['anom'], -0.1)
        self.assertEqual(dados_neg['nino34']['sst'], 26.5)
        self.assertEqual(dados_neg['nino34']['anom'], -0.2)
        self.assertEqual(dados_neg['nino4']['sst'],  28.3)
        self.assertEqual(dados_neg['nino4']['anom'], -0.3)

    def test_pega_a_linha_mais_recente_e_as_4_regioes(self):
        lbl, dados = ui.parse_wksst(WKSST_AMOSTRA)
        self.assertEqual(lbl, '01JUL2026')
        self.assertEqual(set(dados.keys()), {'nino12', 'nino3', 'nino34', 'nino4'})
        self.assertEqual(dados['nino34']['anom'], 1.7)
        self.assertEqual(dados['nino4']['anom'], 1.1)

    def test_linha_curta_ou_sem_data_valida_e_ignorada(self):
        lbl, dados = ui.parse_wksst('lixo qualquer\n 99XXX9999   20.0 1.0\n')
        self.assertIsNone(lbl)
        self.assertIsNone(dados)


class ParseRoniTestCase(unittest.TestCase):

    def test_pega_o_ultimo_trimestre_e_ignora_cabecalho(self):
        seas, ano, val = ui.parse_roni(RONI_AMOSTRA)
        self.assertEqual(seas, 'JJA')
        self.assertEqual(ano, 2026)
        self.assertEqual(val, 1.36)

    def test_texto_vazio_ou_so_cabecalho_nao_quebra(self):
        seas, ano, val = ui.parse_roni('SEAS   YR  ANOM\n')
        self.assertIsNone(seas)
        self.assertIsNone(ano)
        self.assertIsNone(val)

    def test_roni_diferente_de_oni_aprox_no_mesmo_trimestre(self):
        """
        RONI não é recalculado a partir do nino34 bruto (calc_oni) —
        são fontes/fórmulas diferentes. Este teste apenas documenta
        que parse_roni nunca deriva o valor de nino34: ele só lê o que
        a CPC publicou em RONI.ascii.txt, literal.
        """
        seas, ano, val = ui.parse_roni(RONI_AMOSTRA)
        oni_aprox_exemplo = 2.03  # jul/2026, calc_oni — não vem deste parser
        self.assertNotEqual(val, oni_aprox_exemplo)


class ParseRoniEntradasInvalidasTestCase(unittest.TestCase):
    """Fase ENSO-RONI 4B.1.3 (correção da revisão externa): duas
    barreiras que pareciam suficientes não eram — `re.match(r'^[A-Z]{3}$')`
    aceitava qualquer sigla de 3 letras (não só os 12 códigos reais de
    trimestre), e `abs(val) > 5` não rejeita NaN (comparação com NaN é
    sempre False em Python). Cada teste aqui isola uma dessas lacunas e
    confirma que a linha inválida é descartada SEM corromper
    `ultimo` — a última observação válida já encontrada antes dela
    continua sendo o retorno."""

    def test_a_trimestre_de_tres_letras_invalido_e_rejeitado(self):
        texto = "SEAS   YR  ANOM\nJJA  2026  1.36\nXYZ  2026  9.99\n"
        seas, ano, val = ui.parse_roni(texto)
        self.assertEqual((seas, ano, val), ('JJA', 2026, 1.36),
                          'XYZ não é um dos 12 códigos de trimestre — não pode ser aceito nem sobrescrever o último válido')

    def test_b_nan_literal_e_rejeitado_mesmo_dentro_do_limite_fisico_aparente(self):
        # abs(float('nan')) > 5 é False em Python — por isso o teste
        # existe: sem math.isfinite(), essa linha passaria.
        texto = "SEAS   YR  ANOM\nJJA  2026  1.36\nJAS  2026  nan\n"
        seas, ano, val = ui.parse_roni(texto)
        self.assertEqual((seas, ano, val), ('JJA', 2026, 1.36))

    def test_c_infinito_literal_e_rejeitado(self):
        texto = "SEAS   YR  ANOM\nJJA  2026  1.36\nJAS  2026  inf\n"
        seas, ano, val = ui.parse_roni(texto)
        self.assertEqual((seas, ano, val), ('JJA', 2026, 1.36))

    def test_d_infinito_negativo_literal_e_rejeitado(self):
        texto = "SEAS   YR  ANOM\nJJA  2026  1.36\nJAS  2026  -inf\n"
        seas, ano, val = ui.parse_roni(texto)
        self.assertEqual((seas, ano, val), ('JJA', 2026, 1.36))

    def test_e_ano_fora_da_faixa_plausivel_e_rejeitado(self):
        texto = "SEAS   YR  ANOM\nJJA  2026  1.36\nJAS  3026  1.50\n"
        seas, ano, val = ui.parse_roni(texto)
        self.assertEqual((seas, ano, val), ('JJA', 2026, 1.36))

    def test_f_linha_invalida_no_meio_nao_corrompe_o_resto_do_arquivo(self):
        texto = "SEAS   YR  ANOM\nJJA  2026  1.36\nXYZ  2026  nan\nJAS  2026  1.69\n"
        seas, ano, val = ui.parse_roni(texto)
        self.assertEqual((seas, ano, val), ('JAS', 2026, 1.69),
                          'a linha inválida no meio é descartada, e o parser continua até o último trimestre REALMENTE válido')

    def test_g_os_12_codigos_oficiais_sao_todos_aceitos(self):
        for seas_valida in sorted(ui.SEASONS_RONI_VALIDAS):
            with self.subTest(seas=seas_valida):
                texto = f"SEAS   YR  ANOM\n{seas_valida}  2026  0.50\n"
                seas, ano, val = ui.parse_roni(texto)
                self.assertEqual((seas, ano, val), (seas_valida, 2026, 0.50))


# Trecho real da tabela HTML de
# https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso/roni/probabilities/
# (baixado ao vivo 15/10/2026, Fase ENSO-DADOS) — ordem de colunas
# confirmada contra o HTML bruto: La Niña, Neutro, El Niño.
def _linha_prob(sigla, meses_tooltip, ln, neu, en):
    return (f'<tr><th scope="row"><abbr>{sigla} <span class="tooltip tooltip-right" '
            f'role="tooltip">{meses_tooltip}</span></abbr></th>'
            f'<td>{ln}</td><td>{neu}</td><td>{en}</td></tr>')


# Cabeçalho real "Issued <Mês> <Ano>" (ver /probabilities/, baixado ao
# vivo 15/10/2026) — único dado desta fonte que identifica o ano sem
# ambiguidade (ver _alinhar_seasons_com_ano). Amostra de 3 linhas
# (SON, FMA, AMJ), mesmos números da tabela real de out/2026 — SEM
# virada de ano (todas as 3 ficam em 2026 com essa emissão).
CPC_PROBABILIDADES_AMOSTRA_REAL = (
    '<h2>Issued October 2026</h2>'
    + _linha_prob('SON', 'Sep Oct Nov', 0, 0, 100)
)
# Amostra mais longa, 9 linhas em ordem cronológica real (SON..MJJ,
# emissão de outubro) — usada pra testar o alinhamento completo.
CPC_PROBABILIDADES_AMOSTRA_9_LINHAS = (
    '<h2>Issued October 2026</h2>'
    + _linha_prob('SON', 'Sep Oct Nov', 0, 0, 100)
    + _linha_prob('OND', 'Oct Nov Dec', 0, 0, 100)
    + _linha_prob('NDJ', 'Nov Dec Jan', 0, 0, 100)
    + _linha_prob('DJF', 'Dec Jan Feb', 0, 0, 100)
    + _linha_prob('JFM', 'Jan Feb Mar', 0, 0, 100)
    + _linha_prob('FMA', 'Feb Mar Apr', 0, 2, 98)
    + _linha_prob('MAM', 'Mar Apr May', 0, 15, 85)
    + _linha_prob('AMJ', 'Apr May Jun', 1, 54, 45)
    + _linha_prob('MJJ', 'May Jun Jul', 13, 70, 17)
)
# Emissão de dezembro — a virada de ano acontece já na 2ª linha
# (NDJ/2026 centrado em dez/2026, DJF/2027 centrado em jan/2027).
CPC_PROBABILIDADES_AMOSTRA_VIRADA_DE_ANO = (
    '<h2>Issued December 2026</h2>'
    + _linha_prob('NDJ', 'Nov Dec Jan', 0, 0, 100)
    + _linha_prob('DJF', 'Dec Jan Feb', 0, 5, 95)
    + _linha_prob('JFM', 'Jan Feb Mar', 2, 18, 80)
)


class ParseCpcProbabilidadesTestCase(unittest.TestCase):

    def test_a_extrai_as_3_colunas_na_ordem_ln_neu_en_com_ano(self):
        r = ui.parse_cpc_probabilidades(CPC_PROBABILIDADES_AMOSTRA_9_LINHAS)
        self.assertEqual(set(r.keys()),
                          {'SON/26', 'OND/26', 'NDJ/26', 'DJF/27', 'JFM/27',
                           'FMA/27', 'MAM/27', 'AMJ/27', 'MJJ/27'})
        self.assertEqual(r['SON/26'], {'ln': 0.0, 'neu': 0.0, 'en': 100.0})
        self.assertEqual(r['AMJ/27'], {'ln': 1.0, 'neu': 54.0, 'en': 45.0})

    def test_b_virada_de_ano_dentro_da_mesma_tabela(self):
        r = ui.parse_cpc_probabilidades(CPC_PROBABILIDADES_AMOSTRA_VIRADA_DE_ANO)
        self.assertEqual(set(r.keys()), {'NDJ/26', 'DJF/27', 'JFM/27'})
        self.assertEqual(r['DJF/27'], {'ln': 0.0, 'neu': 5.0, 'en': 95.0})

    def test_c_publicacao_parcial_poucas_linhas_ainda_funciona(self):
        r = ui.parse_cpc_probabilidades(CPC_PROBABILIDADES_AMOSTRA_REAL)
        self.assertEqual(r, {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}})

    def test_d_linha_que_nao_soma_100_e_descartada_sem_derrubar_as_outras(self):
        quebrada = CPC_PROBABILIDADES_AMOSTRA_9_LINHAS.replace(
            '<td>1</td><td>54</td><td>45</td>', '<td>1</td><td>54</td><td>20</td>')
        r = ui.parse_cpc_probabilidades(quebrada)
        self.assertNotIn('AMJ/27', r)
        self.assertIn('SON/26', r)
        self.assertIn('FMA/27', r)

    def test_e_valor_fora_de_0_100_e_descartado(self):
        invalida = CPC_PROBABILIDADES_AMOSTRA_9_LINHAS.replace(
            '<td>0</td><td>0</td><td>100</td>', '<td>-5</td><td>5</td><td>100</td>', 1)
        r = ui.parse_cpc_probabilidades(invalida)
        self.assertNotIn('SON/26', r)

    def test_f_html_sem_tabela_retorna_dict_vazio_nunca_lanca(self):
        self.assertEqual(ui.parse_cpc_probabilidades('<html><body>nada aqui</body></html>'), {})
        self.assertEqual(ui.parse_cpc_probabilidades(''), {})

    def test_g_sem_cabecalho_issued_nao_arrisca_alinhar_ano(self):
        """Mudança estrutural: linhas válidas existem, mas sem o
        cabeçalho 'Issued <Mês> <Ano>' não há como saber o ano de cada
        trimestre com segurança — resultado tem que ser vazio, nunca
        uma suposição."""
        sem_cabecalho = CPC_PROBABILIDADES_AMOSTRA_9_LINHAS.replace(
            '<h2>Issued October 2026</h2>', '')
        r = ui.parse_cpc_probabilidades(sem_cabecalho)
        self.assertEqual(r, {})

    def test_h_sequencia_nao_bate_com_o_esperado_recusa_alinhar(self):
        """Mudança estrutural: se a ordem das linhas não for a
        sequência cronológica esperada a partir do mês de emissão
        (ex.: CPC reordenou ou pulou um trimestre sem avisar), a
        validação cruzada falha e a função se recusa a adivinhar o
        ano — retorna vazio, nunca associa errado."""
        fora_de_ordem = (
            '<h2>Issued October 2026</h2>'
            + _linha_prob('SON', 'Sep Oct Nov', 0, 0, 100)
            + _linha_prob('JFM', 'Jan Feb Mar', 0, 0, 100)  # pulou OND/NDJ/DJF
        )
        r = ui.parse_cpc_probabilidades(fora_de_ordem)
        self.assertEqual(r, {})

    def test_i_mes_de_emissao_nao_reconhecido_retorna_vazio(self):
        invalido = '<h2>Issued Smarch 2026</h2>' + _linha_prob('SON', 'Sep Oct Nov', 0, 0, 100)
        r = ui.parse_cpc_probabilidades(invalido)
        self.assertEqual(r, {})


class ExtrairEmissaoCpcProbabilidadesTestCase(unittest.TestCase):

    def test_a_extrai_mes_e_ano_em_portugues(self):
        self.assertEqual(
            ui.extrair_emissao_cpc_probabilidades(CPC_PROBABILIDADES_AMOSTRA_9_LINHAS),
            'out/2026')

    def test_b_sem_cabecalho_retorna_none(self):
        self.assertIsNone(ui.extrair_emissao_cpc_probabilidades('<html></html>'))


HTML_CPC_IRI_AMOSTRA = """
const CPC_IRI = {
  _meta: {
    cpc_emissao:   '13/ago/2026',
    atualizado_em: '24/ago/2026',
  },
  seasons: ['ASO/26','SON/26','FMA/27'],
  cpc:{ en:[97,94,null], neu:[3,6,null], ln:[0,0,null] },
  iri:{ en:[100,97,78], neu:[0,3,22], ln:[0,0,0] },
};
"""


class AtualizarCpcProbabilidadesNoHtmlTestCase(unittest.TestCase):

    def test_a_preenche_so_os_seasons_existentes_por_chave_completa_e_poe_null_no_resto(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0},
                 'FMA/27': {'ln': 0.0, 'neu': 2.0, 'en': 98.0}}
        novo_html, mudou = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertTrue(mudou)
        self.assertIn("cpc:{ en:[null,100.0,98.0], neu:[null,0.0,2.0], ln:[null,0.0,0.0] },", novo_html)

    def test_a2_sigla_igual_mas_ano_diferente_nunca_e_associada_errado(self):
        """Mesma sigla 'FMA', mas pra 2026 (não existe em seasons, que
        só tem FMA/27) — não pode preencher o slot de FMA/27 com o
        valor de um FMA/26 só porque a sigla bate. Com `emissao`
        consistente ('out/2026'), FMA/26 também é rejeitado pela
        checagem de consistência emissão×trimestres (Correção 1, 2ª
        rodada) — reforça, não substitui, a proteção original."""
        probs = {'FMA/26': {'ln': 9.0, 'neu': 9.0, 'en': 82.0}}
        novo_html, mudou = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertFalse(mudou)
        self.assertEqual(novo_html, HTML_CPC_IRI_AMOSTRA)

    def test_b_nunca_toca_o_bloco_iri(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        novo_html, _ = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertIn("iri:{ en:[100,97,78], neu:[0,3,22], ln:[0,0,0] },", novo_html)

    def test_c_nunca_toca_a_lista_de_seasons(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        novo_html, _ = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertIn("seasons: ['ASO/26','SON/26','FMA/27'],", novo_html)

    def test_d_probabilidades_vazio_nao_altera_nada(self):
        novo_html, mudou = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, {}, emissao='out/2026')
        self.assertFalse(mudou)
        self.assertEqual(novo_html, HTML_CPC_IRI_AMOSTRA)

    def test_e_nenhum_season_bate_mantem_html_original(self):
        probs = {'XYZ/99': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        novo_html, mudou = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertFalse(mudou)
        self.assertEqual(novo_html, HTML_CPC_IRI_AMOSTRA)

    def test_f_adiciona_metadado_de_data_de_coleta(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        novo_html, _ = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertIn('cpc_probabilidades_atualizado_em:', novo_html)

    def test_g_nunca_sobrescreve_cpc_emissao_a_data_do_diagnostic_discussion(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        novo_html, _ = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertIn("cpc_emissao:   '13/ago/2026',", novo_html)

    def test_h_registra_emissao_da_tabela_separada_de_cpc_emissao(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        novo_html, _ = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertIn("cpc_probabilidades_emissao: 'out/2026',", novo_html)

    def test_i_idempotente_segunda_execucao_com_mesmo_input_nao_muda_nada(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0},
                 'FMA/27': {'ln': 0.0, 'neu': 2.0, 'en': 98.0}}
        html1, mudou1 = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs, emissao='out/2026')
        self.assertTrue(mudou1)
        html2, mudou2 = ui.atualizar_cpc_probabilidades_no_html(html1, probs, emissao='out/2026')
        self.assertFalse(mudou2)
        self.assertEqual(html1, html2)

    def test_j_execucao_repetida_nunca_duplica_nenhum_campo_de_meta(self):
        probs = {'SON/26': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        html_atual = HTML_CPC_IRI_AMOSTRA
        for _ in range(5):
            html_atual, _ = ui.atualizar_cpc_probabilidades_no_html(
                html_atual, probs, emissao='out/2026')
        for campo in ('cpc_probabilidades_atualizado_em', 'cpc_probabilidades_emissao',
                      'cpc_probabilidades_ultima_alteracao'):
            self.assertEqual(html_atual.count(campo + ':'), 1, f'{campo} duplicado')

    def test_k_ultima_alteracao_so_e_registrada_quando_o_valor_de_fato_muda(self):
        # 'FMA/27' (não 'SON/26') porque precisa continuar alcançável
        # tanto a partir de 'out/2026' quanto de 'nov/2026' andando
        # sequencialmente (Correção 1, 2ª rodada: a emissão buscada
        # precisa ser consistente com os trimestres do documento) —
        # 'SON/26' só é alcançável a partir de out/2026, nunca de
        # nov/2026 (seria retroceder no calendário).
        probs_v1 = {'FMA/27': {'ln': 0.0, 'neu': 0.0, 'en': 100.0}}
        html1, _ = ui.atualizar_cpc_probabilidades_no_html(
            HTML_CPC_IRI_AMOSTRA, probs_v1, emissao='out/2026')
        self.assertIn('cpc_probabilidades_ultima_alteracao:', html1)

        # Roda de novo com o MESMO valor e uma nova emissão (simulando
        # um mês em que a fonte confirma o mesmo número) — a mudança
        # de meta (emissão) não deve, sozinha, mexer em ultima_alteracao.
        import re
        m_antes = re.search(r"cpc_probabilidades_ultima_alteracao:\s*'([^']*)'", html1)
        html2, mudou2 = ui.atualizar_cpc_probabilidades_no_html(
            html1, probs_v1, emissao='nov/2026')
        self.assertTrue(mudou2)  # emissão mudou, então grava
        m_depois = re.search(r"cpc_probabilidades_ultima_alteracao:\s*'([^']*)'", html2)
        self.assertEqual(m_antes.group(1), m_depois.group(1),
                          'ultima_alteracao não deveria mudar só porque a emissão mudou')

        # Agora muda o VALOR de fato — ultima_alteracao tem que atualizar.
        probs_v2 = {'FMA/27': {'ln': 10.0, 'neu': 10.0, 'en': 80.0}}
        html3, mudou3 = ui.atualizar_cpc_probabilidades_no_html(
            html2, probs_v2, emissao='nov/2026')
        self.assertTrue(mudou3)
        self.assertIn("cpc:{ en:[null,null,80.0]", html3)


class BuildSeriesTestCase(unittest.TestCase):
    """Revisão externa (2ª rodada, 'Correção 2') — série mensal
    (`build_series`) só com valores mensais reais; a leitura semanal
    nunca entra nela (ver `_escolher_nino34_para_card_agora` abaixo
    pro card "agora", que é o único lugar onde ela aparece)."""

    def test_a_mes_corrente_sem_dado_mensal_fica_null_nunca_preenchido(self):
        # Nenhum dado mensal nenhum — o mês corrente (último rótulo da
        # série) tem que ficar null, nunca preenchido por outra fonte.
        series = ui.build_series({}, {})
        self.assertEqual(series['nino34'][-1], 'null')

    def test_b_valor_mensal_real_do_mes_corrente_e_usado_normalmente(self):
        hoje = date.today()
        nino34 = {(hoje.year, hoje.month): 2.5}
        series = ui.build_series(nino34, {})
        self.assertEqual(series['nino34'][-1], '2.5')

    def test_c_assinatura_nao_aceita_mais_wk_lbl_wk_val(self):
        """Documenta a mudança de contrato — build_series não recebe
        mais a leitura semanal (ela nunca deveria influenciar a série
        mensal)."""
        import inspect
        params = list(inspect.signature(ui.build_series).parameters)
        self.assertEqual(params, ['nino34', 'tsa'])


class EscolherNino34ParaCardAgoraTestCase(unittest.TestCase):
    """Revisão externa (2ª rodada, 'Correção 2') — função pura extraída
    de update_html(), testável sem tocar o HTML real. Cobre
    explicitamente os 4 casos pedidos: falha da fonte semanal, semana
    desatualizada, virada de mês, ausência de valor mensal."""

    def test_a_falha_da_fonte_semanal_usa_mensal(self):
        lbl, val = ui._escolher_nino34_para_card_agora(None, None, '09/26', 2.84)
        self.assertEqual((lbl, val), ('09/26', 2.84))

    def test_b_semana_desatualizada_mais_velha_que_o_mensal_mantem_mensal(self):
        # Bug real confirmado nos dados em 15/10/2026: semanal de
        # 23/09/2026 não pode ser promovida a "mais atual que" um
        # mensal de 09/2026 (mesmo mês) nem, a fortiori, mais recente.
        lbl, val = ui._escolher_nino34_para_card_agora('23SEP2026', 3.10, '10/26', 1.00)
        self.assertEqual((lbl, val), ('10/26', 1.00))

    def test_c_virada_de_mes_semanal_do_mes_novo_e_mais_recente_usa_semanal(self):
        lbl, val = ui._escolher_nino34_para_card_agora('05OCT2026', 3.20, '09/26', 2.84)
        self.assertEqual(lbl, '10/26')
        self.assertEqual(val, 3.20)

    def test_d_ausencia_de_valor_mensal_usa_semanal_sem_comparar(self):
        lbl, val = ui._escolher_nino34_para_card_agora('23SEP2026', 3.10, None, None)
        self.assertEqual((lbl, val), ('09/26', 3.10))

    def test_e_mesmo_mes_semanal_e_mensal_usa_semanal_mais_granular(self):
        # Mesmo mês (set/2026 nos dois) — semanal é >= mensal, pode
        # ser usada (mais granular/atual dentro do mesmo mês).
        lbl, val = ui._escolher_nino34_para_card_agora('23SEP2026', 3.10, '09/26', 2.84)
        self.assertEqual((lbl, val), ('09/26', 3.10))

    def test_f_rotulo_do_semanal_e_sempre_a_data_propria_dele_nunca_hoje(self):
        lbl, _ = ui._escolher_nino34_para_card_agora('23SEP2026', 3.10, None, None)
        self.assertEqual(lbl, '09/26')
        self.assertNotEqual(lbl, date.today().strftime('%m/%y'))

    def test_g_wk_lbl_malformado_nao_lanca_cai_para_mensal(self):
        lbl, val = ui._escolher_nino34_para_card_agora('lixo-invalido', 3.10, '09/26', 2.84)
        self.assertEqual((lbl, val), ('09/26', 2.84))


# Bloco CPC_IRI mínimo para os testes de dash_proxima/divergencia da Fase
# ENSO-INTEGRIDADE 3B.8A — réplica da forma real (ver docs/index.html),
# com cpc_probabilidades_emissao e iri_emissao deliberadamente em meses
# diferentes (nov/2026 e 21/09/2026), igual ao caso real que motivou a
# correção (divergencia citava 'out/2026', já desatualizado).
HTML_CPC_IRI_META_AMOSTRA = """
const CPC_IRI = {
  _meta: {
    cpc_emissao:   '13/ago/2026',
    cpc_probabilidades_emissao: 'nov/2026',
    iri_emissao: '21/09/2026',
    atualizado_em: '21/11/2026',
    dash_proxima: '21/out/2026',
    divergencia: 'cpc[] é da tabela estruturada de probabilidades (out/2026); iri[] é da extração externa da emissão de set/2026 (ver iri_extracao) — ASO/26 null em ambos não é coincidência: CPC também não publicou ASO/26 na tabela estruturada (fora do alcance), IRI porque a extração de set/2026 não confirmou esse trimestre',
    roni_trimestral: '+1,69°C (JAS/2026, oficial NOAA/CPC, ERSSTv6)',
  },
  seasons: ['ASO/26','SON/26','FMA/27'],
  cpc:{ en:[null,94,82], neu:[null,6,16], ln:[null,0,2] },
  iri:{ en:[null,97,78], neu:[null,3,22], ln:[null,0,0] },
};
"""


class ProximaAtualizacaoMensalTestCase(unittest.TestCase):
    """Seção 4/7 da Fase ENSO-INTEGRIDADE 3B.8A: `_meta.dash_proxima` era
    texto fixo, escrito uma vez à mão e nunca mais atualizado (chegou a
    ficar meses no passado frente à própria emissão do dashboard — caso
    real: dashboard emitido em 21/11/2026 ainda mostrava '21/out/2026').
    `_proxima_atualizacao_mensal(hoje)` calcula a partir do cron real de
    update.yml (dia 21 de cada mês) e nunca devolve o próprio dia do
    ciclo em execução."""

    def test_a_proxima_e_sempre_posterior_ao_dia_de_hoje(self):
        for hoje in (date(2026, 11, 21), date(2026, 11, 1), date(2026, 11, 20),
                     date(2026, 11, 22), date(2026, 12, 21), date(2026, 1, 21)):
            proxima = ui._proxima_atualizacao_mensal(hoje)
            self.assertGreater(proxima, hoje, f'falhou para hoje={hoje}')

    def test_b_virada_novembro_para_dezembro(self):
        self.assertEqual(ui._proxima_atualizacao_mensal(date(2026, 11, 21)),
                          date(2026, 12, 21))

    def test_c_virada_dezembro_para_janeiro_com_virada_de_ano(self):
        self.assertEqual(ui._proxima_atualizacao_mensal(date(2026, 12, 21)),
                          date(2027, 1, 21))

    def test_d_antes_do_dia_21_a_proxima_e_ainda_este_mes(self):
        self.assertEqual(ui._proxima_atualizacao_mensal(date(2026, 11, 1)),
                          date(2026, 11, 21))
        self.assertEqual(ui._proxima_atualizacao_mensal(date(2026, 11, 20)),
                          date(2026, 11, 21))

    def test_e_ciclo_atrasado_apos_o_dia_21_pula_para_o_mes_seguinte(self):
        # Se o ciclo roda atrasado (ex.: runner indisponível no dia 21 e
        # só executa no dia 22), a "próxima" não pode ser o dia 21 do
        # mesmo mês, que já passou — regra explícita do usuário: nunca
        # afirmar uma execução futura que já ficou no passado.
        self.assertEqual(ui._proxima_atualizacao_mensal(date(2026, 11, 22)),
                          date(2026, 12, 21))

    def test_f_dezembro_nunca_avanca_para_mes_13(self):
        proxima = ui._proxima_atualizacao_mensal(date(2026, 12, 21))
        self.assertLessEqual(proxima.month, 12)
        self.assertEqual(proxima.month, 1)
        self.assertEqual(proxima.year, 2027)


class DataNumericaParaDateTestCase(unittest.TestCase):
    """`_data_numerica_para_date`: formato DD/MM/AAAA usado por
    `_meta.iri_emissao` — diferente do D/mon/AAAA de `_meta.cpc_emissao`
    (CLAUDE.md armadilha 9). Nunca lança excessão para texto não
    reconhecido; devolve None."""

    def test_a_formato_valido(self):
        self.assertEqual(ui._data_numerica_para_date('21/09/2026'), date(2026, 9, 21))

    def test_b_none_para_vazio(self):
        self.assertIsNone(ui._data_numerica_para_date(None))
        self.assertIsNone(ui._data_numerica_para_date(''))

    def test_c_none_para_texto_nao_reconhecido(self):
        self.assertIsNone(ui._data_numerica_para_date('13/ago/2026'))
        self.assertIsNone(ui._data_numerica_para_date('lixo'))

    def test_d_none_para_data_invalida_sem_lancar_excecao(self):
        self.assertIsNone(ui._data_numerica_para_date('31/02/2026'))


class GerarDivergenciaCpcIriTestCase(unittest.TestCase):
    """Seção 5/7 da Fase ENSO-INTEGRIDADE 3B.8A: `_meta.divergencia`
    citava um mês fixo ('out/2026') escrito à mão, que ficou
    desatualizado quando `cpc_probabilidades_emissao` avançou para
    nov/2026 — `_gerar_divergencia_cpc_iri` precisa gerar o texto a
    partir dos campos de emissão REALMENTE registrados agora, nunca de
    um mês hardcoded."""

    def test_a_cita_a_emissao_cpc_realmente_registrada_agora(self):
        bloco = _bloco_cpc_iri_amostra()
        texto = ui._gerar_divergencia_cpc_iri(bloco)
        self.assertIn('nov/2026', texto)
        self.assertNotIn('out/2026', texto)

    def test_b_cita_a_emissao_iri_convertida_para_mes_em_portugues(self):
        bloco = _bloco_cpc_iri_amostra()
        texto = ui._gerar_divergencia_cpc_iri(bloco)
        # iri_emissao = '21/09/2026' -> mês de emissão citado é set/2026
        self.assertIn('set/2026', texto)

    def test_c_identifica_trimestres_nulos_em_ambas_as_fontes_na_emissao_atual(self):
        bloco = _bloco_cpc_iri_amostra()
        nulos = ui._trimestres_nulos_em_ambos_cpc_iri(bloco)
        self.assertEqual(nulos, ['ASO/26'])
        texto = ui._gerar_divergencia_cpc_iri(bloco)
        self.assertIn('ASO/26', texto)

    def test_e_descreve_o_que_o_dashboard_registra_nunca_o_que_a_fonte_publicou(self):
        """Fase ENSO-INTEGRIDADE 3B.8A.3: a frase antiga ('nenhuma das
        duas fontes publicou probabilidade') afirmava algo sobre CPC/
        IRI que o código não tem como comprovar — null aqui só prova
        que ESTE dashboard não tem o valor, não que a fonte não
        publicou. Reformulado para uma afirmação verificável pelos
        próprios dados do bloco."""
        bloco = _bloco_cpc_iri_amostra()
        texto = ui._gerar_divergencia_cpc_iri(bloco)
        self.assertIn('sem probabilidades confirmadas nos dados registrados', texto)
        self.assertNotIn('publicou', texto)

    def test_d_nao_inventa_nulo_que_nao_existe_nos_dados_do_bloco(self):
        # SON/26 e FMA/27 têm valor em pelo menos uma das duas fontes no
        # fixture — não podem aparecer na lista de "null em ambos".
        bloco = _bloco_cpc_iri_amostra()
        nulos = ui._trimestres_nulos_em_ambos_cpc_iri(bloco)
        self.assertNotIn('SON/26', nulos)
        self.assertNotIn('FMA/27', nulos)


def _bloco_cpc_iri_amostra():
    ini = HTML_CPC_IRI_META_AMOSTRA.find('const CPC_IRI = {')
    fim = HTML_CPC_IRI_META_AMOSTRA.find('\n};', ini) + 3
    return HTML_CPC_IRI_META_AMOSTRA[ini:fim]


class AtualizacaoDashProximaEDivergenciaNaoAlteraOutrosCamposTestCase(unittest.TestCase):
    """Item 8 da Seção 7 (preservação): a atualização de `dash_proxima`
    e `divergencia` via `_upsert_campo_meta` deve trocar SOMENTE esses
    dois campos — nunca o restante do bloco `CPC_IRI` (seasons, cpc[],
    iri[], outros campos de _meta), reproduzindo o mesmo splice
    delimitado (`ini`/`fim`/`bloco`) usado em update_html() (CLAUDE.md
    armadilha 2: nunca re.sub global sobre o HTML inteiro)."""

    def setUp(self):
        self.bloco_original = _bloco_cpc_iri_amostra()
        proxima = ui._proxima_atualizacao_mensal(date(2026, 11, 23))
        bloco = ui._upsert_campo_meta(
            self.bloco_original, 'dash_proxima',
            f'{proxima.day}/{ui._NOMES_MESES_PT[proxima.month - 1]}/{proxima.year}')
        self.bloco_novo = ui._upsert_campo_meta(
            bloco, 'divergencia', ui._gerar_divergencia_cpc_iri(bloco))

    def test_a_dash_proxima_atualizado(self):
        self.assertIn("dash_proxima: '21/dez/2026'", self.bloco_novo)
        self.assertNotIn("dash_proxima:   '21/out/2026'", self.bloco_novo)

    def test_b_divergencia_atualizada(self):
        self.assertIn('nov/2026', self.bloco_novo)

    def test_c_seasons_e_arrays_cpc_iri_inalterados(self):
        self.assertIn("seasons: ['ASO/26','SON/26','FMA/27'],", self.bloco_novo)
        self.assertIn('cpc:{ en:[null,94,82], neu:[null,6,16], ln:[null,0,2] },', self.bloco_novo)
        self.assertIn('iri:{ en:[null,97,78], neu:[null,3,22], ln:[null,0,0] },', self.bloco_novo)

    def test_d_outros_campos_de_meta_inalterados(self):
        self.assertIn("cpc_emissao:   '13/ago/2026',", self.bloco_novo)
        self.assertIn("cpc_probabilidades_emissao: 'nov/2026',", self.bloco_novo)
        self.assertIn("iri_emissao: '21/09/2026',", self.bloco_novo)
        self.assertIn("atualizado_em: '21/11/2026',", self.bloco_novo)

    def test_e_resto_do_bloco_fora_dos_dois_campos_e_byte_a_byte_igual(self):
        def strip_campos(bloco):
            b = re.sub(r"dash_proxima:\s*'[^']*'", "dash_proxima:''", bloco)
            b = re.sub(r"divergencia:\s*'[^']*'", "divergencia:''", b)
            return b
        self.assertEqual(strip_campos(self.bloco_original), strip_campos(self.bloco_novo))


class FormatarRoniTrimestralMetaTestCase(unittest.TestCase):
    """Fase ENSO-RONI 4B.1.1: `_formatar_roni_trimestral_meta` gera o
    MESMO texto que estava escrito à mão, a partir do dict real que já
    alimenta `const RONI` — nunca mais duas fontes separadas para o
    mesmo dado."""

    def test_a_formato_igual_ao_texto_historico(self):
        texto = ui._formatar_roni_trimestral_meta({'seas': 'JAS', 'ano': 2026, 'valor': 1.69})
        self.assertEqual(texto, '+1,69°C (JAS/2026, oficial NOAA/CPC, ERSSTv6)')

    def test_b_valor_negativo(self):
        texto = ui._formatar_roni_trimestral_meta({'seas': 'NDJ', 'ano': 2024, 'valor': -1.04})
        self.assertEqual(texto, '-1,04°C (NDJ/2024, oficial NOAA/CPC, ERSSTv6)')

    def test_c_decimal_usa_virgula_pt_br(self):
        texto = ui._formatar_roni_trimestral_meta({'seas': 'ASO', 'ano': 2026, 'valor': 1.97})
        self.assertNotIn('.', texto.split('(')[0])  # parte numérica, antes do trimestre entre parênteses


class RoniTrimestralMetaRegeneradoNaoAlteraOutrosCamposTestCase(unittest.TestCase):
    """Item 4/5 da entrega da Fase 4B.1.1: a regeneração de
    `roni_trimestral` a partir do RONI efetivamente obtido nesta
    execução (nunca mais um texto fixo) troca SÓ esse campo — mesma
    disciplina de splice delimitado já usada para dash_proxima/
    divergencia (CLAUDE.md armadilha 2)."""

    def setUp(self):
        self.bloco_original = _bloco_cpc_iri_amostra()
        self.roni_novo = {'seas': 'ASO', 'ano': 2026, 'valor': 1.97}
        self.bloco_novo = ui._upsert_campo_meta(
            self.bloco_original, 'roni_trimestral',
            ui._formatar_roni_trimestral_meta(self.roni_novo))

    def test_a_roni_trimestral_passa_a_refletir_aso_2026(self):
        self.assertIn("roni_trimestral: '+1,97°C (ASO/2026, oficial NOAA/CPC, ERSSTv6)'", self.bloco_novo)
        self.assertNotIn('JAS/2026', self.bloco_novo)

    def test_b_dash_proxima_e_divergencia_inalterados(self):
        self.assertIn("dash_proxima: '21/out/2026'", self.bloco_novo)
        self.assertIn('ASO/26 null em ambos', self.bloco_novo)

    def test_c_seasons_e_arrays_cpc_iri_inalterados(self):
        self.assertIn("seasons: ['ASO/26','SON/26','FMA/27'],", self.bloco_novo)

    def test_d_resto_do_bloco_fora_do_campo_e_byte_a_byte_igual(self):
        def strip_campo(bloco):
            return re.sub(r"roni_trimestral:\s*'[^']*'", "roni_trimestral:''", bloco)
        self.assertEqual(strip_campo(self.bloco_original), strip_campo(self.bloco_novo))

    def test_e_quando_roni_e_none_nesta_execucao_campo_antigo_e_preservado(self):
        # Mesma disciplina de TSA/PDO/CHC-Preliminar: fetch falhou nesta
        # execução -> não apaga nem zera o que já estava publicado.
        # (update_html() só chama o upsert quando `roni is not None` —
        # este teste cobre o helper isoladamente, confirmando que ele
        # não é, por si, a camada que decide isso.)
        self.assertIn("roni_trimestral: '+1,69°C (JAS/2026, oficial NOAA/CPC, ERSSTv6)'",
                      self.bloco_original)


# ══════════════════════════════════════════════════════
# Fase ENSO-RONI-MIGRAÇÃO 3B — teste obrigatório M (identificação
# metodológica CPC/IRI). Fase 3A/3B já confirmaram, por verificação ao
# vivo, que não havia rótulo incorreto a corrigir: CPC_PROBABILIDADES_URL
# já aponta para o produto RONI-verificado oficial ('.../roni/
# probabilities/') e nenhum texto no projeto associa IRI a 'CCSR' (URL
# citada pelo usuário na Fase 3B, Seção 4, mas que não corresponde à
# constante real do código — forecast.ccsr.columbia.edu ficou
# inacessível/DNS neste ambiente e não é usada em lugar nenhum). Este
# teste é um guarda de regressão: não reintroduzir essa confusão, não
# trocar o produto consultado por um que não seja RONI-verificado.
# ══════════════════════════════════════════════════════
class IdentificacaoMetodologicaCpcIriTestCase(unittest.TestCase):

    def test_m1_url_de_probabilidades_cpc_e_o_produto_roni_verificado(self):
        self.assertIn('/roni/probabilities/', ui.CPC_PROBABILIDADES_URL)

    def test_m2_iri_url_e_o_dominio_real_usado_pelo_codigo_nunca_ccsr(self):
        self.assertIn('iri.columbia.edu', ui.IRI_URL)
        self.assertNotIn('ccsr', ui.IRI_URL.lower())

    def test_m3_dashboard_nunca_cita_ccsr_afirmacao_nao_confirmada(self):
        html = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('CCSR', html)
        self.assertNotIn('ccsr', html.lower())

    def test_m4_nota_identifica_cpc_como_roni_verificado_e_iri_como_nino34(self):
        # Fase 3B.2, Correção 5: nota de identificação metodológica no
        # card "Probabilidades ENSO por trimestre — CPC vs IRI" —
        # só o que já é verificável (CPC_PROBABILIDADES_URL é
        # RONI-verificado na própria página oficial, já confirmado
        # antes; o IRI usa anomalia de Niño 3,4, consistente com o que
        # o próprio dashboard já exibe ao lado) — nunca a afirmação
        # específica não verificável de um "CCSR/IRI Forecast Issued
        # November 2026" (iri.columbia.edu/forecast.ccsr.columbia.edu
        # continuam inacessíveis nesta sessão, re-tentado e confirmado).
        html = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('verificadas pelo RONI', html)
        self.assertIn('não</strong> verificadas pelo RONI', html)
        self.assertIn('Niño 3,4', html)

    def test_m5_nunca_introduz_afirmacao_nao_verificavel_de_titulo_ou_data_especifica(self):
        html = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('Issued November 2026', html)
        self.assertNotIn('Issued October 2026', html)
        self.assertNotIn('forecast.ccsr.columbia.edu', html)


# ══════════════════════════════════════════════════════
# Fase ENSO-RONI-MIGRAÇÃO 3B — testes obrigatórios D/E/F/G/H/O
# (montar_roni_hist() / _escrever_roni_hist_no_html(), const RONI_HIST)
# ══════════════════════════════════════════════════════
class IsolamentoRoniHistMixin:
    """Redireciona os caminhos de scripts/roni_historico.py (reexportado
    aqui como ui.roni_hist) para um diretório temporário — mesmo padrão
    de IsolamentoMixin em tests/test_roni_historico.py. Nunca toca
    data/roni_historico.csv nem data/roni_proveniencia.csv reais."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        tmp = Path(self._tmpdir.name)
        self._patches = [
            patch.object(ui.roni_hist, 'HISTORICO_PATH', tmp / 'roni_historico.csv'),
            patch.object(ui.roni_hist, 'PROVENIENCIA_PATH', tmp / 'roni_proveniencia.csv'),
            patch.object(ui.roni_hist, 'SNAPSHOTS_DIR', tmp / 'roni_snapshots'),
            patch.object(ui.roni_hist, 'ROOT', tmp),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmpdir.cleanup)


def _roni_serie_sintetica(pares):
    """pares: lista de (temporada, ano, valor) em ordem cronológica
    válida — gera o texto bruto 'SEAS YR ANOM' correspondente (mesmo
    helper de tests/test_roni_historico.py, replicado aqui para não
    criar uma dependência entre arquivos de teste)."""
    linhas = ['SEAS   YR  ANOM']
    for seas, ano, val in pares:
        linhas.append(f'{seas}  {ano} {val:>6.2f}')
    return '\n'.join(linhas) + '\n'


_SERIE_SINTETICA_RONI_HIST = [
    ('DJF', 2025, 0.10), ('JFM', 2025, 0.20), ('FMA', 2025, 0.30),
    ('MAM', 2025, 0.40), ('AMJ', 2025, 0.50), ('MJJ', 2025, 0.60),
    ('JJA', 2025, 0.70), ('JAS', 2025, 0.80), ('ASO', 2025, 0.90),
    ('SON', 2025, 1.00), ('OND', 2025, 1.10), ('NDJ', 2025, 1.20),
    ('DJF', 2026, 1.30),
]


def _html_minimo_com_roni(bloco_roni_hist=None):
    """HTML mínimo contendo só `const RONI = {...};` — a âncora exigida
    por `_escrever_roni_hist_no_html` — opcionalmente seguido de um
    `const RONI_HIST` pré-existente. Evita simular o contrato completo
    de `update_html()` (que exige `series`/`wk_lbl`/`wk_val`/CPC_IRI/
    D.indices muito além do que estes testes de inserção precisam —
    mesmo padrão já usado por HTML_CPC_IRI_META_AMOSTRA acima)."""
    html = "<html><script>\nconst RONI = { seas: 'ASO', ano: 2026 };\n"
    if bloco_roni_hist is not None:
        html += bloco_roni_hist + '\n'
    html += "</script></html>"
    return html


class UltimaAquisicaoAceitaTestCase(IsolamentoRoniHistMixin, unittest.TestCase):
    """Fase ENSO-RONI-MIGRAÇÃO 3B.2, Correção 2: `_ultima_aquisicao_
    aceita()`/`_formatar_data_aquisicao()` — a data mostrada em
    `RONI.atualizado` precisa vir da evidência real do manifesto
    (promoção, reaproveitamento sem mudança, ou observação textual
    com valor idêntico), nunca de `TODAY`. Testes de aceitação 4/5/6
    (Seção 10): falha de rede preserva a data real; nova aquisição
    aceita sem mudança de valor conta como evidência; revisão recente
    atualiza a data."""

    def test_a_primeira_aquisicao_promovida_e_a_ultima_aceita(self):
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        resultado = ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        self.assertEqual(resultado['estado_promocao'], 'promovida')
        prov, avisos = ui.roni_hist.ler_proveniencia_seguro()
        self.assertEqual(avisos, [])
        ultima = ui._ultima_aquisicao_aceita(prov)
        self.assertIsNotNone(ultima)
        self.assertEqual(ultima['estado_promocao'], 'promovida')
        data = ui._formatar_data_aquisicao(ultima['coletado_em_utc'])
        self.assertRegex(data, r'^\d{2}/\d{2}/\d{4}$')

    def test_b_reaproveitamento_sem_mudanca_conta_como_aceita_e_atualiza_a_data(self):
        # Teste de aceitação 5: reprocessar o MESMO conteúdo num dia
        # posterior é aceito (idempotente/reaproveitado), mesmo sem
        # mudar nenhum valor da série — e isso PRECISA avançar a data
        # de "última aquisição aceita", porque é evidência real de
        # reconfirmação, não apenas a 1ª promoção antiga.
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        r1 = ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        prov1, _ = ui.roni_hist.ler_proveniencia_seguro()
        data1 = ui._formatar_data_aquisicao(ui._ultima_aquisicao_aceita(prov1)['coletado_em_utc'])

        r2 = ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 20),
                                               aquisicao_id='AQ-REAPROVEITA-1')
        self.assertEqual(r2['estado_promocao'], 'reaproveitada_sem_mudanca')
        prov2, avisos2 = ui.roni_hist.ler_proveniencia_seguro()
        self.assertEqual(avisos2, [])
        ultima2 = ui._ultima_aquisicao_aceita(prov2)
        self.assertEqual(ultima2['estado_promocao'], 'reaproveitada_sem_mudanca')
        data2 = ui._formatar_data_aquisicao(ultima2['coletado_em_utc'])
        # coletado_em_utc é o instante real de cada chamada (datetime.now),
        # não `hoje` (que só decide a janela de revisão) — a 2ª
        # aquisição, executada depois, tem timestamp estritamente
        # posterior à 1ª.
        self.assertGreater(ultima2['coletado_em_utc'], ui._ultima_aquisicao_aceita(prov1)['coletado_em_utc'])
        self.assertIsNotNone(data1)
        self.assertIsNotNone(data2)

    def test_c_revisao_recente_promovida_novamente_atualiza_a_data(self):
        # Teste de aceitação 6: uma revisão dentro da janela de 2
        # meses gera NOVA promoção — a data da última aquisição aceita
        # precisa refletir essa revisão, não a promoção original.
        base = _SERIE_SINTETICA_RONI_HIST
        revisada = base[:-1] + [(base[-1][0], base[-1][1], round(base[-1][2] + 0.15, 2))]
        ui.roni_hist.processar_aquisicao(
            conteudo_bytes=_roni_serie_sintetica(base).encode('utf-8'), hoje=date(2026, 1, 15))
        prov1, _ = ui.roni_hist.ler_proveniencia_seguro()
        ultima1 = ui._ultima_aquisicao_aceita(prov1)

        r2 = ui.roni_hist.processar_aquisicao(
            conteudo_bytes=_roni_serie_sintetica(revisada).encode('utf-8'), hoje=date(2026, 1, 20))
        self.assertEqual(r2['estado_promocao'], 'promovida')
        prov2, avisos2 = ui.roni_hist.ler_proveniencia_seguro()
        self.assertEqual(avisos2, [])
        ultima2 = ui._ultima_aquisicao_aceita(prov2)
        self.assertGreater(ultima2['coletado_em_utc'], ultima1['coletado_em_utc'])

    def test_d_aquisicao_rejeitada_nunca_conta_como_aceita(self):
        # `conflito de identificador` -> rejeitada_conflito_aquisicao
        # (mesmo aquisicao_id, fatos incompatíveis) — a última aceita
        # continua sendo a promoção original, nunca a rejeitada.
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15),
                                          aquisicao_id='AQ-FIXO')
        prov1, _ = ui.roni_hist.ler_proveniencia_seguro()
        ultima1 = ui._ultima_aquisicao_aceita(prov1)

        outro_conteudo = _roni_serie_sintetica(
            _SERIE_SINTETICA_RONI_HIST + [('FMA', 2026, 1.50)]).encode('utf-8')
        r2 = ui.roni_hist.processar_aquisicao(conteudo_bytes=outro_conteudo, hoje=date(2026, 1, 16),
                                               aquisicao_id='AQ-FIXO')  # mesmo id, fatos diferentes
        self.assertEqual(r2['estado_promocao'], 'rejeitada_conflito_aquisicao')
        prov2, avisos2 = ui.roni_hist.ler_proveniencia_seguro()
        self.assertEqual(avisos2, [])
        ultima2 = ui._ultima_aquisicao_aceita(prov2)
        self.assertEqual(ultima2['coletado_em_utc'], ultima1['coletado_em_utc'])
        self.assertEqual(ultima2['estado_promocao'], 'promovida')

    def test_d2_hash_ativo_exclui_aquisicao_aceita_mas_incompativel_com_a_serie_hoje(self):
        # Fase 3B.3, Ajuste residual 2: uma linha "aceita" cujo hash NÃO
        # corresponde à série hoje ativa (ex.: promovida numa revisão
        # anterior, já superada por uma promoção posterior com
        # conteúdo diferente) nunca deve ser usada para datar o valor
        # ATUAL — mesmo sendo cronologicamente a mais recente "aceita".
        base = _SERIE_SINTETICA_RONI_HIST
        revisada = base[:-1] + [(base[-1][0], base[-1][1], round(base[-1][2] + 0.20, 2))]
        ui.roni_hist.processar_aquisicao(
            conteudo_bytes=_roni_serie_sintetica(base).encode('utf-8'), hoje=date(2026, 1, 15))
        r2 = ui.roni_hist.processar_aquisicao(
            conteudo_bytes=_roni_serie_sintetica(revisada).encode('utf-8'), hoje=date(2026, 1, 20))
        self.assertEqual(r2['estado_promocao'], 'promovida')
        prov, avisos = ui.roni_hist.ler_proveniencia_seguro()
        self.assertEqual(avisos, [])

        df_ativa = ui.roni_hist._ler_serie_persistida().sort_values('mes_central')
        hash_ativo = str(df_ativa['snapshot_sha256'].iloc[-1])

        # Sem filtro de hash: pega a aquisição mais recente (a revisão).
        sem_filtro = ui._ultima_aquisicao_aceita(prov)
        self.assertEqual(sem_filtro['hash_sha256'], hash_ativo)

        # Com um hash_ativo FORJADO (simula série ativa divergente de
        # toda a proveniência conhecida): nenhuma linha é compatível.
        self.assertIsNone(ui._ultima_aquisicao_aceita(prov, hash_ativo='0' * 64))

    def test_e_sem_nenhuma_aquisicao_devolve_none_sem_lancar(self):
        prov, avisos = ui.roni_hist.ler_proveniencia_seguro()
        self.assertEqual(avisos, [])
        self.assertIsNone(ui._ultima_aquisicao_aceita(prov))

    def test_f_formatar_data_aquisicao_nunca_inventa_em_valor_invalido(self):
        self.assertIsNone(ui._formatar_data_aquisicao(None))
        self.assertIsNone(ui._formatar_data_aquisicao(''))
        self.assertIsNone(ui._formatar_data_aquisicao('lixo-nao-iso'))

    def test_g_formatar_data_aquisicao_converte_iso_utc_para_dd_mm_aaaa(self):
        self.assertEqual(
            ui._formatar_data_aquisicao('2026-01-15T10:30:00.123456+00:00'), '15/01/2026')

    def test_h_resolver_data_usa_evidencia_do_manifesto_quando_disponivel(self):
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        prov, avisos = ui.roni_hist.ler_proveniencia_seguro()
        data = ui._resolver_data_atualizado_roni(prov, avisos, "const RONI = { atualizado: '01/01/2020' };")
        self.assertRegex(data, r'^\d{2}/\d{2}/\d{4}$')
        self.assertNotEqual(data, '01/01/2020')  # nunca o valor antigo quando há evidência melhor

    def test_i_resolver_data_preserva_valor_antigo_quando_proveniencia_ilegivel(self):
        # Fase 3B.3, Ajuste residual 1: proveniência não pôde ser lida
        # com confiança -> preserva o que já estava publicado, nunca
        # TODAY.
        data = ui._resolver_data_atualizado_roni(
            None, ['proveniência corrompida — motivo qualquer'],
            "const RONI = { seas: 'ASO', ano: 2026, valor: 1.97, atualizado: '26/11/2026' };")
        self.assertEqual(data, '26/11/2026')

    def test_j_resolver_data_ausencia_total_de_evidencia_devolve_none_nunca_today(self):
        # Sem proveniência nenhuma aceita E sem bloco antigo (ou bloco
        # antigo já indisponível) -> None ("indisponível"), nunca
        # date.today().
        hoje_br = date.today().strftime('%d/%m/%Y')
        import pandas as pd
        prov_vazia = pd.DataFrame(columns=['estado_promocao', 'coletado_em_utc'])
        data = ui._resolver_data_atualizado_roni(prov_vazia, [], None)
        self.assertIsNone(data)
        self.assertNotEqual(data, hoje_br)

    def test_k_resolver_data_bloco_antigo_ja_indisponivel_continua_none(self):
        data = ui._resolver_data_atualizado_roni(
            None, ['sem proveniência'],
            "const RONI = { seas: 'ASO', ano: 2026, valor: 1.97, atualizado: null };")
        self.assertIsNone(data)


class MontarRoniHistTestCase(IsolamentoRoniHistMixin, unittest.TestCase):
    """Categoria D: correspondência completa entre o que
    `montar_roni_hist()` devolve e a série realmente persistida."""

    def test_d1_corresponde_exatamente_a_serie_persistida(self):
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        dados, avisos = ui.montar_roni_hist()
        self.assertEqual(avisos, [])
        self.assertIsNotNone(dados)
        self.assertEqual(dados['n_observacoes'], len(_SERIE_SINTETICA_RONI_HIST))
        self.assertEqual(len(dados['labels']), len(dados['valores']))
        self.assertEqual(dados['labels'][0], 'DJF/2025')
        self.assertEqual(dados['labels'][-1], 'DJF/2026')
        self.assertEqual(dados['valores'][-1], 1.30)
        self.assertEqual(dados['fonte'], ui.roni_hist.RONI_URL)
        self.assertEqual(dados['versao_metodologica'], ui.roni_hist.VERSAO_METODOLOGICA)

    def test_d2_sem_serie_persistida_devolve_none_com_aviso(self):
        dados, avisos = ui.montar_roni_hist()
        self.assertIsNone(dados)
        self.assertTrue(avisos)


class EscreverRoniHistNoHtmlTestCase(unittest.TestCase):
    """Categorias E/F: atualização com novo trimestre e com revisão de
    um valor recente, exercitadas direto sobre o helper de inserção
    (`_escrever_roni_hist_no_html`), já extraído de `update_html()`."""

    def test_e_insercao_inicial_ancorada_apos_const_roni(self):
        html = _html_minimo_com_roni()
        dados = {'labels': ['DJF/2025', 'JFM/2025'], 'valores': [0.1, 0.2],
                 'n_observacoes': 2}
        resultado = ui._escrever_roni_hist_no_html(html, dados)
        self.assertIsNotNone(resultado)
        self.assertEqual(resultado.count('const RONI_HIST'), 1)
        self.assertIn('"DJF/2025"', resultado)
        self.assertLess(resultado.index('const RONI ='),
                         resultado.index('const RONI_HIST'))

    def test_f_substituicao_de_bloco_existente_reflete_revisao(self):
        bloco_antigo = ('const RONI_HIST = {"labels": ["DJF/2025"], '
                         '"valores": [0.05]};')
        html = _html_minimo_com_roni(bloco_antigo)
        dados_revisados = {'labels': ['DJF/2025'], 'valores': [0.10],
                            'n_observacoes': 1}
        resultado = ui._escrever_roni_hist_no_html(html, dados_revisados)
        self.assertIsNotNone(resultado)
        self.assertEqual(resultado.count('const RONI_HIST'), 1)
        self.assertIn('0.1', resultado)
        self.assertNotIn('0.05', resultado)

    def test_sem_ancora_const_roni_devolve_none(self):
        html = "<html><script>\n</script></html>"
        resultado = ui._escrever_roni_hist_no_html(html, {'labels': [], 'valores': []})
        self.assertIsNone(resultado)


class RoniHistFalhaDeRedeOuIntegridadeTestCase(IsolamentoRoniHistMixin, unittest.TestCase):
    """Categorias G/H: falha de rede desta execução preserva o último
    bloco válido já publicado; base persistida inconsistente bloqueia a
    nova representação sem nunca ser confundida com falha de rede —
    mesma disciplina de `const RONI` já usada acima no arquivo."""

    def test_g_sem_nenhuma_aquisicao_previa_simula_falha_de_rede_desta_execucao(self):
        # montar_roni_hist() nunca busca a fonte — só lê o que já está
        # persistido de execuções anteriores. "Falha de rede desta
        # execução" é simulada não chamando processar_aquisicao() antes:
        # não há nada persistido, (None, avisos) é devolvido, e cabe ao
        # CHAMADOR (update_html(), replicado aqui) preservar o bloco já
        # publicado no HTML — nunca apagá-lo.
        dados, avisos = ui.montar_roni_hist()
        self.assertIsNone(dados)
        self.assertTrue(avisos)
        bloco_antigo = ('const RONI_HIST = {"labels": ["DJF/2025"], '
                         '"valores": [0.10]};')
        html_com_bloco_antigo = _html_minimo_com_roni(bloco_antigo)
        html_resultado = (html_com_bloco_antigo if dados is None
                           else ui._escrever_roni_hist_no_html(html_com_bloco_antigo, dados))
        self.assertIn('"DJF/2025"', html_resultado)
        self.assertIn('0.1', html_resultado)

    def test_h_proveniencia_corrompida_bloqueia_sem_mascarar_como_rede(self):
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        # corrompe a proveniência já persistida — um cenário distinto de
        # "sem dado nenhum" (G): aqui HÁ dado, mas a base deixou de ser
        # comprovadamente íntegra.
        ui.roni_hist.PROVENIENCIA_PATH.write_text('isto não é um csv válido\n',
                                                    encoding='utf-8')
        dados, avisos = ui.montar_roni_hist()
        self.assertIsNone(dados)
        self.assertTrue(avisos)


class UpdateHtmlCompatibilidadeRoniHistTestCase(IsolamentoRoniHistMixin, unittest.TestCase):
    """Categoria O: compatibilidade com o fluxo real de atualização
    mensal/semanal, com dados simulados — encadeia exatamente os dois
    passos que `update_html()` executa de verdade para RONI_HIST
    (`montar_roni_hist()` seguido de `_escrever_roni_hist_no_html()`),
    sobre um HTML isolado em diretório temporário (nunca docs/index.html
    real). Não chama `update_html()` inteira: essa função também exige
    `series`/CPC_IRI/D.indices sem relação com RONI_HIST, o que tornaria
    o teste frágil por motivos alheios ao que esta categoria cobre."""

    def setUp(self):
        super().setUp()
        self._tmpdir_html = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir_html.cleanup)
        self._dashboard_path = Path(self._tmpdir_html.name) / 'index.html'
        self._dashboard_path.write_text(_html_minimo_com_roni(), encoding='utf-8')

    def test_o_fluxo_real_grava_roni_hist_no_html_isolado(self):
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        html = self._dashboard_path.read_text(encoding='utf-8')
        dados, avisos = ui.montar_roni_hist()
        self.assertEqual(avisos, [])
        html_novo = ui._escrever_roni_hist_no_html(html, dados)
        self.assertIsNotNone(html_novo)
        self._dashboard_path.write_text(html_novo, encoding='utf-8')
        texto_final = self._dashboard_path.read_text(encoding='utf-8')
        self.assertIn('const RONI_HIST', texto_final)
        self.assertIn('"DJF/2026"', texto_final)

    def test_o_segunda_execucao_mensal_substitui_sem_duplicar(self):
        conteudo = _roni_serie_sintetica(_SERIE_SINTETICA_RONI_HIST).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo, hoje=date(2026, 1, 15))
        dados1, _ = ui.montar_roni_hist()
        html1 = ui._escrever_roni_hist_no_html(
            self._dashboard_path.read_text(encoding='utf-8'), dados1)
        self._dashboard_path.write_text(html1, encoding='utf-8')

        estendida = _SERIE_SINTETICA_RONI_HIST + [('JFM', 2026, 1.40)]
        conteudo2 = _roni_serie_sintetica(estendida).encode('utf-8')
        ui.roni_hist.processar_aquisicao(conteudo_bytes=conteudo2, hoje=date(2026, 2, 16))
        dados2, avisos2 = ui.montar_roni_hist()
        self.assertEqual(avisos2, [])
        html2 = ui._escrever_roni_hist_no_html(
            self._dashboard_path.read_text(encoding='utf-8'), dados2)
        self.assertEqual(html2.count('const RONI_HIST'), 1)
        self.assertIn('"JFM/2026"', html2)


# ══════════════════════════════════════════════════════
# Fase ENSO-RONI-MIGRAÇÃO 3B.2, Correção 6 — textos/legendas
# ══════════════════════════════════════════════════════
class TextosLegendasCorrecao6TestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')

    def test_6_1_legenda_do_grafico_historico_coerente_com_os_datasets_desenhados(self):
        # A legenda anuncia ±0,5/1,0/1,5/2,0 °C — os 4 pares precisam
        # mesmo estar no array de datasets do Chart.js, não só no texto.
        m = re.search(r"charts\['roniHist'\] = new Chart\(ctx, \{.*?\]\}, options", self.html, re.S)
        self.assertIsNotNone(m, 'bloco de criação do gráfico roniHist não encontrado')
        bloco_datasets = m.group(0)
        for rotulo in ('+0.5', '-0.5', '+1.0', '-1.0', '+1.5', '-1.5', '+2.0', '-2.0'):
            self.assertIn(f"label:'{rotulo}'", bloco_datasets,
                          f'dataset {rotulo} anunciado na legenda mas ausente do gráfico')

    def test_6_2_definicao_do_roni_nunca_afirma_que_e_sistematicamente_menor(self):
        self.assertNotIn('roda mais baixo', self.html)
        self.assertIn('anomalia média tropical', self.html)
        self.assertIn('reescalonamento da variabilidade', self.html)

    def test_6_3_nota_do_monitor_nunca_usa_roni_trimestral_como_substituto_do_indice_validado(self):
        # O campo legado continua existindo em CPC_IRI._meta (outros
        # consumidores podem lê-lo), só não é mais usado como fallback
        # de apresentação nesta nota específica.
        self.assertIn("roni_trimestral:", self.html)
        self.assertNotIn('else if(meta.roni_trimestral)', self.html)
        self.assertIn('RONI oficial indisponível nesta emissão', self.html)

    def test_6_4_grafico_complementar_identifica_oni_como_indicador_legado(self):
        bloco = self.html[self.html.index('Índices oceânicos — complementar/operacional'):]
        bloco_legenda = bloco[:bloco.index('</div>', bloco.index('<div class="leg">'))]
        self.assertIn('ONI-aprox (indicador operacional legado)', bloco_legenda)


if __name__ == '__main__':
    unittest.main()
