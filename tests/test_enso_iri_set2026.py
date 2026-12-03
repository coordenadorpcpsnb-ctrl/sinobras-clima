#!/usr/bin/env python3
"""
tests/test_enso_iri_set2026.py — Fase ENSO-IRI (15/10/2026): cobre a
atualização das probabilidades de fase IRI (Quick Look de set/2026,
publicado 21/09/2026) no bloco `CPC_IRI` de docs/index.html, a
preservação da trajetória mensal do Niño 3.4 (não atualizada nesta
fase) e as correções de renderização encontradas na aba Comparativo
(deslocamento fixo desatualizado em rebuildCmpNino, literal "null%" e
código morto em buildCmpTable).

Esta suíte só lê/parseia docs/index.html por regex (mesmo estilo de
scripts/gerar_relatorio.py e scripts/update_indices.py) — não há parser
JS neste projeto, e `CPC_IRI` continua sendo 100% curado à mão (CLAUDE.md
armadilha 3/4), nunca gerado por scripts/update_dashboard.py.

Roda com:
    python -m unittest tests.test_enso_iri_set2026 -v
"""

import csv
import io
import json
import math
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
DASHBOARD = ROOT / 'docs' / 'index.html'

sys.path.insert(0, str(ROOT / 'scripts'))
import corrigir_indices_historicos as cih  # noqa: E402


def _html():
    return DASHBOARD.read_text(encoding='utf-8')


def _bloco_cpc_iri(html):
    m = re.search(r'const CPC_IRI = \{.*?\n\};', html, re.DOTALL)
    assert m, 'const CPC_IRI não encontrado em docs/index.html'
    return m.group(0)


def _bloco_meta(html):
    bloco = _bloco_cpc_iri(html)
    m = re.search(r'_meta:\s*\{(.*?)\n  \},', bloco, re.DOTALL)
    assert m, '_meta não encontrado dentro de CPC_IRI'
    meta = {}
    for k, v in re.findall(r"(\w+):\s*'((?:[^'\\]|\\.)*)'", m.group(1)):
        meta[k] = v
    return meta


def _array_js(nome, bloco):
    """Extrai um array JS simples (números ou 'null') pelo nome do campo,
    ex. 'en', 'neu', 'ln' dentro de iri:{...}. Converte 'null' -> None."""
    m = re.search(nome + r':\s*\[([^\]]*)\]', bloco)
    assert m, f'campo {nome!r} não encontrado'
    out = []
    for v in m.group(1).split(','):
        v = v.strip()
        if v == 'null':
            out.append(None)
        else:
            out.append(float(v) if '.' in v else int(v))
    return out


def _seasons(bloco):
    m = re.search(r'seasons:\s*\[([^\]]*)\]', bloco)
    assert m
    return [s.strip().strip("'") for s in m.group(1).split(',')]


def _iri_subcampo(nome, bloco):
    m = re.search(r'iri:\{([^}]*)\}', bloco)
    assert m, 'iri:{...} não encontrado'
    return _array_js(nome, m.group(1))


def _cpc_subcampo(nome, bloco):
    m = re.search(r'\n  cpc:\{([^}]*)\}', bloco)
    assert m, 'cpc:{...} não encontrado'
    return _array_js(nome, m.group(1))


def _sarimax_data(html):
    m = re.search(r'const SARIMAX_DATA\s*=\s*(\{.*?\});', html, re.DOTALL)
    assert m, 'const SARIMAX_DATA não encontrado'
    return json.loads(m.group(1))


# ══════════════════════════════════════════════════════════════════
# Fase ENSO-INTEGRIDADE 3B.8A.1 — mirror em Python de estadoTrimestre()
# (docs/index.html, função JS real, fonte de verdade). Existe só para
# tornar a classificação testável sem um motor JS neste projeto (mesmo
# princípio das outras suítes: regex/parsing espelhando a lógica real,
# nunca uma segunda implementação "paralela" em produção). Qualquer
# mudança em estadoTrimestre() tem que ser replicada aqui — por isso
# TRI_SEQ e SARIMAX_SCENARIOS_8 são copiados literalmente do HTML, e
# ComparativoRenderizacaoTestCase/EstadoTrimestreMirrorFielAoJsTestCase
# (abaixo) comparam as constantes copiadas contra o texto real do JS a
# cada execução — um drift entre as duas cópias reprova antes de
# qualquer teste de classificação poder mascará-lo.
TRI_SEQ = ['JFM', 'FMA', 'MAM', 'AMJ', 'MJJ', 'JJA', 'JAS', 'ASO', 'SON', 'OND', 'NDJ', 'DJF']
SARIMAX_SCENARIOS_8 = ['El Nino forte', 'El Nino moderado', 'El Nino fraco', 'Neutro',
                       'La Nina fraca', 'La Nina moderada', 'La Nina forte', 'IRI_mean']


def _decode_trimestre_py(season):
    m = re.fullmatch(r'([A-Za-z]{3})/(\d{2})', str(season or '').strip())
    if not m:
        return None
    tri, yy = m.group(1).upper(), m.group(2)
    if tri not in TRI_SEQ:
        return None
    i = TRI_SEQ.index(tri)
    mes_inicial = i + 1
    mes_central = 1 if mes_inicial == 12 else mes_inicial + 1
    ano_central = 2000 + int(yy)
    ano_inicial = ano_central - 1 if mes_central == 1 else ano_central
    meses = []
    y, mo = ano_inicial, mes_inicial
    for _ in range(3):
        meses.append((y, mo))
        mo += 1
        if mo > 12:
            mo, y = 1, y + 1
    return meses


def _mes_label_win_py(y, m):
    return f'{m:02d}/{str(y)[-2:]}'


def _finito(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def estado_trimestre_py(season, trimestres, labels_win):
    """Mirror 1:1 de estadoTrimestre() — ver bloco de comentário acima."""
    meses = _decode_trimestre_py(season)
    if meses is None:
        return {'estado': 'INDISPONIVEL', 'motivo': 'chave de trimestre não decodificável'}
    meses_lbl = [_mes_label_win_py(y, m) for y, m in meses]

    existe_em_todos = all(
        isinstance(trimestres.get(sc), dict) and season in trimestres[sc]
        for sc in SARIMAX_SCENARIOS_8
    )
    if not existe_em_todos:
        return {'estado': 'INDISPONIVEL', 'meses_lbl': meses_lbl,
                'motivo': 'trimestre ausente em ao menos um dos 8 cenários obrigatórios'}

    campos_ok = all(
        isinstance(trimestres[sc][season], dict)
        and _finito(trimestres[sc][season].get('mean'))
        and _finito(trimestres[sc][season].get('lo'))
        and _finito(trimestres[sc][season].get('hi'))
        for sc in SARIMAX_SCENARIOS_8
    )
    if not campos_ok:
        return {'estado': 'INDISPONIVEL', 'meses_lbl': meses_lbl,
                'motivo': 'campos mean/lo/hi ausentes, nulos ou não numéricos'}

    if any(l not in labels_win for l in meses_lbl):
        return {'estado': 'PREVISAO_PARCIAL', 'meses_lbl': meses_lbl}

    estrutural_ok = all(
        trimestres[sc][season]['lo'] >= 0
        and trimestres[sc][season]['hi'] >= trimestres[sc][season]['lo']
        and trimestres[sc][season]['lo'] <= trimestres[sc][season]['mean'] <= trimestres[sc][season]['hi']
        for sc in SARIMAX_SCENARIOS_8
    )
    if not estrutural_ok:
        return {'estado': 'INVALIDO', 'meses_lbl': meses_lbl}
    return {'estado': 'PREVISAO_COMPLETA', 'meses_lbl': meses_lbl}


# ══════════════════════════════════════════════════════════════════
# Fase ENSO-INTEGRIDADE 3B.0.4 — a emissão do CPC avança mensalmente
# de verdade (indices_semanal.yml publica uma nova todo mês), então
# nenhuma checagem aqui pode fixar um mês/ano específico de emissão
# nem um vetor de probabilidades de uma emissão particular — isso
# reprova na emissão seguinte por desatualização, não por regressão
# real (foi exatamente o que quebrou test_f/test_c nesta fase, quando
# a main avançou de out/2026 para nov/2026 por automação legítima).
# As funções abaixo são estruturais: nunca comparam com um valor fixo
# de uma emissão, só verificam coerência interna (formato de data,
# mesmo mês entre discussão e tabela, alinhamento com seasons,
# intervalo [0,100], soma ~100%, null nunca parcial). Puras — nenhuma
# toca git/rede/HTML — para permitir testes negativos com fixtures
# sintéticas, sem depender do dashboard real.
# ══════════════════════════════════════════════════════════════════
_MESES_PT = {'jan': 1, 'fev': 2, 'mar': 3, 'abr': 4, 'mai': 5, 'jun': 6,
             'jul': 7, 'ago': 8, 'set': 9, 'out': 10, 'nov': 11, 'dez': 12}


def _parse_data_pt(texto):
    """Parseia uma data em QUALQUER uma das duas convenções realmente
    usadas no CPC_IRI._meta real: 'D/mon/AAAA' (CPC, mês em 3 letras
    minúsculas pt-BR, ex. '8/out/2026') OU 'DD/MM/AAAA' (IRI, mês
    numérico, ex. '21/09/2026') — achado desta fase: as duas fontes
    usam convenções de data diferentes, não é um erro a normalizar,
    então o parser aceita as duas. Devolve (ano, mes, dia) ou None se
    não casar nenhuma — nunca lança e nunca adivinha um valor, para o
    chamador decidir como tratar 'ausente/inválido'."""
    if not isinstance(texto, str):
        return None
    texto = texto.strip()

    m = re.fullmatch(r'(\d{1,2})/([a-z]{3})/(\d{4})', texto)
    if m:
        dia_str, mes_abrev, ano_str = m.groups()
        mes = _MESES_PT.get(mes_abrev)
        if mes is None:
            return None
        dia = int(dia_str)
        return (int(ano_str), mes, dia) if 1 <= dia <= 31 else None

    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', texto)
    if m:
        dia_str, mes_str, ano_str = m.groups()
        dia, mes = int(dia_str), int(mes_str)
        return (int(ano_str), mes, dia) if 1 <= dia <= 31 and 1 <= mes <= 12 else None

    return None


def _parse_mes_ano_pt(texto):
    """Parseia 'mon/AAAA' em (ano, mes). None se não casar."""
    if not isinstance(texto, str):
        return None
    m = re.fullmatch(r'([a-z]{3})/(\d{4})', texto.strip())
    if not m:
        return None
    mes_abrev, ano_str = m.groups()
    mes = _MESES_PT.get(mes_abrev)
    if mes is None:
        return None
    return (int(ano_str), mes)


def _validar_coerencia_emissoes_cpc_iri(meta):
    """
    Confere coerência ESTRUTURAL entre as emissões CPC e IRI em `meta`
    (dict já extraído de _meta:{...}) — nunca presume que CPC e IRI
    precisam ter o mesmo mês (são produtos distintos, CLAUDE.md:
    CPC usa ERSSTv5/6, IRI usa OISSTv2; divergência é esperada, não
    erro). Devolve a lista de problemas encontrados (vazia =
    coerente).
    """
    problemas = []
    cpc_emissao = meta.get('cpc_emissao', '')
    cpc_prob_emissao = meta.get('cpc_probabilidades_emissao', '')
    iri_emissao = meta.get('iri_emissao', '')

    data_cpc = _parse_data_pt(cpc_emissao)
    if data_cpc is None:
        problemas.append(f'cpc_emissao ausente ou com formato inválido (esperado D/mon/AAAA): {cpc_emissao!r}')

    mes_ano_prob = _parse_mes_ano_pt(cpc_prob_emissao)
    if mes_ano_prob is None:
        problemas.append('cpc_probabilidades_emissao ausente ou com formato inválido '
                          f'(esperado mon/AAAA): {cpc_prob_emissao!r}')

    if data_cpc is not None and mes_ano_prob is not None:
        ano_cpc, mes_cpc, _dia = data_cpc
        if (ano_cpc, mes_cpc) != mes_ano_prob:
            problemas.append(
                f'cpc_emissao ({cpc_emissao!r}) e cpc_probabilidades_emissao ({cpc_prob_emissao!r}) '
                'referem meses diferentes — a discussão CPC e a tabela de probabilidades não '
                'podem ser de emissões diferentes')

    if not iri_emissao:
        problemas.append('iri_emissao ausente')
    elif _parse_data_pt(iri_emissao) is None:
        problemas.append(f'iri_emissao com formato de data inválido (esperado D/mon/AAAA): {iri_emissao!r}')

    if cpc_emissao and iri_emissao and cpc_emissao == iri_emissao:
        problemas.append('cpc_emissao e iri_emissao idênticos — CPC e IRI são produtos distintos '
                          '(fontes/metodologias diferentes), não deveriam coincidir byte a byte')

    for campo in ('iri_pagina', 'iri_fonte_url', 'iri_extracao', 'iri_status'):
        if not meta.get(campo):
            problemas.append(f'{campo} ausente ou vazio — metadado IRI precisa permanecer identificado')

    return problemas


# Tolerância de soma: cada categoria (en/neu/ln) é publicada já
# arredondada a inteiro pelo CPC — erro máximo teórico de
# arredondamento é 0,5 ponto por categoria; 3 categorias => até 1,5
# ponto de desvio da soma exata de 100 é consistente com arredondamento
# legítimo, não com dado fabricado/corrompido.
_TOLERANCIA_SOMA_PROBABILIDADES = 1.5


def _validar_probabilidades_cpc(seasons, en, neu, ln):
    """
    Confere consistência ESTRUTURAL/científica de cpc{en,neu,ln} contra
    `seasons` — nunca compara com um vetor fixo de uma emissão
    específica (isso reprovaria na emissão seguinte por
    desatualização, não por regressão real). Devolve a lista de
    problemas encontrados (vazia = consistente).
    """
    problemas = []
    n = len(seasons)
    vetores = {'en': en, 'neu': neu, 'ln': ln}
    for nome, vetor in vetores.items():
        if len(vetor) != n:
            problemas.append(f'cpc.{nome} tem {len(vetor)} elemento(s), seasons tem {n} — '
                              'desalinhamento de trimestres (possível mistura de emissões diferentes)')

    if any(len(v) != n for v in vetores.values()):
        return problemas  # não dá para iterar por índice com tamanhos divergentes

    for i in range(n):
        valores = (en[i], neu[i], ln[i])
        nulos = [v is None for v in valores]
        if any(nulos) and not all(nulos):
            problemas.append(
                f'trimestre {seasons[i]}: null parcial em cpc (en={en[i]!r}, neu={neu[i]!r}, '
                f'ln={ln[i]!r}) — ausência de publicação tem que ser null nas 3 categorias '
                'juntas, nunca uma mistura com 0.0 fabricado')
            continue
        if all(nulos):
            continue
        for nome, v in zip(('en', 'neu', 'ln'), valores):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                problemas.append(f'trimestre {seasons[i]}: cpc.{nome}={v!r} não é numérico')
            elif not math.isfinite(float(v)):
                problemas.append(f'trimestre {seasons[i]}: cpc.{nome}={v!r} não é finito')
            elif not (0.0 <= float(v) <= 100.0):
                problemas.append(f'trimestre {seasons[i]}: cpc.{nome}={v!r} fora do intervalo [0,100]')
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))
               for v in valores):
            soma = float(en[i]) + float(neu[i]) + float(ln[i])
            if abs(soma - 100.0) > _TOLERANCIA_SOMA_PROBABILIDADES:
                problemas.append(
                    f'trimestre {seasons[i]}: soma en+neu+ln = {soma!r}, fora de '
                    f'100±{_TOLERANCIA_SOMA_PROBABILIDADES} (tolerância de arredondamento) — '
                     'possível mistura de categorias de emissões diferentes')
    return problemas


class MetaIriEmissaoTestCase(unittest.TestCase):

    def setUp(self):
        self.meta = _bloco_meta(_html())

    def test_a_iri_emissao_atualizada_para_21_09_2026(self):
        self.assertEqual(self.meta.get('iri_emissao'), '21/09/2026')

    def test_b_iri_fonte_url_presente_e_correta(self):
        self.assertEqual(
            self.meta.get('iri_fonte_url'),
            'https://iri.columbia.edu/our-expertise/climate/forecasts/enso/current/',
        )

    def test_c_iri_pagina_identificada(self):
        self.assertIn('September 2026 Quick Look', self.meta.get('iri_pagina', ''))

    def test_d_extracao_externa_registrada_sem_alegar_verificacao_pelo_claude(self):
        extracao = self.meta.get('iri_extracao', '')
        self.assertIn('EXTERNA', extracao)
        self.assertNotIn('verificado por Claude', extracao.replace('NÃO reverificado de fonte primária por Claude', ''))
        status = self.meta.get('iri_status', '')
        self.assertIn('NÃO reverificado de fonte primária por Claude', status)

    def test_e_limitacao_de_acesso_registrada_com_causa_correta(self):
        """A causa real (confirmada nesta fase via curl/WebFetch) é bloqueio
        de proxy (403 no CONNECT), não falha de DNS como fases anteriores
        haviam caracterizado — não repetir a caracterização antiga sem
        verificar de novo."""
        extracao = self.meta.get('iri_extracao', '')
        self.assertIn('403', extracao)
        self.assertIn('CONNECT', extracao)

    def test_f_cpc_e_iri_sao_produtos_distintos_com_metadados_coerentes(self):
        """Fase ENSO-INTEGRIDADE 3B.0.4: substitui a expectativa fixa de
        'out/2026' (reprovava a cada emissão CPC nova publicada pela
        automação semanal — não é regressão, é desatualização) por
        checagem ESTRUTURAL: cpc_emissao e cpc_probabilidades_emissao
        referem o MESMO mês entre si (discussão e tabela não podem ser
        de emissões diferentes); CPC e IRI são produtos distintos
        (nunca presumido que precisam ter o mesmo mês — CLAUDE.md:
        ERSSTv5/6 vs. OISSTv2); metadados IRI permanecem identificados
        e não são silenciosamente apagados quando o CPC é atualizado.
        Sobrevive à próxima emissão por construção, não fixa nenhum
        mês/ano específico."""
        problemas = _validar_coerencia_emissoes_cpc_iri(self.meta)
        self.assertEqual(problemas, [], problemas)

    def test_g_iri_dados_download_registrado(self):
        self.assertIn('não fornece mais arquivos', self.meta.get('iri_dados_download', ''))

    # ── Testes negativos de _validar_coerencia_emissoes_cpc_iri
    # (fixtures sintéticas, nunca o dashboard real) — provam que a
    # checagem estrutural continua reprovando o que deve reprovar.

    _META_SINTETICA_VALIDA = {
        'cpc_emissao': '12/nov/2026', 'cpc_probabilidades_emissao': 'nov/2026',
        'iri_emissao': '21/09/2026', 'iri_pagina': 'September 2026 Quick Look',
        'iri_fonte_url': 'https://iri.columbia.edu/x', 'iri_extracao': 'extração externa',
        'iri_status': 'ok',
    }

    def test_h_meta_sintetica_valida_nao_e_sinalizada(self):
        """Positivo: confirma que a própria fixture de controle (usada
        como base dos negativos abaixo) não levanta nenhum problema —
        sem isso, os negativos poderiam estar testando um defeito da
        fixture, não da função."""
        self.assertEqual(_validar_coerencia_emissoes_cpc_iri(self._META_SINTETICA_VALIDA), [])

    def test_h2_meta_valida_com_outra_emissao_tambem_passa(self):
        """A mesma checagem aceita out/2026 OU nov/2026 (ou qualquer
        mês futuro) igualmente — não fixa nenhuma emissão específica."""
        meta_out = dict(self._META_SINTETICA_VALIDA,
                         cpc_emissao='8/out/2026', cpc_probabilidades_emissao='out/2026')
        self.assertEqual(_validar_coerencia_emissoes_cpc_iri(meta_out), [])

    def test_i_cpc_emissao_data_invalida_e_detectada(self):
        meta = dict(self._META_SINTETICA_VALIDA, cpc_emissao='32/nov/2026')
        self.assertTrue(_validar_coerencia_emissoes_cpc_iri(meta))

    def test_j_cpc_emissao_e_probabilidades_em_meses_diferentes_e_detectado(self):
        meta = dict(self._META_SINTETICA_VALIDA, cpc_probabilidades_emissao='out/2026')
        problemas = _validar_coerencia_emissoes_cpc_iri(meta)
        self.assertTrue(any('meses diferentes' in p for p in problemas), problemas)

    def test_k_iri_emissao_ausente_e_detectado(self):
        meta = dict(self._META_SINTETICA_VALIDA, iri_emissao='')
        problemas = _validar_coerencia_emissoes_cpc_iri(meta)
        self.assertTrue(any('iri_emissao ausente' in p for p in problemas), problemas)

    def test_l_metadado_iri_ausente_e_detectado(self):
        for campo in ('iri_pagina', 'iri_fonte_url', 'iri_extracao', 'iri_status'):
            with self.subTest(campo=campo):
                meta = dict(self._META_SINTETICA_VALIDA)
                meta[campo] = ''
                problemas = _validar_coerencia_emissoes_cpc_iri(meta)
                self.assertTrue(any(campo in p for p in problemas), problemas)

    def test_m_cpc_e_iri_emissao_identicos_e_detectado(self):
        meta = dict(self._META_SINTETICA_VALIDA, iri_emissao=self._META_SINTETICA_VALIDA['cpc_emissao'])
        problemas = _validar_coerencia_emissoes_cpc_iri(meta)
        self.assertTrue(any('idênticos' in p for p in problemas), problemas)


class SeasonsEAlinhamentoTestCase(unittest.TestCase):

    def setUp(self):
        self.bloco = _bloco_cpc_iri(_html())
        self.seasons = _seasons(self.bloco)

    def test_a_nove_trimestres_inalterados(self):
        self.assertEqual(
            self.seasons,
            ['ASO/26', 'SON/26', 'OND/26', 'NDJ/26', 'DJF/27', 'JFM/27', 'FMA/27', 'MAM/27', 'AMJ/27'],
        )

    def test_b_iri_en_neu_ln_mesmo_tamanho_dos_seasons(self):
        n = len(self.seasons)
        self.assertEqual(len(_iri_subcampo('en', self.bloco)), n)
        self.assertEqual(len(_iri_subcampo('neu', self.bloco)), n)
        self.assertEqual(len(_iri_subcampo('ln', self.bloco)), n)

    def test_c_probabilidades_cpc_estruturalmente_consistentes(self):
        """Fase ENSO-INTEGRIDADE 3B.0.4: substitui a comparação com o
        vetor fixo de uma emissão específica (reprovava a cada nova
        emissão CPC publicada pela automação semanal) por verificação
        ESTRUTURAL/científica: alinhamento com seasons, intervalo
        [0,100], soma ~100% por trimestre, null nunca parcial entre
        en/neu/ln. Preserva ValoresExplicitosSetembro2026TestCase
        (iri{}, não tocado aqui) e NullComoAusenciaNuncaZeroTestCase."""
        problemas = _validar_probabilidades_cpc(
            self.seasons, _cpc_subcampo('en', self.bloco),
            _cpc_subcampo('neu', self.bloco), _cpc_subcampo('ln', self.bloco))
        self.assertEqual(problemas, [], problemas)

    # ── Testes negativos de _validar_probabilidades_cpc (fixtures
    # sintéticas, nunca o dashboard real).

    def test_d_cpc_sintetico_consistente_nao_e_sinalizado(self):
        seasons = ['ASO/26', 'SON/26', 'OND/26']
        en = [None, 100.0, 60.0]
        neu = [None, 0.0, 30.0]
        ln = [None, 0.0, 10.0]
        self.assertEqual(_validar_probabilidades_cpc(seasons, en, neu, ln), [])

    def test_e_cpc_sintetico_soma_fora_de_100_e_detectado(self):
        seasons = ['ASO/26', 'SON/26']
        problemas = _validar_probabilidades_cpc(seasons, [50.0, 100.0], [10.0, 0.0], [10.0, 0.0])
        self.assertTrue(any('soma' in p for p in problemas), problemas)

    def test_f_cpc_sintetico_valor_fora_do_intervalo_e_detectado(self):
        seasons = ['ASO/26']
        problemas = _validar_probabilidades_cpc(seasons, [150.0], [0.0], [0.0])
        self.assertTrue(any('fora do intervalo' in p for p in problemas), problemas)

    def test_g_cpc_sintetico_null_parcial_e_detectado(self):
        seasons = ['ASO/26']
        problemas = _validar_probabilidades_cpc(seasons, [None], [0.0], [0.0])
        self.assertTrue(any('null parcial' in p for p in problemas), problemas)

    def test_h_cpc_sintetico_desalinhamento_de_trimestres_e_detectado(self):
        """Mistura de dados de emissões diferentes (ex.: um vetor com
        um elemento a mais/a menos que seasons) reprova."""
        seasons = ['ASO/26', 'SON/26', 'OND/26']
        problemas = _validar_probabilidades_cpc(seasons, [None, 100.0], [None, 0.0], [None, 0.0])
        self.assertTrue(any('desalinhamento' in p for p in problemas), problemas)

    def test_i_cpc_sintetico_valor_nao_numerico_e_detectado(self):
        seasons = ['ASO/26']
        problemas = _validar_probabilidades_cpc(seasons, ['abacate'], [0.0], [0.0])
        self.assertTrue(any('não é numérico' in p for p in problemas), problemas)


class ValoresExplicitosSetembro2026TestCase(unittest.TestCase):

    def setUp(self):
        self.bloco = _bloco_cpc_iri(_html())
        self.en = _iri_subcampo('en', self.bloco)
        self.neu = _iri_subcampo('neu', self.bloco)
        self.ln = _iri_subcampo('ln', self.bloco)

    def test_a_aso26_nao_confirmado_e_null(self):
        self.assertIsNone(self.en[0])

    def test_b_son26_a_fma27_100_por_cento_el_nino(self):
        # índices 1..6 = SON/26, OND/26, NDJ/26, DJF/27, JFM/27, FMA/27
        self.assertEqual(self.en[1:7], [100, 100, 100, 100, 100, 100])

    def test_c_mam27_99_amj27_90(self):
        self.assertEqual(self.en[7], 99)
        self.assertEqual(self.en[8], 90)

    def test_d_neu_ln_zero_apenas_onde_fonte_declara_ausencia(self):
        self.assertEqual(self.neu[1:7], [0] * 6)
        self.assertEqual(self.ln[1:7], [0] * 6)

    def test_e_neu_ln_null_quando_divisao_nao_documentada(self):
        for idx in (7, 8):  # MAM/27, AMJ/27
            self.assertIsNone(self.neu[idx], f'neu[{idx}] deveria ser null (divisão não documentada)')
            self.assertIsNone(self.ln[idx], f'ln[{idx}] deveria ser null (divisão não documentada)')


class NullComoAusenciaNuncaZeroTestCase(unittest.TestCase):
    """CLAUDE.md armadilha 6 (persistência != 0,0) aplicada aqui ao IRI:
    null é ausência de dado, nunca deve ser gravado como 0 por
    conveniência, e um valor antigo nunca deve ser reaproveitado sem
    identificação individual da emissão (Fase ENSO-IRI, Seção 4)."""

    def setUp(self):
        self.bloco = _bloco_cpc_iri(_html())
        self.en = _iri_subcampo('en', self.bloco)
        self.neu = _iri_subcampo('neu', self.bloco)
        self.ln = _iri_subcampo('ln', self.bloco)

    def test_a_aso26_nao_reaproveita_valor_antigo(self):
        # valor antigo (Quick Look 19/ago/2026) era en=100,neu=0,ln=0 — se
        # continuasse igual, seria sinal de reaproveitamento sem
        # identificação individual da nova emissão.
        self.assertIsNone(self.en[0])
        self.assertIsNone(self.neu[0])
        self.assertIsNone(self.ln[0])

    def test_b_nenhum_null_de_mam_amj_foi_gravado_como_zero(self):
        for idx in (7, 8):
            self.assertIsNone(self.neu[idx])
            self.assertIsNone(self.ln[idx])


class SemProbabilidadesInventadasTestCase(unittest.TestCase):

    def setUp(self):
        self.bloco = _bloco_cpc_iri(_html())
        self.en = _iri_subcampo('en', self.bloco)
        self.neu = _iri_subcampo('neu', self.bloco)
        self.ln = _iri_subcampo('ln', self.bloco)

    def test_a_soma_100_apenas_nos_trimestres_totalmente_documentados(self):
        for idx in range(1, 7):  # SON/26..FMA/27
            soma = self.en[idx] + self.neu[idx] + self.ln[idx]
            self.assertEqual(soma, 100, f'trimestre índice {idx} deveria somar 100')

    def test_b_mam27_amj27_nao_tem_divisao_fabricada(self):
        # garantir que NINGUÉM preencheu neu/ln com "100-en" ou qualquer
        # outro cálculo para forçar soma 100 nesses dois trimestres.
        for idx in (7, 8):
            self.assertIsNone(self.neu[idx])
            self.assertIsNone(self.ln[idx])

    def test_c_mjj27_nao_foi_acrescentado_ao_horizonte(self):
        seasons = _seasons(self.bloco)
        self.assertNotIn('MJJ/27', seasons)
        self.assertEqual(len(seasons), 9)


class Mjj27ForaDoHorizonteDocumentadoTestCase(unittest.TestCase):

    def test_a_probabilidade_61_registrada_em_meta(self):
        meta = _bloco_meta(_html())
        campo = meta.get('iri_mjj27_fora_horizonte', '')
        self.assertIn('61', campo)
        self.assertIn('MJJ', campo)
        self.assertIn('fora', campo.lower())


class TrajetoriaPreservadaTestCase(unittest.TestCase):
    """Seção 6 da Fase ENSO-IRI: a trajetória mensal do Niño 3.4
    (nino_seasons/iri_nino_mean/p15/p85) não tem decomposição numérica
    exata verificável na emissão de set/2026 — deve permanecer
    BYTE-A-BYTE igual à de 19/ago/2026, nunca estimada."""

    def setUp(self):
        self.bloco = _bloco_cpc_iri(_html())

    def _array_simples(self, nome):
        m = re.search(nome + r':\s*\[([^\]]*)\]', self.bloco)
        self.assertIsNotNone(m, f'{nome} não encontrado')
        return [v.strip() for v in m.group(1).split(',')]

    def test_a_nino_seasons_inalterado(self):
        self.assertEqual(
            [s.strip("'") for s in self._array_simples('nino_seasons')],
            ['set/26', 'out/26', 'nov/26', 'dez/26', 'jan/27', 'fev/27',
             'mar/27', 'abr/27', 'mai/27', 'jun/27', 'jul/27', 'ago/27'],
        )

    def test_b_iri_nino_mean_inalterado(self):
        self.assertEqual(
            [float(v) for v in self._array_simples('iri_nino_mean')],
            [2.70, 2.20, 2.35, 2.50, 2.55, 2.50, 2.35, 2.10, 1.80, 1.45, 1.05, 0.70],
        )

    def test_c_iri_nino_p15_p85_inalterados(self):
        self.assertEqual(
            [float(v) for v in self._array_simples('iri_nino_p15')],
            [2.15, 1.60, 1.70, 1.80, 1.85, 1.80, 1.65, 1.45, 1.15, 0.80, 0.45, 0.15],
        )
        self.assertEqual(
            [float(v) for v in self._array_simples('iri_nino_p85')],
            [3.25, 2.80, 3.00, 3.20, 3.25, 3.20, 3.05, 2.75, 2.45, 2.10, 1.65, 1.25],
        )

    def test_d_meta_distingue_emissao_da_trajetoria_da_emissao_das_probabilidades(self):
        meta = _bloco_meta(_html())
        self.assertNotEqual(meta.get('iri_trajetoria_emissao'), meta.get('iri_emissao'))
        self.assertEqual(meta.get('iri_trajetoria_emissao'), 'ago/2026 (19/ago)')


class CompatibilidadeComSarimaxDataTestCase(unittest.TestCase):
    """Revisão externa (Fase ENSO-INTEGRIDADE 3B.8A.1): os dois testes
    originais (`test_a`/`test_b`, removidos aqui) exigiam que os 9
    trimestres de CPC_IRI.seasons existissem em TODOS os cenários de
    SARIMAX_DATA.trimestres — uma exigência indevida. O dashboard já
    suporta, por desenho, trimestres com cobertura regional completa,
    parcial ou indisponível (`estadoTrimestre()`, docs/index.html), e
    as funções de renderização (`rebuildCmpTri`/`buildCmpTable`) já
    tratam os três casos sem lançar exceção nem fabricar dado. O bug
    real não é a ausência de ASO/26 e SON/26 em SARIMAX_DATA — é só
    nos dois testes antigos, que não conheciam `estadoTrimestre()`.

    Comprovação de que o bug era dos testes, não do dado: os testes
    antigos falhavam até neste exato commit (6cc0be7, baseline desta
    fase) — confirmado via `git stash` antes de qualquer alteração
    nesta sessão — e nenhuma linha de SARIMAX_DATA foi tocada aqui.
    """

    @classmethod
    def setUpClass(cls):
        if not DASHBOARD.exists():
            raise unittest.SkipTest('docs/index.html não disponível nesta árvore')
        cls.html = _html()
        cls.sd = _sarimax_data(cls.html)
        cls.seasons = _seasons(_bloco_cpc_iri(cls.html))
        cls.labels_win = cls.sd['labels_win']
        cls.estados = {s: estado_trimestre_py(s, cls.sd['trimestres'], cls.labels_win) for s in cls.seasons}

    # ── item 1: os 8 cenários obrigatórios são a lista exigida pelo JS ──
    def test_a_os_8_cenarios_obrigatorios_batem_com_a_constante_real_do_js(self):
        m = re.search(r"const SARIMAX_SCENARIOS\s*=\s*\[(.*?)\];", self.html, re.DOTALL)
        self.assertIsNotNone(m, 'SARIMAX_SCENARIOS não encontrado em docs/index.html')
        cenarios_js = [v.strip().strip("'") for v in m.group(1).replace('\n', ' ').split(',')]
        self.assertEqual(
            cenarios_js, SARIMAX_SCENARIOS_8,
            'a cópia Python (SARIMAX_SCENARIOS_8) saiu de sincronia com a '
            'constante real SARIMAX_SCENARIOS do JS — atualizar as duas juntas')

    # ── item 2: trimestres com cobertura completa têm dado numérico válido ──
    def test_b_trimestres_completos_tem_dados_numericos_validos_em_todos_os_cenarios(self):
        completos = [s for s in self.seasons if self.estados[s]['estado'] == 'PREVISAO_COMPLETA']
        self.assertGreater(len(completos), 0, 'nenhum trimestre PREVISAO_COMPLETA na emissão atual — inesperado')
        for s in completos:
            for sc in SARIMAX_SCENARIOS_8:
                v = self.sd['trimestres'][sc][s]
                self.assertTrue(_finito(v['mean']) and _finito(v['lo']) and _finito(v['hi']),
                                 f'{s}/{sc}: mean/lo/hi não numérico')
                self.assertLessEqual(v['lo'], v['mean'], f'{s}/{sc}: mean < lo')
                self.assertLessEqual(v['mean'], v['hi'], f'{s}/{sc}: mean > hi')

    # ── item 3: trimestre parcial é identificado como parcial, sem fabricar dado ──
    def test_c_trimestre_parcial_e_identificado_e_dado_bruto_nao_foi_fabricado(self):
        parciais = [s for s in self.seasons if self.estados[s]['estado'] == 'PREVISAO_PARCIAL']
        self.assertIn('OND/26', parciais,
                       'OND/26 esperado como PREVISAO_PARCIAL (out/26 fora de labels_win) nesta emissão')
        for s in parciais:
            # "sem fabricação" = os 8 cenários continuam com valor bruto
            # real (nunca null/0 inserido artificialmente só por o
            # trimestre ser parcial) — PREVISAO_PARCIAL é sobre o eixo
            # temporal (mês fora do horizonte), nunca sobre o dado existir.
            for sc in SARIMAX_SCENARIOS_8:
                v = self.sd['trimestres'][sc][s]
                self.assertTrue(_finito(v['mean']) and _finito(v['lo']) and _finito(v['hi']),
                                 f'{s}/{sc}: dado ausente/fabricado como null em trimestre parcial')

    # ── item 4: trimestre ausente de SARIMAX_DATA é identificado como indisponível ──
    def test_d_trimestres_ausentes_de_sarimax_data_sao_indisponiveis(self):
        for s in ('ASO/26', 'SON/26'):
            self.assertIn(s, self.seasons)
            self.assertEqual(self.estados[s]['estado'], 'INDISPONIVEL',
                              f'{s} deveria ser INDISPONIVEL (ausente de SARIMAX_DATA.trimestres)')
            for sc in SARIMAX_SCENARIOS_8:
                self.assertNotIn(s, self.sd['trimestres'].get(sc, {}),
                                  f'{s} apareceu em SARIMAX_DATA.trimestres[{sc!r}] — não deveria (nunca fabricar)')

    # ── item 5/6: renderização nunca acessa SARIMAX_DATA sem passar por
    # estadoTrimestre(), então nunca lança exceção e nunca mostra um
    # trimestre indisponível/parcial como PREVISAO_COMPLETA ──
    def test_e_rebuildCmpTri_filtra_por_previsao_completa_antes_de_indexar_sarimax_data(self):
        trecho = re.search(r'function rebuildCmpTri\(\).*?\n\}', self.html, re.DOTALL)
        self.assertIsNotNone(trecho)
        corpo = trecho.group(0)
        self.assertIn("estadoTrimestre(s).estado === 'PREVISAO_COMPLETA'", corpo)
        # o filtro tem que vir ANTES de qualquer SARIMAX_DATA.trimestres[...]
        pos_filtro = corpo.index("estadoTrimestre(s).estado === 'PREVISAO_COMPLETA'")
        pos_acesso = corpo.index('SARIMAX_DATA.trimestres[')
        self.assertLess(pos_filtro, pos_acesso,
                         'rebuildCmpTri acessa SARIMAX_DATA.trimestres antes de filtrar por PREVISAO_COMPLETA')

    def test_f_buildCmpTable_so_le_sarimax_data_quando_estado_e_previsao_completa(self):
        trecho = re.search(r'function buildCmpTable\(\).*?\n\}', self.html, re.DOTALL)
        self.assertIsNotNone(trecho)
        corpo = trecho.group(0)
        self.assertIn("const completa = info.estado === 'PREVISAO_COMPLETA'", corpo)
        self.assertIn('ROTULO_INDISP', corpo)
        # as leituras de SARIMAX_DATA.trimestres são condicionadas por `completa`
        self.assertRegex(corpo, r"completa\s*\?\s*Math\.round\(SARIMAX_DATA\.trimestres")

    # ── item 7: CPC_IRI.seasons são trimestres contíguos, desde o mês
    # anterior ao início do horizonte SARIMAX (labels_win) ──
    def test_g_seasons_sao_contiguos_desde_o_mes_anterior_ao_horizonte(self):
        decodificados = [_decode_trimestre_py(s) for s in self.seasons]
        self.assertTrue(all(d is not None for d in decodificados), 'season não decodificável em CPC_IRI.seasons')
        for anterior, atual in zip(decodificados, decodificados[1:]):
            y0, m0 = anterior[0]
            y1, m1 = atual[0]
            m0_abs = y0 * 12 + m0
            m1_abs = y1 * 12 + m1
            self.assertEqual(m1_abs - m0_abs, 1,
                              f'trimestres não contíguos: {anterior} -> {atual}')
        primeiro_mes_lbl = _mes_label_win_py(*decodificados[0][-1])  # último mês do 1º trimestre
        inicio_horizonte = self.labels_win[0]
        m_h, yy_h = int(inicio_horizonte[:2]), int(inicio_horizonte[3:])
        y_h = 2000 + yy_h
        mes_anterior_horizonte = _mes_label_win_py(y_h - 1, 12) if m_h == 1 else _mes_label_win_py(y_h, m_h - 1)
        self.assertEqual(primeiro_mes_lbl, mes_anterior_horizonte,
                          'o 1º trimestre de CPC_IRI.seasons deveria terminar no mês imediatamente '
                          'anterior ao início de SARIMAX_DATA.labels_win (CLAUDE.md armadilha 3)')

    # ── item 8: trimestre declarado completo mas estruturalmente
    # inválido (ex. mean>hi) é rejeitado — nunca sai como PREVISAO_COMPLETA ──
    def test_h_trimestre_dentro_do_horizonte_mas_estruturalmente_invalido_e_invalido(self):
        # Usar um season REAL já classificado PREVISAO_COMPLETA nesta
        # emissão (totalmente dentro de labels_win), para que a
        # checagem estrutural seja realmente exercida (não cair em
        # INDISPONIVEL por chave não reconhecida nem em PARCIAL por
        # estar fora do horizonte) — só os valores mean/lo/hi são
        # substituídos por um trio sintético inválido de propósito.
        completos = [s for s in self.seasons if self.estados[s]['estado'] == 'PREVISAO_COMPLETA']
        if not completos:
            raise unittest.SkipTest('nenhum trimestre PREVISAO_COMPLETA nesta emissão para exercer o teste')
        season_valida = completos[0]
        trimestres_invalidos = {
            sc: {season_valida: {'mean': 500.0, 'lo': 100.0, 'hi': 400.0}}
            for sc in SARIMAX_SCENARIOS_8
        }
        resultado = estado_trimestre_py(season_valida, trimestres_invalidos, self.labels_win)
        self.assertEqual(resultado['estado'], 'INVALIDO',
                          'trimestre com mean>hi dentro do horizonte deveria ser INVALIDO, nunca PREVISAO_COMPLETA')


class ComparativoRenderizacaoTestCase(unittest.TestCase):
    """Cobre as duas correções de renderização encontradas durante a
    investigação da Seção 7: o deslocamento fixo desatualizado em
    rebuildCmpNino() e o tratamento de null em buildCmpTable()."""

    def setUp(self):
        self.html = _html()

    def test_a_deslocamento_fixo_antigo_nao_existe_mais(self):
        self.assertNotIn('Math.min(i+3', self.html)

    def test_b_alinhamento_agora_e_por_rotulo_de_mes(self):
        self.assertIn('nsAsMmYy', self.html)
        self.assertIn('indexOf(lbl)', self.html)

    def test_c_mes_sem_correspondencia_produz_null_nao_ultimo_valor_repetido(self):
        trecho = re.search(r'function rebuildCmpNino\(\).*?\n\}', self.html, re.DOTALL)
        self.assertIsNotNone(trecho)
        corpo = trecho.group(0)
        self.assertIn('i===-1 ? null : i', corpo)

    def test_d_label_iri_media_inclui_emissao_da_trajetoria(self):
        self.assertIn("'IRI média ('+(CPC_IRI._meta.iri_trajetoria_emissao||'?')+')'", self.html)

    def test_e_tabela_comparativo_nao_renderiza_literal_null_pct(self):
        trecho = re.search(r'function buildCmpTable\(\).*?\n\}', self.html, re.DOTALL)
        self.assertIsNotNone(trecho)
        corpo = trecho.group(0)
        self.assertNotIn('${cp.en[i]}%', corpo)
        self.assertNotIn('${ir.en[i]}%', corpo)
        self.assertIn('fmtPct', corpo)

    def test_f_codigo_morto_dom_foi_removido(self):
        trecho = re.search(r'function buildCmpTable\(\).*?\n\}', self.html, re.DOTALL)
        self.assertIsNotNone(trecho)
        self.assertNotIn('const dom', trecho.group(0))

    def test_g_semaforo_sinaliza_trajetoria_separada_da_probabilidade(self):
        trecho = re.search(r'const ruleNote = document\.getElementById.*?\n  \}', self.html, re.DOTALL)
        self.assertIsNotNone(trecho)
        self.assertIn('iri_trajetoria_emissao', trecho.group(0))


class PreservacaoDeModelosCientificosTestCase(unittest.TestCase):
    """Guarda de regressão — REVISADA na Correção 3 (revisão externa,
    3ª rodada, Fase ENSO-AUTO).

    A versão original desta guarda (Fase ENSO-IRI) listava, junto dos
    artefatos científicos de verdade, 4 SCRIPTS OPERACIONAIS de
    ingestão/apresentação (`gerar_relatorio.py`, `fetch_monthly_data.py`,
    `update_indices.py`, `verificar_dashboard.py`). Isso era correto
    NAQUELA fase (nenhum deveria mudar ali), mas errado como guarda
    PERMANENTE: cada um desses 4 scripts já foi alterado, com
    autorização externa explícita, em fases posteriores (ENSO-DADOS,
    ENSO-AUTO) — a guarda antiga comparava sempre contra
    `merge-base(origin/main, HEAD)`, então qualquer branch futura que
    tocasse esses scripts (mesmo autorizada) reprovava este teste para
    sempre, até alguém apagar o teste ou a entrada da lista. Isso é
    "congelamento permanente de scripts operacionais", exatamente o
    que a revisão pediu para evitar — não "proteção de modelo".

    Esta versão protege só o que é de fato científico: o script do
    modelo (`update_dashboard.py` — SARIMAX/XGBoost/EMOS H2) e os
    artefatos de dados que são SAÍDA ou REFERÊNCIA do modelo, nunca
    produzidos por um script de ingestão/automação. Complementado por
    testes de INVARIANTE DE CONTEÚDO (não só de arquivo): o bloco
    `SARIMAX_DATA` e o bloco `BH` embutidos em `docs/index.html` têm
    que continuar byte-a-byte idênticos entre o merge-base e HEAD,
    mesmo quando `docs/index.html` como um todo muda legitimamente
    (ex.: bloco `CPC_IRI`, JS do Comparativo/semáforo) — prova direta
    de que "nenhum resultado de precipitação ou balanço hídrico foi
    recalculado", em vez de inferir isso indiretamente do nome dos
    arquivos tocados.
    """

    ARQUIVOS_CIENTIFICOS = [
        'scripts/update_dashboard.py',    # SARIMAX/XGBoost/EMOS H2 — núcleo do modelo
        'data/scen12_best.csv',           # saída do modelo: cenários/probabilidades
        'data/bh_final.json',             # saída do modelo: balanço hídrico calculado
        'data/fc_results_best.json',      # saída do modelo: projeção de precipitação
        'data/serie_subst.csv',           # série de referência que treina o modelo
    ]

    # ── Fase ENSO-INTEGRIDADE 3A/3A.1 ───────────────────────────────
    # `scripts/update_dashboard.py` ganhou proteção fail-closed contra
    # índices ENSO ausentes/inválidos (`incorporar_fallback_openmeteo`)
    # e passou a registrar proveniência (`import proveniencia_indices`).
    # Isso NÃO é mudança de modelo científico — a função tratada aqui
    # só decide SE um mês novo entra na série via Open-Meteo, nunca
    # como SARIMAX/XGBoost/EMOS H2/solve_bh calculam o que quer que
    # seja. Em vez de tirar o arquivo da lista de intocáveis (o que
    # cegaria esta guarda para qualquer mudança futura nele, científica
    # ou não) ou usar skip/xfail/tolerância, a guarda abaixo compara
    # byte-a-byte SÓ a superfície explicitamente autorizada; qualquer
    # outra diferença no arquivo ainda reprova test_a, exatamente como
    # antes.
    _UD_IMPORT_PERMITIDO = 'import proveniencia_indices as prov\n'
    _UD_FUNC_INICIO = 'def incorporar_fallback_openmeteo'
    _UD_FUNC_FIM_MARCADOR = '\n\n\n# ── Caminhos'

    # Segunda superfície autorizada: a linha que inicializava o PDO
    # ausente com `.fillna(0)` (um 0.0 fabricado, exatamente o que
    # CLAUDE.md "armadilha 6" proíbe) foi trocada por `.ffill()` puro —
    # o NaN residual (só na abertura da série) é removido depois pelo
    # `dropna(subset=[...,'pdo_l23'])` já existente antes desta fase.
    # Aceita as duas formas (antiga/nova) em qualquer ordem, porque a
    # mesma função compara texto de base OU de HEAD indistintamente.
    _UD_PDO_ANTIGO = "d['pdo'] = d['pdo'].ffill().fillna(0)\n"
    _UD_PDO_NOVO = (
        "d['pdo'] = d['pdo'].ffill()   # Fase ENSO-INTEGRIDADE: nunca fillna(0) — um 0.0\n"
        "                               # fabricado seria ENSO-neutro falso; qualquer NaN\n"
        "                               # residual (só a abertura da série, antes de\n"
        "                               # existir qualquer PDO real) é removido abaixo\n"
        "                               # pelo dropna(subset=[...,'pdo_l23']), nunca\n"
        "                               # sobrevive como 0.0 disfarçado de observação.\n"
    )

    # Terceira exceção escopada — Fase ENSO-INTEGRIDADE 3B.8A: o bloco
    # que regenerava `nino_seasons` a partir de TODAY.month a cada
    # execução foi REMOVIDO (não substituído por outra lógica geradora
    # de dado): era a causa raiz do deslocamento de rótulos da
    # trajetória IRI preservada (rótulo avançava com o calendário, os
    # 12 valores por baixo ficavam parados — set/26→nov/26 entre dois
    # ciclos reais, mesmos valores). Vira comentário explicativo, sem
    # nenhum código executável no lugar. Aceita bloco antigo OU já
    # removido, mesma disciplina do PDO acima — nunca assume qual lado
    # (base/HEAD) tem qual forma.
    _UD_NINO_SEASONS_ANTIGO = (
        "# nino_seasons — iniciar no mês atual (igual ao fc_labels)\n"
        "_meses_pt = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']\n"
        "_ns = []\n"
        "_y, _m = TODAY.year, TODAY.month\n"
        "for _ in range(12):\n"
        "    _ns.append(f\"'{_meses_pt[_m-1]}/{str(_y)[2:]}'\")\n"
        "    _m += 1\n"
        "    if _m > 12: _m, _y = 1, _y + 1\n"
        "html = re.sub(r'nino_seasons:\\[[^\\]]+\\]', f'nino_seasons:[{\",\".join(_ns)}]', html)\n"
    )
    _UD_NINO_SEASONS_NOVO = (
        "# nino_seasons/iri_nino_mean/iri_nino_p15/iri_nino_p85 — Fase\n"
        "# ENSO-INTEGRIDADE 3B.8A: este script NUNCA escreve nesses campos.\n"
        "# É a trajetória do IRI, PRESERVADA de uma emissão fixa (ver\n"
        "# CPC_IRI._meta.iri_trajetoria_emissao) — rotular pelo \"mês atual\"\n"
        "# a cada execução (como o código removido aqui fazia) desloca os\n"
        "# rótulos sem mover os valores, quebrando a associação mês↔valor a\n"
        "# cada ciclo (achado real: nino_seasons chegou a avançar de set/26\n"
        "# para nov/26 entre dois ciclos, com os MESMOS 12 valores por baixo).\n"
        "# nino_seasons só pode mudar quando uma nova extração manual da\n"
        "# trajetória IRI atualizar rótulos E valores juntos — nunca aqui.\n"
        "# rebuildCmpNino() (docs/index.html) já alinha por rótulo de mês\n"
        "# contra SARIMAX_DATA.labels_win, então o horizonte SARIMAX pode\n"
        "# avançar livremente sem exigir nenhuma mudança neste bloco.\n"
    )

    @classmethod
    def _nucleo_cientifico_update_dashboard(cls, texto):
        """Devolve o conteúdo de update_dashboard.py com a superfície
        autorizada (o import novo, o corpo de
        incorporar_fallback_openmeteo e a linha do PDO fail-closed)
        removida — o que resta é só o que tem que continuar
        byte-a-byte idêntico. Nunca falha em silêncio: se os
        marcadores não forem encontrados (ex.: alguém renomeou/moveu a
        função, ou a linha do PDO foi alterada de uma terceira forma
        não autorizada), levanta em vez de devolver um resultado que
        pareceria "sem diferença" por engano."""
        sem_import = texto.replace(cls._UD_IMPORT_PERMITIDO, '', 1)

        inicio = sem_import.find(cls._UD_FUNC_INICIO)
        if inicio < 0:
            raise AssertionError(
                f'{cls._UD_FUNC_INICIO!r} não encontrado — marcador da área '
                'autorizada mudou; revisar esta guarda antes de confiar nela')
        fim = sem_import.find(cls._UD_FUNC_FIM_MARCADOR, inicio)
        if fim < 0:
            raise AssertionError(
                f'{cls._UD_FUNC_FIM_MARCADOR!r} não encontrado após o início da função — '
                'marcador da área autorizada mudou; revisar esta guarda antes de confiar nela')
        sem_funcao = sem_import[:inicio] + sem_import[fim:]

        if cls._UD_PDO_ANTIGO in sem_funcao:
            sem_pdo = sem_funcao.replace(cls._UD_PDO_ANTIGO, '', 1)
        elif cls._UD_PDO_NOVO in sem_funcao:
            sem_pdo = sem_funcao.replace(cls._UD_PDO_NOVO, '', 1)
        else:
            raise AssertionError(
                'nem a forma antiga (.fillna(0)) nem a nova (.ffill() fail-closed) da '
                "linha do PDO foram encontradas — marcador da área autorizada mudou; "
                'revisar esta guarda antes de confiar nela')

        if cls._UD_NINO_SEASONS_ANTIGO in sem_pdo:
            sem_nino_seasons = sem_pdo.replace(cls._UD_NINO_SEASONS_ANTIGO, '', 1)
        elif cls._UD_NINO_SEASONS_NOVO in sem_pdo:
            sem_nino_seasons = sem_pdo.replace(cls._UD_NINO_SEASONS_NOVO, '', 1)
        else:
            raise AssertionError(
                'nem o bloco antigo que regenerava nino_seasons por TODAY.month nem o '
                'comentário novo (3B.8A) que o substitui foram encontrados — marcador '
                'da área autorizada mudou; revisar esta guarda antes de confiar nela')

        return sem_nino_seasons

    # ── Fase ENSO-INTEGRIDADE 3B.0 ──────────────────────────────────
    # Segunda exceção escopada, desta vez em `data/serie_subst.csv`
    # (não em código): a correção histórica de TSA autorizada altera
    # só julho/2026 (0.20→0.12) e agosto/2026 (0.20→0.42) — as mesmas
    # duas células de `corrigir_indices_historicos.PLANO_BASE`, fonte
    # única (nunca um valor duplicado aqui). Em vez de tirar o arquivo
    # da lista ARQUIVOS_CIENTIFICOS (o que cegaria esta guarda para
    # qualquer mudança futura nele) ou comparar só nome/presença de
    # data, a verificação abaixo faz comparação ESTRUTURAL real
    # (célula a célula, todas as colunas, todos os meses) e levanta
    # para qualquer diferença fora dessas duas células exatas —
    # inclusão/exclusão/duplicação de mês, mudança de coluna (prec,
    # nino34, pdo, date, fonte) ou valor que não bata com o plano.
    _TSA_SERIE_SUBST_AUTORIZADAS = {
        (c['ano'], c['mes']): (c['valor_antigo_esperado'], c['valor_novo'])
        for c in cih.PLANO_BASE if c['arquivo'] == 'serie_subst.csv'
    }

    # ── Fase localização-envelope (claude/fix-localizacao-envelope) ─
    # Terceira exceção escopada em serie_subst.csv, agora na coluna
    # `prec`: FAZENDAS_LAT/FAZENDAS_LON (ver CLAUDE.md armadilha 10)
    # era um ponto a ~230km do envelope real das fazendas — 9 dos 550
    # meses (todos de 2026) tinham sido buscados com esse ponto errado
    # e foram reprocessados com buscar_prec_chirps/buscar_prec_openmeteo
    # já corrigidas. Mesma disciplina da exceção de TSA acima:
    # comparação estrutural real, valor exato (não blanket "qualquer
    # prec de 2026 pode mudar"). Fonte dos valores: tabela da seção 3
    # de docs/correcao-localizacao.md.
    _LOCALIZACAO_SERIE_SUBST_AUTORIZADAS = {
        (2026, 1): (205.1, 212.1),
        (2026, 2): (280.7, 300.9),
        (2026, 3): (268.7, 354.8),
        (2026, 4): (369.3, 255.8),
        (2026, 5): (15.3, 74.5),
        (2026, 6): (6.5, 14.0),
        (2026, 7): (12.7, 9.1),
        (2026, 9): (37.9, 25.9),
        (2026, 10): (80.8, 60.4),
    }

    @staticmethod
    def _linhas_serie_subst(texto):
        """Parseia o texto CSV de serie_subst.csv em
        {(ano,mes): {coluna: valor}}. Levanta se encontrar (ano,mes)
        duplicado — nunca silencia uma chave repetida tratando-a como
        'a última ganha'."""
        linhas = {}
        for row in csv.DictReader(io.StringIO(texto)):
            chave = (int(row['ano']), int(row['mes']))
            if chave in linhas:
                raise AssertionError(f'ano/mes duplicado em serie_subst.csv: {chave}')
            linhas[chave] = row
        return linhas

    @classmethod
    def _diferencas_serie_subst(cls, texto_base, texto_head):
        """Compara linha a linha (todas as colunas) entre base e
        HEAD. Meses incluídos/excluídos ou colunas divergentes
        levantam direto (nunca uma lista de diferenças que mascare
        isso como só mais uma célula mudada)."""
        linhas_base = cls._linhas_serie_subst(texto_base)
        linhas_head = cls._linhas_serie_subst(texto_head)
        chaves_base, chaves_head = set(linhas_base), set(linhas_head)
        if chaves_base != chaves_head:
            incluidas, excluidas = chaves_head - chaves_base, chaves_base - chaves_head
            raise AssertionError(
                f'conjunto de meses de serie_subst.csv mudou (incluído(s)={sorted(incluidas)}, '
                f'excluído(s)={sorted(excluidas)}) — correção histórica nunca adiciona/remove mês')
        diffs = []
        for chave in chaves_base:
            linha_base, linha_head = linhas_base[chave], linhas_head[chave]
            if set(linha_base) != set(linha_head):
                raise AssertionError(f'colunas de serie_subst.csv mudaram em {chave}')
            for coluna in linha_base:
                if linha_base[coluna] != linha_head[coluna]:
                    diffs.append({'chave': chave, 'coluna': coluna,
                                   'valor_antigo': linha_base[coluna], 'valor_novo': linha_head[coluna]})
        return diffs

    @classmethod
    def _nucleo_cientifico_serie_subst(cls, texto_base, texto_head):
        """Levanta (nunca devolve silenciosamente 'sem diferença')
        se o diff entre texto_base e texto_head contiver QUALQUER
        célula fora das autorizadas (TSA de jul/ago-2026, OU prec dos
        9 meses de 2026 da correção de localização), ou com valor
        antigo/novo que não bata exatamente com o plano fechado de
        cada uma."""
        diffs = cls._diferencas_serie_subst(texto_base, texto_head)
        nao_autorizados = []
        for d in diffs:
            chave, coluna = d['chave'], d['coluna']
            if coluna == 'tsa':
                esperado = cls._TSA_SERIE_SUBST_AUTORIZADAS.get(chave)
            elif coluna == 'prec':
                esperado = cls._LOCALIZACAO_SERIE_SUBST_AUTORIZADAS.get(chave)
            else:
                esperado = None
            if esperado is None:
                nao_autorizados.append(d)
                continue
            esperado_antigo, esperado_novo = esperado
            try:
                bate = (abs(float(d['valor_antigo']) - esperado_antigo) < 1e-9 and
                        abs(float(d['valor_novo']) - esperado_novo) < 1e-9)
            except (TypeError, ValueError):
                bate = False
            if not bate:
                nao_autorizados.append(d)
        if nao_autorizados:
            raise AssertionError(
                f'serie_subst.csv mudou fora das correções autorizadas (TSA de '
                f'jul/ago-2026, plano fechado; prec de 9 meses de 2026, correção do '
                f'ponto de localização, CLAUDE.md armadilha 10): {nao_autorizados}')

    @classmethod
    def setUpClass(cls):
        try:
            cls.base = subprocess.run(
                ['git', 'merge-base', 'origin/main', 'HEAD'],
                cwd=ROOT, capture_output=True, text=True, check=True,
            ).stdout.strip()
        except Exception:
            raise unittest.SkipTest('não foi possível determinar o merge-base com origin/main')

    def test_a_nenhum_arquivo_cientifico_ou_de_dados_de_referencia_foi_alterado(self):
        resultado = subprocess.run(
            ['git', 'diff', '--name-only', self.base, '--'] + self.ARQUIVOS_CIENTIFICOS,
            cwd=ROOT, capture_output=True, text=True,
        )
        alterados = [l for l in resultado.stdout.splitlines() if l.strip()]
        restantes = list(alterados)

        # scripts/update_dashboard.py pode aparecer como "alterado" por
        # causa só da superfície autorizada (ENSO-INTEGRIDADE 3A/3A.1) —
        # nesse caso, confirmar que o NÚCLEO científico do arquivo segue
        # byte-a-byte idêntico antes de tirá-lo da lista de reprovados.
        if 'scripts/update_dashboard.py' in restantes:
            base_txt = self._ler_arquivo_na_revisao(self.base, 'scripts/update_dashboard.py')
            head_txt = self._ler_arquivo_na_revisao('HEAD', 'scripts/update_dashboard.py')
            self.assertIsNotNone(base_txt, 'não foi possível ler update_dashboard.py no merge-base')
            self.assertIsNotNone(head_txt, 'não foi possível ler update_dashboard.py em HEAD')
            nucleo_base = self._nucleo_cientifico_update_dashboard(base_txt)
            nucleo_head = self._nucleo_cientifico_update_dashboard(head_txt)
            self.assertEqual(
                nucleo_base, nucleo_head,
                'scripts/update_dashboard.py mudou FORA da superfície autorizada '
                '(import proveniencia_indices + incorporar_fallback_openmeteo + '
                'linha fail-closed do PDO) — isso é alteração de modelo científico, '
                'não de validação/fallback')
            restantes.remove('scripts/update_dashboard.py')

        # data/serie_subst.csv pode aparecer como "alterado" só pela
        # correção histórica de TSA autorizada (ENSO-INTEGRIDADE
        # 3B.0/3B) — mesma disciplina: comparação estrutural real do
        # conteúdo, nunca remoção do arquivo da lista de intocáveis.
        if 'data/serie_subst.csv' in restantes:
            base_txt = self._ler_arquivo_na_revisao(self.base, 'data/serie_subst.csv')
            head_txt = self._ler_arquivo_na_revisao('HEAD', 'data/serie_subst.csv')
            self.assertIsNotNone(base_txt, 'não foi possível ler serie_subst.csv no merge-base')
            self.assertIsNotNone(head_txt, 'não foi possível ler serie_subst.csv em HEAD')
            self._nucleo_cientifico_serie_subst(base_txt, head_txt)  # levanta se não autorizado
            restantes.remove('data/serie_subst.csv')

        # data/bh_final.json, data/fc_results_best.json e
        # data/scen12_best.csv (Fase localização-envelope) podem
        # aparecer como "alterados" quando são consequência DIRETA da
        # correção de dado de entrada já autorizada em
        # serie_subst.csv — são saída determinística de
        # update_dashboard.py sobre a série corrigida, nunca uma
        # mudança de modelo em si. Só sai da lista de reprovados
        # quando essa condição estreita (dado autorizado E núcleo do
        # modelo intocado) é verdadeira; qualquer outra causa continua
        # reprovando, exatamente como antes.
        _SAIDAS_DERIVADAS_DE_SERIE_SUBST = {
            'data/bh_final.json', 'data/fc_results_best.json', 'data/scen12_best.csv',
        }
        saidas_afetadas = _SAIDAS_DERIVADAS_DE_SERIE_SUBST & set(restantes)
        if saidas_afetadas and self._apenas_correcao_de_dado_autorizada_sem_mudanca_de_modelo():
            for nome in saidas_afetadas:
                restantes.remove(nome)

        self.assertEqual(restantes, [], f'arquivo(s) científico(s)/de referência foram alterados: {restantes}')

    def _ler_arquivo_na_revisao(self, ref, caminho):
        resultado = subprocess.run(
            ['git', 'show', f'{ref}:{caminho}'],
            cwd=ROOT, capture_output=True, text=True,
        )
        return resultado.stdout if resultado.returncode == 0 else None

    def _apenas_correcao_de_dado_autorizada_sem_mudanca_de_modelo(self):
        """True só se (a) data/serie_subst.csv mudou e essa mudança é
        EXATAMENTE uma das correções já autorizadas (TSA ou
        localização — mesmo mecanismo de test_a) e (b) o núcleo
        científico de scripts/update_dashboard.py está byte-idêntico
        entre base e HEAD. Nesse caso, e só nesse caso, a única causa
        possível de SARIMAX_DATA/BH divergirem é o dado de ENTRADA
        corrigido (não o modelo) — consequência esperada e correta,
        não uma regressão. Usado só por test_b/test_c para decidir se
        a exigência de byte-identidade pode ser relaxada NESTE caso
        específico; qualquer outra causa de divergência continua
        reprovando os dois testes, exatamente como antes."""
        serie_base = self._ler_arquivo_na_revisao(self.base, 'data/serie_subst.csv')
        serie_head = self._ler_arquivo_na_revisao('HEAD', 'data/serie_subst.csv')
        if serie_base is None or serie_head is None or serie_base == serie_head:
            return False
        try:
            self._nucleo_cientifico_serie_subst(serie_base, serie_head)
        except AssertionError:
            return False

        ud_base = self._ler_arquivo_na_revisao(self.base, 'scripts/update_dashboard.py')
        ud_head = self._ler_arquivo_na_revisao('HEAD', 'scripts/update_dashboard.py')
        if ud_base is None or ud_head is None:
            return False
        if ud_base == ud_head:
            return True
        try:
            nucleo_base = self._nucleo_cientifico_update_dashboard(ud_base)
            nucleo_head = self._nucleo_cientifico_update_dashboard(ud_head)
        except AssertionError:
            return False
        return nucleo_base == nucleo_head

    def test_b_bloco_sarimax_data_embutido_no_html_e_byte_identico(self):
        """Invariante de CONTEÚDO, não só de arquivo inteiro:
        `docs/index.html` muda legitimamente nesta fase (bloco
        `CPC_IRI`, JS do Comparativo) — o que nunca pode mudar é o
        bloco `SARIMAX_DATA` dentro dele, gerado só por
        `update_dashboard.py` (nunca por scripts desta fase), EXCETO
        quando a única causa é uma correção de dado de entrada já
        autorizada em serie_subst.csv (ver
        _apenas_correcao_de_dado_autorizada_sem_mudanca_de_modelo) —
        nesse caso SARIMAX_DATA mudar é o esperado, não uma regressão."""
        def bloco(ref):
            conteudo = self._ler_arquivo_na_revisao(ref, 'docs/index.html')
            if conteudo is None:
                return None
            m = re.search(r'const SARIMAX_DATA\s*=\s*\{.*?\};\n', conteudo, re.DOTALL)
            return m.group(0) if m else None

        bloco_base, bloco_head = bloco(self.base), bloco('HEAD')
        if bloco_base is None or bloco_head is None:
            self.skipTest('SARIMAX_DATA não encontrado em uma das revisões')
        if bloco_base == bloco_head:
            return
        if self._apenas_correcao_de_dado_autorizada_sem_mudanca_de_modelo():
            return
        self.assertEqual(bloco_base, bloco_head,
                          'SARIMAX_DATA mudou — nenhuma fase de ingestão/automação deveria '
                          'alterar a saída do modelo SARIMAX/XGBoost')

    def test_c_bloco_balanco_hidrico_bh_e_byte_identico(self):
        """Mesmo princípio para `const BH = {...}` (balanço hídrico
        calculado) — verificação direta pedida: 'nenhum resultado de
        precipitação ou balanço hídrico foi recalculado', com a mesma
        exceção estreita de test_b para correção de dado de entrada
        já autorizada."""
        def bloco(ref):
            conteudo = self._ler_arquivo_na_revisao(ref, 'docs/index.html')
            if conteudo is None:
                return None
            ini = conteudo.find('const BH = {')
            fim = conteudo.find('\nconst SC_COL = {', ini)
            if ini < 0 or fim < 0:
                return None
            return conteudo[ini:fim]

        bloco_base, bloco_head = bloco(self.base), bloco('HEAD')
        if bloco_base is None or bloco_head is None:
            self.skipTest('bloco BH não encontrado em uma das revisões')
        if bloco_base == bloco_head:
            return
        if self._apenas_correcao_de_dado_autorizada_sem_mudanca_de_modelo():
            return
        self.assertEqual(bloco_base, bloco_head,
                          'bloco BH (balanço hídrico) mudou — nenhuma fase de ingestão '
                          'deveria recalculá-lo')

    def test_d_scripts_operacionais_podem_mudar_quando_autorizado(self):
        """Contraste explícito com a guarda antiga: scripts de
        ingestão/apresentação NÃO estão na lista de intocáveis — esta
        fase (ENSO-AUTO) os altera com autorização explícita, e isso
        é esperado, não uma regressão. Este teste documenta a decisão,
        não afirma que eles mudaram (podem ou não, dependendo da
        fase) — só confirma que a guarda não os bloqueia."""
        scripts_operacionais = [
            'scripts/gerar_relatorio.py',
            'scripts/fetch_monthly_data.py',
            'scripts/update_indices.py',
            'scripts/verificar_dashboard.py',
        ]
        self.assertTrue(
            set(scripts_operacionais).isdisjoint(self.ARQUIVOS_CIENTIFICOS),
            'scripts operacionais nunca devem entrar na lista de arquivos científicos')

    # ── Regressão da superfície autorizada (ENSO-INTEGRIDADE 3A.1) ──
    # Os testes abaixo não tocam git nem o arquivo real — são testes
    # unitários puros de `_nucleo_cientifico_update_dashboard`, com
    # texto sintético, para provar que a exceção introduzida em test_a
    # é estreita: cobre exatamente o que foi autorizado (import +
    # incorporar_fallback_openmeteo + a linha fail-closed do PDO) e
    # nada além disso.

    _TEXTO_SINTETICO_BASE = (
        "import os\n"
        "from pathlib import Path\n"
        "\n"
        "def incorporar_fallback_openmeteo(serie, data_path):\n"
        "    return serie\n"
        "\n"
        "\n"
        "# ── Caminhos ──\n"
        "def solve_bh(prec_jul, etp_jul):\n"
        "    return prec_jul - etp_jul\n"
        "\n"
        "d['pdo'] = d['pdo'].ffill().fillna(0)\n"
        "def gtsa(p):\n"
        "    return p\n"
        "\n"
        "# nino_seasons — iniciar no mês atual (igual ao fc_labels)\n"
        "_meses_pt = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']\n"
        "_ns = []\n"
        "_y, _m = TODAY.year, TODAY.month\n"
        "for _ in range(12):\n"
        "    _ns.append(f\"'{_meses_pt[_m-1]}/{str(_y)[2:]}'\")\n"
        "    _m += 1\n"
        "    if _m > 12: _m, _y = 1, _y + 1\n"
        "html = re.sub(r'nino_seasons:\\[[^\\]]+\\]', f'nino_seasons:[{\",\".join(_ns)}]', html)\n"
    )

    def test_e_mudanca_so_na_area_permitida_nao_e_sinalizada(self):
        """Positivo: alterar só o import autorizado, o corpo de
        incorporar_fallback_openmeteo e a linha do PDO (o que
        ENSO-INTEGRIDADE 3A/3A.1 de fato fez) não deve sobrar
        diferença no núcleo científico — é exatamente o caso que
        permite test_a destravar sem mascarar nada."""
        texto_modificado = self._TEXTO_SINTETICO_BASE.replace(
            "import os\nfrom pathlib import Path\n",
            "import os\nfrom pathlib import Path\nimport proveniencia_indices as prov\n",
        ).replace(
            "def incorporar_fallback_openmeteo(serie, data_path):\n    return serie\n",
            "def incorporar_fallback_openmeteo(serie, data_path):\n"
            "    if serie is None:\n"
            "        raise ValueError('fail-closed')\n"
            "    return serie\n",
        ).replace(self._UD_PDO_ANTIGO, self._UD_PDO_NOVO)
        nucleo_base = self._nucleo_cientifico_update_dashboard(self._TEXTO_SINTETICO_BASE)
        nucleo_mod = self._nucleo_cientifico_update_dashboard(texto_modificado)
        self.assertEqual(nucleo_base, nucleo_mod)

    def test_f_mudanca_fora_da_area_permitida_e_detectada(self):
        """Negativo: uma alteração em código científico de verdade
        (aqui, solve_bh — fora da área autorizada) tem que continuar
        sendo detectada pela comparação de núcleo, mesmo que o import
        de proveniência e a mudança autorizada do PDO também estejam
        presentes. Prova que a exceção de test_a não abre brecha para
        mudanças científicas indevidas passarem disfarçadas de 'só
        validação/fallback'."""
        texto_com_mudancas_permitidas = self._TEXTO_SINTETICO_BASE.replace(
            "import os\nfrom pathlib import Path\n",
            "import os\nfrom pathlib import Path\nimport proveniencia_indices as prov\n",
        ).replace(self._UD_PDO_ANTIGO, self._UD_PDO_NOVO)
        texto_com_bh_tambem_alterado = texto_com_mudancas_permitidas.replace(
            "def solve_bh(prec_jul, etp_jul):\n    return prec_jul - etp_jul\n",
            "def solve_bh(prec_jul, etp_jul):\n    return (prec_jul - etp_jul) * 0.9\n",
        )
        nucleo_base = self._nucleo_cientifico_update_dashboard(self._TEXTO_SINTETICO_BASE)
        nucleo_alterado = self._nucleo_cientifico_update_dashboard(texto_com_bh_tambem_alterado)
        self.assertNotEqual(
            nucleo_base, nucleo_alterado,
            'uma mudança em solve_bh (núcleo científico) deveria ter sido detectada')

    def test_g_terceira_forma_nao_autorizada_da_linha_pdo_e_detectada(self):
        """Negativo específico para a segunda superfície autorizada:
        uma TERCEIRA forma da linha do PDO (nem `.fillna(0)` nem
        `.ffill()` fail-closed — ex.: alguém trocasse por uma
        constante arbitrária) não é reconhecida por nenhum dos dois
        marcadores, então tem que levantar em vez de ser tratada como
        'sem diferença'."""
        texto_terceira_forma = self._TEXTO_SINTETICO_BASE.replace(
            self._UD_PDO_ANTIGO, "d['pdo'] = d['pdo'].fillna(-99)\n")
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_update_dashboard(texto_terceira_forma)

    def test_h_marcadores_ausentes_levantam_em_vez_de_mascarar(self):
        """Se os marcadores da área autorizada não forem encontrados
        (ex.: a função foi renomeada/movida), a comparação tem que
        levantar — nunca devolver silenciosamente 'sem diferença'."""
        texto_sem_funcao = "import os\nfrom pathlib import Path\n# nada aqui\n"
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_update_dashboard(texto_sem_funcao)

    # ── Regressão da exceção de serie_subst.csv (ENSO-INTEGRIDADE
    # 3B.0) — testes unitários puros de _nucleo_cientifico_serie_subst,
    # com texto sintético, nunca git/arquivo real. Mesma disciplina
    # dos testes e/f/g/h acima: provar que a exceção é estreita.

    _COLUNAS_SERIE_SUBST = ['ano', 'mes', 'prec', 'nino34', 'tsa', 'pdo', 'date', 'fonte']
    _LINHAS_SINTETICAS_SERIE_SUBST_BASE = [
        {'ano': '2026', 'mes': '6', 'prec': '10.5', 'nino34': '1.0', 'tsa': '0.10',
         'pdo': '0.50', 'date': '2026-06-01', 'fonte': 'CHIRPS'},
        {'ano': '2026', 'mes': '7', 'prec': '12.7', 'nino34': '1.1', 'tsa': '0.20',
         'pdo': '0.55', 'date': '2026-07-01', 'fonte': 'CHIRPS'},
        {'ano': '2026', 'mes': '8', 'prec': '10.4', 'nino34': '1.2', 'tsa': '0.20',
         'pdo': '0.60', 'date': '2026-08-01', 'fonte': 'CHIRPS'},
        {'ano': '2026', 'mes': '9', 'prec': '41.7', 'nino34': '1.3', 'tsa': '0.12',
         'pdo': '0.65', 'date': '2026-09-01', 'fonte': 'CHIRPS'},
    ]

    @classmethod
    def _montar_csv_serie_subst(cls, linhas):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cls._COLUNAS_SERIE_SUBST)
        w.writeheader()
        for linha in linhas:
            w.writerow(linha)
        return buf.getvalue()

    @classmethod
    def _texto_base_serie_subst(cls):
        return cls._montar_csv_serie_subst(cls._LINHAS_SINTETICAS_SERIE_SUBST_BASE)

    @classmethod
    def _texto_serie_subst_com_mudanca(cls, mudancas_por_mes):
        """mudancas_por_mes: {mes: {coluna: valor_novo}} — devolve o
        texto CSV com só essas células alteradas em relação à base
        sintética."""
        linhas = [dict(l) for l in cls._LINHAS_SINTETICAS_SERIE_SUBST_BASE]
        for linha in linhas:
            mudancas = mudancas_por_mes.get(int(linha['mes']))
            if mudancas:
                linha.update({k: str(v) for k, v in mudancas.items()})
        return cls._montar_csv_serie_subst(linhas)

    def test_i_jul_ago_tsa_autorizadas_aprovado(self):
        """Positivo: a correção exata do plano (jul 0.20->0.12, ago
        0.20->0.42) não levanta — é exatamente o caso autorizado."""
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({7: {'tsa': '0.12'}, 8: {'tsa': '0.42'}})
        self._nucleo_cientifico_serie_subst(base, head)  # não deve levantar

    def test_j_tsa_em_outro_mes_e_reprovada(self):
        """Negativo: TSA de set/2026 não está autorizada em
        serie_subst.csv (só em master_monthly.csv, plano separado)."""
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({9: {'tsa': '0.57'}})
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_k_alteracao_de_precipitacao_e_reprovada(self):
        """Negativo: mesmo com a TSA de julho correta, mudar `prec`
        no mesmo mês continua reprovando."""
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({7: {'tsa': '0.12', 'prec': '99.9'}})
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_l_alteracao_de_nino34_ou_pdo_e_reprovada(self):
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({8: {'tsa': '0.42', 'pdo': '9.99'}})
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_m_inclusao_de_mes_e_reprovada(self):
        base = self._texto_base_serie_subst()
        linhas = [dict(l) for l in self._LINHAS_SINTETICAS_SERIE_SUBST_BASE]
        linhas.append({'ano': '2026', 'mes': '10', 'prec': '0.0', 'nino34': '1.4',
                        'tsa': '0.57', 'pdo': '0.65', 'date': '2026-10-01', 'fonte': 'CHIRPS'})
        head = self._montar_csv_serie_subst(linhas)
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_n_exclusao_de_mes_e_reprovada(self):
        base = self._texto_base_serie_subst()
        linhas = [dict(l) for l in self._LINHAS_SINTETICAS_SERIE_SUBST_BASE if l['mes'] != '6']
        head = self._montar_csv_serie_subst(linhas)
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_o_duplicacao_de_mes_e_reprovada(self):
        base = self._texto_base_serie_subst()
        linhas = [dict(l) for l in self._LINHAS_SINTETICAS_SERIE_SUBST_BASE]
        linhas.append(dict(linhas[1]))  # duplica a linha de julho/2026
        head = self._montar_csv_serie_subst(linhas)
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_p_mudanca_de_fonte_ou_data_e_reprovada(self):
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({7: {'tsa': '0.12', 'fonte': 'CHC-Preliminar'}})
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_r_correcao_de_localizacao_prec_autorizada_aprovada(self):
        """Positivo: a correção exata de prec de jul/2026 (12.7->9.1,
        ver _LOCALIZACAO_SERIE_SUBST_AUTORIZADAS) não levanta — mesmo
        mecanismo de test_i, agora para a coluna prec."""
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({7: {'prec': '9.1'}})
        self._nucleo_cientifico_serie_subst(base, head)  # não deve levantar

    def test_s_prec_com_valor_errado_no_mes_autorizado_e_reprovada(self):
        """Negativo: jul/2026 está na lista de meses autorizados para
        prec, mas só com o par exato (12.7->9.1) do plano fechado —
        um valor antigo/novo diferente no mesmo mês ainda reprova."""
        base = self._texto_base_serie_subst()
        head = self._texto_serie_subst_com_mudanca({7: {'prec': '50.0'}})
        with self.assertRaises(AssertionError):
            self._nucleo_cientifico_serie_subst(base, head)

    def test_q_sem_alteracao_nao_levanta(self):
        """Histórico sem alteração: comportamento original preservado
        — texto idêntico nunca levanta."""
        base = self._texto_base_serie_subst()
        self._nucleo_cientifico_serie_subst(base, base)


if __name__ == '__main__':
    unittest.main()
