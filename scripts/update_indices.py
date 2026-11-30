#!/usr/bin/env python3
"""
update_indices.py — Atualização automática de índices oceânicos
Sinobras Florestal · executado todo dia 21 às 13h BRT pelo GitHub Actions

Fontes PSL/NOAA (públicas, sem autenticação):
  CPC sstoi.indices  : https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices
  PSL nina34.data    : https://psl.noaa.gov/data/correlation/nina34.data
  PSL tsa.data       : https://psl.noaa.gov/data/correlation/tsa.data
  CPC wksst9120.for  : https://www.cpc.ncep.noaa.gov/data/indices/wksst9120.for
  CPC RONI.ascii.txt : https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt

Também roda no cron semanal/mensal-início (.github/workflows/indices_semanal.yml)
— ver CLAUDE.md armadilha 9 para a distinção RONI vs. ONI-aprox e o
motivo de não ter automatizado subsuperfície equatorial nem os
indicadores atmosféricos (SOI/ventos/convecção): a CPC publica esses
como ascii MENSAL (não semanal — confirmado no Readme.index.shtml,
"updated around the 10th of each month"), e subsuperfície só existe
como figura, sem ascii algum.
"""

import re, sys, shutil
import hashlib
import html as html_mod
import json
import math
import os
from pathlib import Path
from datetime import date, datetime
import urllib.request
import pandas as pd

import proveniencia_indices as prov
import roni_historico as roni_hist

ROOT      = Path(__file__).parent.parent
DASHBOARD = ROOT / 'docs' / 'index.html'
MISSING   = -999.9

HEADERS = {
    'User-Agent': 'sinobras-clima/1.0 (github-actions)',
    'Accept'    : 'text/plain, */*',
}

# ══════════════════════════════════════════════════════
# DOWNLOAD
# ══════════════════════════════════════════════════════
def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', errors='replace')


# ══════════════════════════════════════════════════════
# PARSERS
# ══════════════════════════════════════════════════════
def parse_sstoi(text):
    """
    CPC sstoi.indices — colunas fixas:
    YR MON NINO1+2 ANOM NINO3 ANOM NINO4 ANOM NINO3.4 ANOM34
    Retorna {(ano, mes): nino34_anomalia}
    """
    data = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 10:
            continue
        try:
            y, m = int(parts[0]), int(parts[1])
            v = float(parts[9])          # ANOM34
            # anomalia do Niño 3.4 nunca passa de ~3°C — abs(v) > 5 indica
            # coluna errada (ex.: SST absoluta em vez de anomalia)
            if 1950 <= y <= 2030 and abs(v - MISSING) > 1 and abs(v) <= 5:
                data[(y, m)] = round(v, 2)
        except (ValueError, IndexError):
            pass
    return data


# Sentinelas de dado ausente conhecidas nos arquivos de correlação do
# PSL — cada arquivo usa a sua própria convenção (ex.: tsa.data usa
# -99.99, pdo.data usa -9.90). Descartadas explicitamente por valor E
# pelo limite físico abaixo: a lista fixa sozinha é frágil — um
# sentinela novo dentro da faixa física passaria batido.
PSL_SENTINELS = (-99.99, -9.99, -9.90, -999.9)


def parse_psl_anual(text):
    """
    PSL nina34.data / tsa.data / pdo.data — formato real:
        anoIni anoFim         ← linha de cabeçalho (2 tokens, ignorada)
        YYYY v1 v2 ... v12    ← ano e os 12 valores mensais NA MESMA linha
    Descarta sentinelas de ausência conhecidas (PSL_SENTINELS) e, como
    segunda barreira, qualquer valor com abs(v) > 5 (anomalia física
    nunca chega nessa magnitude — pega sentinelas ainda não catalogadas).
    Retorna {(ano, mes): valor}
    """
    data = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 13:
            continue
        try:
            y = int(parts[0])
        except ValueError:
            continue
        if not (1900 <= y <= 2100):
            continue
        for m, vs in enumerate(parts[1:13], start=1):
            try:
                v = float(vs)
            except ValueError:
                continue
            if any(abs(v - s) < 0.01 for s in PSL_SENTINELS):
                continue
            if abs(v) > 5:
                continue
            data[(y, m)] = round(v, 2)
    return data


WKSST_REGIOES = ['nino12', 'nino3', 'nino34', 'nino4']
# Cada região ocupa um bloco de 8 caracteres: SST nos 4 primeiros,
# anomalia nos 4 seguintes — ver parse_wksst() para o motivo de usar
# posição fixa em vez de split().
_WKSST_COLS = [(15, 23), (28, 36), (41, 49), (54, 62)]


def parse_wksst(text):
    """
    CPC wksst9120.for — layout de COLUNA FIXA (FORTRAN), não separado de
    forma confiável por espaço. Testado ao vivo contra as 2.349 linhas
    de dado do arquivo (1981–2026): quando a anomalia é negativa, o
    layout gruda o sinal direto no número anterior, sem espaço —
    "20.6-0.1" é SST=20.6, anomalia=-0.1, não dois tokens.
    `line.split()` conta 5 tokens nessa linha (data + 4 blocos colados)
    em vez dos 9 esperados (data + 4×[SST,ANOM]) — e o parser antigo
    (`if len(parts) < 9: continue`) pulava a linha inteira. Isso não é
    hipotético: **73,6% das 2.349 linhas do arquivo têm essa
    concatenação em pelo menos uma das 4 regiões** (qualquer década com
    La Niña/anomalia negativa). Efeito em produção: sempre que a semana
    mais recente tivesse qualquer anomalia negativa em qualquer uma das
    4 regiões, a linha era pulada silenciosamente e a função devolvia o
    último valor de semanas atrás — sem aviso, sem erro, só um número
    desatualizado.

    Corrigido com slicing de coluna fixa (validado sem falha nas 2.349
    linhas): data em [1:10], cada região em `_WKSST_COLS` — bloco de 8
    chars, [0:4]=SST, [4:8]=anomalia (funciona com ou sem espaço, já
    que a posição não muda).

    Retorna (label_str, {regiao: {'sst': float, 'anom': float}, ...})
    do registro mais recente com as 4 regiões válidas, ou (None, None).
    """
    ultimo_lbl, ultimo_dados = None, None
    for line in text.splitlines():
        if len(line) < 62:
            continue
        data_str = line[1:10]
        try:
            datetime.strptime(data_str, '%d%b%Y')  # valida data
        except ValueError:
            continue

        dados, valido = {}, True
        for nome, (ini, fim) in zip(WKSST_REGIOES, _WKSST_COLS):
            bloco = line[ini:fim]
            try:
                sst  = float(bloco[0:4])
                anom = float(bloco[4:8])
            except ValueError:
                valido = False
                break
            # anomalia nunca passa de ~5°C e SST do Pacífico equatorial
            # nunca sai de 15-35°C — barreira física contra coluna
            # errada ou linha malformada (mesmo padrão dos outros
            # parsers do projeto).
            if abs(anom) > 5 or not (15 <= sst <= 35):
                valido = False
                break
            dados[nome] = {'sst': sst, 'anom': round(anom, 2)}

        if valido:
            ultimo_lbl, ultimo_dados = data_str, dados

    return ultimo_lbl, ultimo_dados


RONI_URL = 'https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt'

# ══════════════════════════════════════════════════════
# CPC — probabilidades de fase ENSO por trimestre
# ══════════════════════════════════════════════════════
# Fase ENSO-DADOS (auditoria 15/10/2026): até aqui, CPC_IRI.cpc (as
# probabilidades por trimestre que alimentam a aba Comparativo) era
# 100% curado à mão — CLAUDE.md armadilha 4 documentava que "o CPC só
# publica figura" para essa tabela. Investigação ao vivo (15/10/2026)
# encontrou que esta página ESPECÍFICA publica a tabela em HTML real
# (não figura, não precisa de OCR), com uma linha <tr> por trimestre e
# 3 <td> em ordem fixa (La Niña, Neutro, El Niño) — confirmado
# estruturalmente contra o HTML bruto antes de escrever este parser,
# nunca assumido. Fonte DIFERENTE do ENSO Diagnostic Discussion (que
# continua prosa/figura, sem parser — lembrete_cpc_thursday.yml
# continua existindo pra essa parte). Mantido só pra esta tabela
# específica; o resto do CPC_IRI (status textual, synopsis, narrativa)
# continua manual.
CPC_PROBABILIDADES_URL = 'https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso/roni/probabilities/'
# Duas etapas deliberadas — NUNCA um regex só cruzando `<tr>`: um regex
# único com `.*?` entre o fechamento de <abbr> e o primeiro <td> pode
# "vazar" para a PRÓXIMA linha da tabela se a linha atual tiver um
# valor que não bate no padrão esperado (ex.: um `<td>` com conteúdo
# inesperado) — o `.*?` lazy só precisa achar ALGUM `</abbr></th>`
# seguido de `<td>` mais adiante, e o mais próximo seguinte é o da
# PRÓXIMA linha, gerando um trimestre com o rótulo de uma linha e os
# valores de outra. Confirmado testando deliberadamente contra uma
# linha corrompida antes de finalizar este parser (ver
# tests/test_update_indices.py). Isolar cada `<tr>...</tr>` PRIMEiro
# elimina essa classe de bug: nenhum regex de linha pode ver além da
# sua própria `</tr>`.
_CPC_PROB_LINHA_TR_RE = re.compile(r'<tr>.*?</tr>', re.DOTALL)
_CPC_PROB_SEAS_RE = re.compile(r'<abbr>([A-Z]{3})\b')
_CPC_PROB_TD_RE = re.compile(r'<td>([^<]*)</td>')
# "Issued October 2026" — único lugar da página que identifica a ano/mês
# da emissão; sem ele, nenhuma linha da tabela pode ser associada a um
# ano com segurança (ver _alinhar_seasons_com_ano abaixo).
_CPC_PROB_EMISSAO_RE = re.compile(
    r'Issued\s+(January|February|March|April|May|June|July|August|September|'
    r'October|November|December)\s+(\d{4})', re.IGNORECASE,
)
_MESES_EN = {'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
             'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12}
# Trimestre (centrado no mês do meio) -> sigla de 3 letras, convenção
# CPC já usada em todo o projeto (ver update_dashboard.py, _tri_nome).
_MES_CENTRAL_PARA_SIGLA = {
    1: 'DJF', 2: 'JFM', 3: 'FMA', 4: 'MAM', 5: 'AMJ', 6: 'MJJ',
    7: 'JJA', 8: 'JAS', 9: 'ASO', 10: 'SON', 11: 'OND', 12: 'NDJ',
}


def _alinhar_seasons_com_ano(html, linhas_brutas):
    """
    Associa cada linha (sigla de 3 letras + probabilidades) a um ANO
    específico — nunca pela sigla isolada (duas siglas iguais podem
    cair em anos diferentes se o horizonte cruzar a virada do ano).

    Âncora: o cabeçalho "Issued <Mês> <Ano>" da própria página — único
    dado, nesta fonte, que identifica o ano sem ambiguidade. A partir
    dele, deriva o mês central de CADA linha andando sequencialmente
    (+1 mês por linha, carregando o ano na virada dez→jan) — a página
    descreve explicitamente "9 upcoming, overlapping 3-month seasons"
    em ORDEM cronológica, confirmado contra a página real: a primeira
    linha (centrada no mês da própria emissão) sempre bate com a sigla
    publicada. Cada mês central derivado é VALIDADO de volta contra a
    sigla de 3 letras que a página realmente publicou nessa linha
    (`_MES_CENTRAL_PARA_SIGLA`) — se não bater em NENHUMA linha, a
    suposição de ordem sequencial está errada pra esta emissão e a
    função recusa alinhar (retorna {}), nunca adivinha.

    Retorna {'SEAS/YY': {...}, ...} (mesmo formato de `CPC_IRI.seasons`)
    ou {} se a emissão não puder ser identificada com segurança — NUNCA
    associa uma sigla a um ano por suposição.
    """
    m_emissao = _CPC_PROB_EMISSAO_RE.search(html)
    if not m_emissao:
        return {}
    mes_emissao = _MESES_EN.get(m_emissao.group(1).lower())
    ano_emissao = int(m_emissao.group(2))
    if mes_emissao is None:
        return {}

    resultado = {}
    mes_atual, ano_atual = mes_emissao, ano_emissao
    for sigla, valores in linhas_brutas:
        sigla_esperada = _MES_CENTRAL_PARA_SIGLA[mes_atual]
        if sigla != sigla_esperada:
            # ordem sequencial assumida não bate com o que a página
            # publicou — não arrisca associar ano por adivinhação.
            return {}
        if valores is not None:
            resultado[f'{sigla}/{str(ano_atual)[2:]}'] = valores
        mes_atual += 1
        if mes_atual > 12:
            mes_atual, ano_atual = 1, ano_atual + 1
    return resultado


def parse_cpc_probabilidades(html):
    """
    Tabela HTML real (não figura) de probabilidade de fase ENSO por
    trimestre, em <th><abbr>SEAS</abbr></th><td>ln</td><td>neu</td><td>en</td>
    — ordem de colunas confirmada contra o HTML bruto (La Niña, Neutro,
    El Niño), nunca assumida de memória. Barreira física: cada linha
    tem que ter exatamente 3 <td>, somar ~100 (±1, tolerância de
    arredondamento) e cada valor tem que estar em [0,100] — linha que
    falha é DESCARTADA (não gera dado parcial/inventado), nunca
    derruba as demais.

    Cada trimestre só entra no resultado com o ANO alinhado contra o
    cabeçalho "Issued <Mês> <Ano>" da página (ver
    `_alinhar_seasons_com_ano`) — nunca pela sigla de 3 letras isolada,
    que se repete todo ano e seria ambígua perto da virada do ano.

    Retorna {'SEAS/YY': {'ln': float, 'neu': float, 'en': float}, ...}
    — dict vazio se a página não tiver nenhuma linha válida OU se o
    ano de emissão não puder ser identificado/validado com segurança
    (ex.: CPC trocou a estrutura da página) — nunca lança exceção.
    """
    # IMPORTANTE: a posição de cada linha na tabela (não só as que
    # passam no filtro de valores) é o que ancora o alinhamento de ano
    # em _alinhar_seasons_com_ano — uma linha com valores inválidos
    # ainda OCUPA sua posição sequencial (`valores=None`), senão
    # descartá-la deslocaria o ano de todas as linhas seguintes (ex.:
    # se a 8ª linha falhar na soma ~100, a 9ª não pode "herdar" a
    # posição da 8ª).
    linhas_brutas = []
    for tr in _CPC_PROB_LINHA_TR_RE.finditer(html):
        linha = tr.group(0)
        m_seas = _CPC_PROB_SEAS_RE.search(linha)
        if not m_seas:
            continue
        tds = _CPC_PROB_TD_RE.findall(linha)
        valores = None
        if len(tds) == 3:
            try:
                ln, neu, en = (float(v) for v in tds)
                candidato = (ln, neu, en)
                if all(0 <= v <= 100 for v in candidato) and abs(sum(candidato) - 100) <= 1:
                    valores = {'ln': ln, 'neu': neu, 'en': en}
            except ValueError:
                pass
        linhas_brutas.append((m_seas.group(1), valores))

    if not linhas_brutas:
        return {}
    return _alinhar_seasons_com_ano(html, linhas_brutas)


# ══════════════════════════════════════════════════════
# CPC — metadados do ENSO Diagnostic Discussion (data de emissão,
# próxima emissão, status categórico do Alert System)
# ══════════════════════════════════════════════════════
# Fase ENSO-AUTO (19/10/2026): a página do Diagnostic Discussion é
# PROSA (Synopsis — nunca parseada nem interpretada, CLAUDE.md
# armadilha 9), mas tem 3 metadados ESTRUTURAIS extraíveis sem
# interpretar ciência nenhuma — confirmado contra a página real (HTTP
# 200 deste ambiente; diferente do IRI, cpc.ncep.noaa.gov não está
# bloqueado) em 19/10/2026, batendo exatamente com o que já estava
# hand-curado para a emissão de 8/out/2026:
#   1. Data de emissão — bloco <font size="4"> isolado logo depois de
#      "issued by<br>CLIMATE PREDICTION CENTER/NCEP/NWS<br>".
#   2. Status do ENSO Alert System — <span style="color:...">TEXTO</span>
#      dentro do link para enso-alert-readme.shtml: rótulo CATEGÓRICO
#      fixo que a própria CPC usa (Advisory/Watch/etc.), não uma
#      interpretação nossa do texto.
#   3. Próxima emissão — "scheduled for <data>", frase fixa que sempre
#      acompanha o aviso de periodicidade mensal.
# NUNCA toca `_meta.cpc_status` (a frase mais longa, com probabilidade
# e janela temporal, curada manualmente a partir da Synopsis) — grava
# só em `cpc_alert_status` (novo campo, categórico) e em
# `cpc_emissao`/`cpc_proxima` (datas). Qualquer um dos 3 campos que não
# for encontrado fica de fora do dict — nunca inventado.
CPC_DIAGNOSTIC_DISCUSSION_URL = (
    'https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc.shtml'
)
_CPC_DD_DATA_EMISSAO_RE = re.compile(
    r'CLIMATE PREDICTION CENTER/NCEP/NWS\s*<br>.*?size="4">\s*(\d{1,2}\s+'
    r'(?:January|February|March|April|May|June|July|August|September|'
    r'October|November|December)\s+\d{4})', re.DOTALL | re.IGNORECASE,
)
_CPC_DD_PROXIMA_RE = re.compile(
    r'scheduled for\s+(\d{1,2}\s+(?:January|February|March|April|May|June|July|'
    r'August|September|October|November|December)\s+\d{4})', re.IGNORECASE,
)
_CPC_DD_STATUS_RE = re.compile(
    r'ENSO Alert System Status.*?<span[^>]*>([^<]+)</span>', re.DOTALL | re.IGNORECASE,
)
_NOMES_MESES_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun',
                   'jul', 'ago', 'set', 'out', 'nov', 'dez']


def _data_en_para_pt(texto):
    """'8 October 2026' -> '8/out/2026'. None se o mês não for
    reconhecido — nunca inventa uma data a partir de texto ambíguo."""
    m = re.match(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})', texto.strip())
    if not m:
        return None
    dia, mes_en, ano = m.groups()
    mes_num = _MESES_EN.get(mes_en.lower())
    if mes_num is None:
        return None
    return f'{int(dia)}/{_NOMES_MESES_PT[mes_num - 1]}/{ano}'


def parse_cpc_diagnostic_discussion_metadata(html):
    """
    Extrai só os 3 metadados estruturais do Diagnostic Discussion (ver
    comentário acima) — nunca a Synopsis. Cada campo é validado e falha
    SEPARADAMENTE (data com mês não reconhecido, status vazio) sem
    derrubar os outros dois. Decodifica entidades HTML (`&ntilde;` etc.)
    do status com `html.unescape`, nunca deixando entidade crua no
    dashboard.

    Retorna {'emissao': 'D/mmm/AAAA', 'proxima': 'D/mmm/AAAA',
    'alert_status': str} só com as chaves extraídas com segurança —
    {} se a página não tiver NENHUMA reconhecível (estrutura mudou).
    """
    resultado = {}

    m = _CPC_DD_DATA_EMISSAO_RE.search(html)
    if m:
        d = _data_en_para_pt(m.group(1))
        if d:
            resultado['emissao'] = d

    m = _CPC_DD_PROXIMA_RE.search(html)
    if m:
        d = _data_en_para_pt(m.group(1))
        if d:
            resultado['proxima'] = d

    m = _CPC_DD_STATUS_RE.search(html)
    if m:
        status = html_mod.unescape(m.group(1)).strip()
        if status:
            resultado['alert_status'] = status

    return resultado


def _data_pt_para_date(texto):
    """'8/out/2026' -> date(2026,10,8). None se não reconhecer."""
    if not texto:
        return None
    m = re.match(r'(\d{1,2})/([a-zç]{3})/(\d{4})', texto.strip().lower())
    if not m:
        return None
    dia, mes_abv, ano = m.groups()
    mes_num = _MESES_PT_PARA_NUM.get(mes_abv)
    if mes_num is None:
        return None
    try:
        return date(int(ano), mes_num, int(dia))
    except ValueError:
        return None


_MESES_PT_PARA_NUM = {nome: i + 1 for i, nome in enumerate(_NOMES_MESES_PT)}


def _mes_ano_pt_para_tupla(texto):
    """'out/2026' -> (2026, 10). None se não reconhecer — usado só para
    COMPARAR ordem cronológica entre emissões (Seção 6: nunca
    sobrescrever uma emissão mais recente por outra antiga), nunca para
    decidir alinhamento de trimestre (isso é _alinhar_seasons_com_ano)."""
    if not texto:
        return None
    m = re.match(r'([a-zç]{3})/(\d{4})', texto.strip().lower())
    if not m:
        return None
    mes_num = _MESES_PT_PARA_NUM.get(m.group(1))
    if mes_num is None:
        return None
    return (int(m.group(2)), mes_num)


def atualizar_cpc_diagnostic_discussion_metadata_no_html(html, metadados):
    """
    Grava `metadados` (saída de `parse_cpc_diagnostic_discussion_metadata`)
    em `CPC_IRI._meta.cpc_emissao` / `cpc_proxima` / `cpc_alert_status` —
    IDEMPOTENTE (via `_upsert_campo_meta`) e com uma barreira de
    segurança explícita (Seção 6 da Fase ENSO-AUTO): nunca sobrescreve
    `cpc_emissao` com uma data mais ANTIGA do que a já gravada — uma
    emissão mais nova nunca é substituída por uma mais velha, mesmo que
    o fetch desta execução tenha vindo de uma página em cache/atrasada.
    `cpc_proxima`/`cpc_alert_status` seguem a mesma decisão de
    `cpc_emissao` (só gravam quando ele avança ou quando ainda não
    existe) — os 3 campos descrevem a MESMA emissão, nunca ficam de
    emissões diferentes entre si.

    Nunca toca `_meta.cpc_status` (frase manual, mais rica, derivada da
    Synopsis) nem `CPC_IRI.cpc.{en,neu,ln}` (outra função, outra fonte).

    Retorna (html, mudou: bool).
    """
    if not metadados or 'emissao' not in metadados:
        return html, False

    ini = html.find('const CPC_IRI = {')
    if ini < 0:
        return html, False
    fim = html.find('\n};', ini)
    if fim < 0:
        return html, False
    fim += 3
    bloco = html[ini:fim]

    m_atual = re.search(r"cpc_emissao:\s*'([^']*)'", bloco)
    emissao_atual_str = m_atual.group(1) if m_atual else None
    emissao_atual = _data_pt_para_date(emissao_atual_str)
    emissao_nova = _data_pt_para_date(metadados['emissao'])
    if emissao_nova is None:
        return html, False
    if emissao_atual is not None and emissao_nova < emissao_atual:
        # emissão buscada é mais ANTIGA que a já gravada — nunca
        # regride (Seção 6: "impedir sobrescrita de uma emissão mais
        # recente por outra antiga").
        return html, False

    # Idempotente de verdade: só "nada a fazer" quando os 3 campos JÁ
    # BATEM com o que seria gravado — não só quando a emissão é igual.
    # Achado real (Fase ENSO-AUTO): uma checagem baseada só em
    # `emissao_atual == emissao_nova` nunca grava `cpc_alert_status`/
    # `cpc_proxima` na primeira execução em que a emissão já estava
    # certa mas esses dois campos (novos nesta fase) ainda não
    # existiam — ficariam ausentes indefinidamente até a PRÓXIMA
    # emissão avançar.
    m_status_atual = re.search(r"cpc_alert_status:\s*'([^']*)'", bloco)
    status_atual = m_status_atual.group(1) if m_status_atual else None
    m_proxima_atual = re.search(r"cpc_proxima:\s*'([^']*)'", bloco)
    proxima_atual = m_proxima_atual.group(1) if m_proxima_atual else None

    nada_mudou = (
        emissao_atual == emissao_nova
        and metadados.get('alert_status', status_atual) == status_atual
        and metadados.get('proxima', proxima_atual) == proxima_atual
    )
    if nada_mudou:
        return html, False

    bloco_novo = _upsert_campo_meta(bloco, 'cpc_emissao', metadados['emissao'])
    if 'proxima' in metadados:
        bloco_novo = _upsert_campo_meta(bloco_novo, 'cpc_proxima', metadados['proxima'])
    if 'alert_status' in metadados:
        bloco_novo = _upsert_campo_meta(bloco_novo, 'cpc_alert_status', metadados['alert_status'])
    bloco_novo = _upsert_campo_meta(
        bloco_novo, 'cpc_discussion_coleta', date.today().strftime('%d/%m/%Y'))

    return html[:ini] + bloco_novo + html[fim:], True


# ══════════════════════════════════════════════════════
# IRI — mecanismo semiautomático de detecção de mudança (Fase ENSO-AUTO)
# ══════════════════════════════════════════════════════
# iri.columbia.edu está bloqueado do ambiente Claude Code (403 no
# proxy desta sessão, confirmado na Fase ENSO-IRI) — não confirmado
# bloqueado do runner do GitHub Actions (ver
# .github/workflows/diagnostico_acesso_iri.yml, testável só depois do
# merge). Decisão desta fase: NÃO automatizar a LEITURA de
# probabilidades do IRI (proibido inferir de imagem; proibido
# converter El Niño em Neutro/La Niña por suposição; a página não
# publica mais arquivo de dados — ver Fase ENSO-IRI). Em vez disso,
# mecanismo semiautomático best-effort: a cada execução, SE a página
# for alcançável, calcula um hash do TEXTO normalizado (sem tags, sem
# espaço redundante) e compara com o último hash gravado — "mudou" é
# só um sinal de que algo mudou (provavelmente nova emissão), nunca
# uma extração de dado científico. Falha de rede é tratada como "sem
# informação nova" — nunca sobrescreve o hash gravado, nunca gera
# falso positivo (mesma disciplina de persistência de TSA/PDO/RONI).
IRI_URL = 'https://iri.columbia.edu/our-expertise/climate/forecasts/enso/current/'
IRI_HASH_PATH = ROOT / 'data' / '.iri_pagina_hash'
_TAMANHO_MINIMO_PAGINA_IRI = 1000  # chars de texto normalizado — abaixo disso é página de erro/truncada


def _normalizar_texto_html(html):
    """Remove tags, scripts e espaço redundante — evita 'mudou' por
    reformatação cosmética (indentação, espaçamento) que não altera o
    conteúdo. Nunca usado para EXTRAIR dado, só para gerar a impressão
    digital do hash."""
    sem_script = re.sub(r'<script.*?</script>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
    sem_tags = re.sub(r'<[^>]+>', ' ', sem_script)
    return re.sub(r'\s+', ' ', sem_tags).strip()


def _emitir_output_github(nome, valor):
    """Grava `nome=valor` em `$GITHUB_OUTPUT` (mecanismo nativo do
    GitHub Actions para um step expor saída a steps seguintes) quando
    a execução roda dentro de um workflow — fora do CI (execução
    local, testes), a variável de ambiente não existe e esta função só
    não faz nada. Nunca lança exceção: um output que não pôde ser
    escrito não deve derrubar o restante do script."""
    caminho = os.environ.get('GITHUB_OUTPUT')
    if not caminho:
        return
    try:
        with open(caminho, 'a', encoding='utf-8') as f:
            f.write(f'{nome}={valor}\n')
    except Exception:
        pass


ESTADOS_IRI = ('initialized', 'changed', 'unchanged', 'unavailable')


def verificar_mudanca_pagina_iri(html, hash_anterior):
    """
    Compara o hash SHA-256 do texto normalizado de `html` (buscado
    agora) com `hash_anterior` (lido de IRI_HASH_PATH, ou None na
    primeira execução). Retorna (hash_novo_ou_hash_anterior, estado),
    onde `estado` é um dos 4 valores de `ESTADOS_IRI` — resultado
    EXPLÍCITO e testável desta função Python, nunca algo que o chamador
    (workflow) precisa inferir de `git diff` (Correção 2, revisão
    externa 3ª rodada). NUNCA extrai nem interpreta conteúdo científico
    — só detecta mudança de TEXTO.

      - 'unavailable': `html` vazio/None (fetch falhou) OU menor que
        `_TAMANHO_MINIMO_PAGINA_IRI` (texto normalizado — provável
        página de erro/truncada). `hash_anterior` é devolvido
        INALTERADO — nunca sobrescreve um hash bom por falha de fonte,
        mesma disciplina de persistência de TSA/PDO/RONI.
      - 'initialized': primeira execução (`hash_anterior is None`) —
        grava o hash inicial, mas NUNCA é reportado como mudança (não
        há nada anterior para comparar; gerar alerta aqui seria um
        falso positivo logo na primeira coleta).
      - 'unchanged': hash novo é igual ao anterior.
      - 'changed': hash novo é diferente do anterior — sinal de que o
        CONTEÚDO da página mudou, nunca uma confirmação de nova
        emissão oficial do IRI (essa confirmação continua exigindo
        extração manual, ver lembrete_iri_thursday.yml).
    """
    if not html:
        return hash_anterior, 'unavailable'
    texto_norm = _normalizar_texto_html(html)
    if len(texto_norm) < _TAMANHO_MINIMO_PAGINA_IRI:
        return hash_anterior, 'unavailable'
    hash_novo = hashlib.sha256(texto_norm.encode('utf-8')).hexdigest()
    if hash_anterior is None:
        return hash_novo, 'initialized'
    return hash_novo, ('changed' if hash_novo != hash_anterior else 'unchanged')


def ler_hash_iri():
    """Lê o hash persistido em `IRI_HASH_PATH`, ou `None` se o arquivo
    não existir, estiver vazio ou não puder ser lido — nunca lança
    exceção. Extraída como função própria (Correção 2, revisão externa
    3ª rodada: 'presença de arquivo hash já existente' e 'persistência
    do hash entre execuções' precisam ser testáveis sem depender do
    `main()` inteiro)."""
    try:
        if IRI_HASH_PATH.exists():
            texto = IRI_HASH_PATH.read_text(encoding='utf-8').strip()
            return texto or None
    except Exception:
        pass
    return None


def gravar_hash_iri(hash_novo):
    """Grava `hash_novo` em `IRI_HASH_PATH`, criando o diretório pai se
    necessário. Retorna True/False (sucesso) — nunca lança exceção,
    falha ao gravar não deve derrubar o restante do script."""
    try:
        IRI_HASH_PATH.parent.mkdir(parents=True, exist_ok=True)
        IRI_HASH_PATH.write_text(hash_novo, encoding='utf-8')
        return True
    except Exception:
        return False


def _seasons_do_cpc_iri(html):
    """Lê `CPC_IRI.seasons` do HTML (ex.: ['ASO/26','SON/26',...]) —
    NUNCA escreve nessa lista, só lê a ordem/comprimento já curados à
    mão, pra alinhar `cpc.en/neu/ln` a ela. Retorna lista de strings
    'SEAS/YY', ou [] se o bloco não for encontrado."""
    m = re.search(r'CPC_IRI\s*=\s*\{.*?seasons:\s*\[([^\]]+)\]', html, re.DOTALL)
    if not m:
        return []
    return [s.strip().strip("'\"") for s in m.group(1).split(',') if s.strip()]


def _upsert_campo_meta(bloco, nome_campo, valor):
    """Insere ou substitui UM campo dentro de `_meta: {...}` — nunca
    duplica: se o campo já existe (de uma execução anterior), substitui
    o valor no lugar; se não existe, insere logo após a abertura de
    `_meta: {`. Nunca toca em nenhum outro campo do bloco. Correção
    (revisão externa, 2ª rodada, item "Correção 1"): a versão anterior
    inseria `cpc_probabilidades_atualizado_em` incondicionalmente a
    cada execução, duplicando a linha a cada rodada repetida."""
    padrao_existente = re.compile(rf"\n(\s*){nome_campo}:\s*'[^']*',")
    nova_linha = f"\n    {nome_campo}: '{valor}',"
    if padrao_existente.search(bloco):
        return padrao_existente.sub(nova_linha, bloco, count=1)
    return re.sub(r'(_meta:\s*\{)', r'\1' + nova_linha, bloco, count=1)


def _proxima_atualizacao_mensal(hoje):
    """Fase ENSO-INTEGRIDADE 3B.8A: data agendada (nunca garantida) da
    próxima execução de update.yml (cron dia 21 de cada mês). `hoje` é
    o próprio dia do ciclo que está rodando agora — por isso ele NUNCA
    é devolvido como "próxima": se `hoje` já é dia 21 (ou depois, caso
    rode atrasado), a próxima é o dia 21 do mês seguinte, com virada de
    ano quando necessário. Antes desta fase, `_meta.dash_proxima` era
    texto fixo, escrito uma vez à mão e nunca mais atualizado."""
    ano, mes = hoje.year, hoje.month
    if hoje.day >= 21:
        mes += 1
        if mes > 12:
            mes, ano = 1, ano + 1
    return date(ano, mes, 21)


def _data_numerica_para_date(texto):
    """'21/09/2026' -> date(2026,9,21). None se não reconhecer — formato
    numérico DD/MM/AAAA usado por `_meta.iri_emissao` (diferente do
    D/mon/AAAA usado por `_meta.cpc_emissao`; CLAUDE.md armadilha 9)."""
    if not texto:
        return None
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', texto.strip())
    if not m:
        return None
    dia, mes, ano = (int(x) for x in m.groups())
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def _trimestres_nulos_em_ambos_cpc_iri(bloco):
    """Trimestres 'SEAS/YY' com valor null em cpc.en E iri.en ao mesmo
    tempo, calculado AGORA sobre o bloco atual — nunca hardcoded, já
    que o conjunto de trimestres sem cobertura muda a cada emissão."""
    seasons = _seasons_do_cpc_iri(bloco)
    m_cpc = re.search(r'cpc:\s*\{\s*en:\s*\[([^\]]*)\]', bloco)
    m_iri = re.search(r'iri:\s*\{\s*en:\s*\[([^\]]*)\]', bloco)
    if not seasons or not m_cpc or not m_iri:
        return []
    cpc_en = [v.strip() for v in m_cpc.group(1).split(',')]
    iri_en = [v.strip() for v in m_iri.group(1).split(',')]
    n = min(len(seasons), len(cpc_en), len(iri_en))
    return [seasons[i] for i in range(n) if cpc_en[i] == 'null' and iri_en[i] == 'null']


def _gerar_divergencia_cpc_iri(bloco):
    """Fase ENSO-INTEGRIDADE 3B.8A: regenera `_meta.divergencia` a
    partir dos campos de emissão REALMENTE registrados agora
    (`cpc_probabilidades_emissao`/`iri_emissao`) e do conjunto de
    trimestres nulos em ambas as fontes calculado neste momento —
    nunca a partir de um mês/ano fixo no texto (a versão anterior
    citava 'out/2026' mesmo já com `cpc_probabilidades_emissao` em
    'nov/2026'). Nunca inventa um motivo para um null que não possa
    ser verificado pelos dados já presentes no bloco.

    Fase ENSO-INTEGRIDADE 3B.8A.3: a frase para os trimestres nulos
    dizia "nenhuma das duas fontes publicou probabilidade" — uma
    afirmação sobre o que CPC/IRI fizeram ou não fizeram, que este
    código não tem como comprovar (null em cpc.en/iri.en só prova que
    ESTE dashboard não tem o valor registrado; não prova ausência de
    publicação na fonte — pode ser lacuna de coleta, por exemplo).
    Reformulado para uma frase verificável pelos próprios dados do
    bloco: descreve o que o dashboard REGISTRA (ou não), nunca o que a
    instituição publicou ou deixou de publicar."""
    m_cpc_em = re.search(r"cpc_probabilidades_emissao:\s*'([^']*)'", bloco)
    m_iri_em = re.search(r"iri_emissao:\s*'([^']*)'", bloco)
    cpc_emissao = m_cpc_em.group(1) if m_cpc_em else None
    iri_emissao_dt = _data_numerica_para_date(m_iri_em.group(1) if m_iri_em else None)
    iri_emissao_mmm_aaaa = (f'{_NOMES_MESES_PT[iri_emissao_dt.month - 1]}/{iri_emissao_dt.year}'
                             if iri_emissao_dt else (m_iri_em.group(1) if m_iri_em else '—'))
    texto = (f"cpc[] é da tabela estruturada de probabilidades "
             f"({cpc_emissao or '—'}); iri[] é da extração externa da "
             f"emissão de {iri_emissao_mmm_aaaa} (ver iri_extracao)")
    nulos = _trimestres_nulos_em_ambos_cpc_iri(bloco)
    if nulos:
        texto += (f" — {', '.join(nulos)}: sem probabilidades confirmadas "
                  f"nos dados registrados neste dashboard para ambas as fontes")
    return texto


def _emissao_e_trimestres_consistentes(emissao, probabilidades):
    """
    Confere se CADA chave 'SEAS/YY' de `probabilidades` é alcançável a
    partir do mês/ano de `emissao`, caminhando sequencialmente (+1 mês
    por posição, mesma lógica de `_alinhar_seasons_com_ano`) numa
    janela de 13 trimestres — cobre o maior horizonte que a página
    chega a publicar. `probabilidades` e `emissao` chegam como
    parâmetros SEPARADOS em `atualizar_cpc_probabilidades_no_html`;
    esta função nunca assume que quem chamou gerou os dois juntos a
    partir da mesma página — sempre revalida (Correção 1, revisão
    externa 2ª rodada: "o documento apresenta inconsistências entre a
    identificação de emissão e os períodos de previsão").

    Retorna False também se `emissao` não puder ser interpretada —
    chamador trata isso como caso fail-safe (preservar).
    """
    tup = _mes_ano_pt_para_tupla(emissao)
    if tup is None:
        return False
    ano_emissao, mes_emissao = tup
    mes_atual, ano_atual = mes_emissao, ano_emissao
    esperado = set()
    for _ in range(13):
        esperado.add(f'{_MES_CENTRAL_PARA_SIGLA[mes_atual]}/{str(ano_atual)[2:]}')
        mes_atual += 1
        if mes_atual > 12:
            mes_atual, ano_atual = 1, ano_atual + 1
    return all(s in esperado for s in probabilidades)


def atualizar_cpc_probabilidades_no_html(html, probabilidades, emissao=None):
    """
    Preenche `CPC_IRI.cpc.{en,neu,ln}` a partir de `probabilidades`
    (saída de parse_cpc_probabilidades — chaves já no formato
    'SEAS/YY', ano incluído, NUNCA casadas pela sigla de 3 letras
    isolada), alinhado à ordem/comprimento já existente de
    `CPC_IRI.seasons` — NUNCA muda a lista de seasons em si (é
    compartilhada com CPC_IRI.iri, que continua manual; mudar o
    comprimento de um sem o outro quebraria o gráfico).

    `emissao`: string 'mmm/AAAA' do cabeçalho "Issued" da página de
    origem (ver `extrair_emissao_cpc_probabilidades`) — vira
    `_meta.cpc_probabilidades_emissao`, SEPARADO da data de coleta
    (`cpc_probabilidades_atualizado_em`, sempre "hoje") e nunca
    confundido com `_meta.cpc_emissao` (a data do Diagnostic
    Discussion, que esta função nunca toca).

    FAIL-SAFE (Correção 1, revisão externa 2ª rodada) — a função só
    atualiza quando TODAS as condições abaixo são verificadas; em
    qualquer caso inconclusivo, preserva os valores anteriores e
    devolve (html, False), nunca tenta "adivinhar":
      1. `emissao` foi identificada (não é None) — nunca associa
         probabilidades a uma emissão desconhecida.
      2. `emissao` tem formato reconhecível ('mmm/AAAA' válido).
      3. As chaves de `probabilidades` são consistentes com `emissao`
         (ver `_emissao_e_trimestres_consistentes`) — nunca aceita um
         documento cuja identificação de emissão não bate com os
         períodos de previsão que ele próprio carrega.
      4. Se já existe uma emissão gravada (`cpc_probabilidades_emissao`)
         mas ela está num formato não reconhecível, a ordem cronológica
         é INCONCLUSIVA — preserva, nunca assume que pode sobrescrever.
      5. Se a ordem PUDER ser determinada e a emissão buscada for mais
         ANTIGA que a já gravada, rejeita (nunca regride).

    Trimestre de `seasons` sem equivalente em `probabilidades` (ex.:
    ASO/26 já em curso, o CPC não publica mais previsão pra ele) vira
    `null` — nunca estimado, nunca herdado do valor antigo (herdar
    misturaria um valor de uma emissão antiga com os de uma nova, sem
    como saber depois qual é qual). Dados PARCIAIS (alguns trimestres
    `null`) associados a uma emissão válida e consistente são aceitos
    normalmente — só o documento INTEIRO é rejeitado quando alguma das
    5 condições acima falha, nunca um trimestre individual ausente.

    IDEMPOTENTE e sem reescritas desnecessárias: se os valores de
    `cpc[]` calculados agora forem byte-a-byte IGUAIS aos já gravados,
    e a emissão reportada também não mudou, a função não reescreve
    nada — devolve (html, False). `_meta.cpc_probabilidades_ultima_alteracao`
    só é tocado quando os valores de fato mudam (nunca a cada execução).

    Opera só dentro do bloco `const CPC_IRI = {...};` já localizado —
    nunca um re.sub global (CLAUDE.md armadilha 2).
    """
    if not probabilidades:
        return html, False

    # 1) emissão precisa ter sido identificada.
    if emissao is None:
        print('  ⚠ probabilidades CPC recebidas sem emissão identificada — '
              'ignoradas (nunca associa dado a emissão desconhecida)')
        return html, False

    # 2) formato da emissão buscada precisa ser reconhecível.
    tup_novo = _mes_ano_pt_para_tupla(emissao)
    if tup_novo is None:
        print(f'  ⚠ emissão CPC buscada ({emissao!r}) não reconhecida — ignorada')
        return html, False

    # 3) emissão precisa ser consistente com os trimestres recebidos —
    # nunca confia que os dois parâmetros vieram juntos da mesma fonte.
    if not _emissao_e_trimestres_consistentes(emissao, probabilidades):
        print(f'  ⚠ emissão CPC ({emissao}) inconsistente com os trimestres da tabela '
              f'recebida — ignorada (possível mudança de estrutura da fonte)')
        return html, False

    ini = html.find('const CPC_IRI = {')
    if ini < 0:
        print('  ⚠ const CPC_IRI não encontrado — probabilidades CPC não atualizadas')
        return html, False
    fim = html.find('\n};', ini)
    if fim < 0:
        print('  ⚠ fechamento de CPC_IRI não encontrado — probabilidades CPC não atualizadas')
        return html, False
    fim += 3
    bloco = html[ini:fim]

    seasons = _seasons_do_cpc_iri(bloco)
    if not seasons:
        print('  ⚠ CPC_IRI.seasons vazio/não encontrado — probabilidades CPC não atualizadas')
        return html, False

    en, neu, ln, n_preenchidos = [], [], [], 0
    for s in seasons:
        p = probabilidades.get(s)  # casamento pela chave COMPLETA 'SEAS/YY', nunca a sigla isolada
        if p is None:
            en.append('null'); neu.append('null'); ln.append('null')
        else:
            en.append(str(p['en'])); neu.append(str(p['neu'])); ln.append(str(p['ln']))
            n_preenchidos += 1

    if n_preenchidos == 0:
        print('  ⚠ nenhum trimestre de CPC_IRI.seasons encontrado na tabela CPC — '
              'probabilidades CPC não atualizadas (fonte pode ter mudado de estrutura, '
              'ou o ano não pôde ser alinhado com segurança)')
        return html, False

    m_emissao_atual = re.search(r"cpc_probabilidades_emissao:\s*'([^']*)'", bloco)
    emissao_atual = m_emissao_atual.group(1) if m_emissao_atual else None

    # 4) se já existe uma emissão gravada mas não conseguimos
    # interpretá-la, a ordem cronológica é INCONCLUSIVA — preserva por
    # segurança, nunca assume que pode sobrescrever (Correção 1: "não é
    # possível determinar se a emissão é mais antiga que a armazenada").
    # Ausência completa do campo (`emissao_atual is None`) é diferente:
    # é a primeira gravação, legitimamente aceita.
    tup_atual = _mes_ano_pt_para_tupla(emissao_atual) if emissao_atual is not None else None
    if emissao_atual is not None and tup_atual is None:
        print(f'  ⚠ emissão CPC já gravada ({emissao_atual!r}) em formato não reconhecido '
              f'— não é possível confirmar que a nova emissão é mais recente; preservada '
              f'por segurança')
        return html, False

    # 5) nunca sobrescrever uma emissão mais recente já gravada por uma
    # mais ANTIGA buscada agora (ex.: página servida de cache/CDN
    # atrasado). Comparação por (ano, mês), não por igualdade de string.
    if tup_atual is not None and tup_novo < tup_atual:
        print(f'  ⚠ tabela de probabilidades CPC buscada ({emissao}) é mais antiga que '
              f'a já gravada ({emissao_atual}) — ignorada, nunca regride uma emissão')
        return html, False

    nova_cpc_linha = (
        f"\n  cpc:{{ en:[{','.join(en)}], neu:[{','.join(neu)}], ln:[{','.join(ln)}] }},"
    )
    m_cpc_atual = re.search(r'\n  cpc:\{[^}]*\},', bloco)
    cpc_mudou = (m_cpc_atual is None) or (m_cpc_atual.group(0) != nova_cpc_linha)
    emissao_mudou = emissao is not None and emissao != emissao_atual

    if not cpc_mudou and not emissao_mudou:
        # Nada mudou de fato — nunca reescrever só para bater uma nova
        # data de coleta sem conteúdo novo nenhum (evita commit vazio).
        return html, False

    bloco_novo = bloco
    if cpc_mudou:
        if m_cpc_atual is not None:
            bloco_novo = bloco_novo[:m_cpc_atual.start()] + nova_cpc_linha + bloco_novo[m_cpc_atual.end():]
        else:
            bloco_novo = re.sub(r'\n  cpc:\{[^}]*\},', nova_cpc_linha, bloco_novo, count=1)
        bloco_novo = _upsert_campo_meta(
            bloco_novo, 'cpc_probabilidades_ultima_alteracao', date.today().strftime('%d/%m/%Y'))

    bloco_novo = _upsert_campo_meta(
        bloco_novo, 'cpc_probabilidades_atualizado_em', date.today().strftime('%d/%m/%Y'))
    if emissao is not None:
        bloco_novo = _upsert_campo_meta(bloco_novo, 'cpc_probabilidades_emissao', emissao)

    print(f'  ✅ CPC_IRI.cpc: {n_preenchidos}/{len(seasons)} trimestres '
          f'{"atualizados" if cpc_mudou else "confirmados (sem mudança de valor)"} '
          f'da tabela oficial ({CPC_PROBABILIDADES_URL})')
    return html[:ini] + bloco_novo + html[fim:], True


def extrair_emissao_cpc_probabilidades(html):
    """Retorna 'mmm/AAAA' (ex.: 'out/2026') do cabeçalho "Issued <Mês>
    <Ano>" da página de probabilidades CPC, ou None se não encontrado
    — mesmo texto usado por `_alinhar_seasons_com_ano` para alinhar o
    ano de cada trimestre, exposto aqui separadamente só para registrar
    em `_meta.cpc_probabilidades_emissao` (nunca para decidir alinhamento
    de novo — essa decisão já foi tomada dentro de parse_cpc_probabilidades)."""
    m = _CPC_PROB_EMISSAO_RE.search(html)
    if not m:
        return None
    mes_num = _MESES_EN.get(m.group(1).lower())
    if mes_num is None:
        return None
    nomes_pt = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    return f'{nomes_pt[mes_num - 1]}/{m.group(2)}'


SEASONS_RONI_VALIDAS = {
    'DJF', 'JFM', 'FMA', 'MAM', 'AMJ', 'MJJ',
    'JJA', 'JAS', 'ASO', 'SON', 'OND', 'NDJ',
}


def parse_roni(text):
    """
    CPC RONI.ascii.txt — cabeçalho 'SEAS YR ANOM', uma linha por
    trimestre: 'JJA  2026  1.36'. Formato confirmado ao vivo (920
    linhas, 1950–presente, sem sentinela de ausência visível — o
    arquivo simplesmente termina no último trimestre publicado).

    RONI **não é** o mesmo índice que nosso ONI-aprox (calc_oni, média
    móvel de 3 meses do Niño 3.4 bruto): RONI é o índice oficial do
    CPC, calculado subtraindo a tendência de aquecimento tropical
    global do Niño 3.4 antes de padronizar — por isso roda
    sistematicamente mais baixo que o ONI-aprox no mesmo trimestre
    (ver CLAUDE.md, armadilha 9). Os dois precisam de rótulo que os
    distinga claramente sempre que aparecerem juntos.

    Fase ENSO-RONI 4B.1.3 (correção da revisão externa): duas barreiras
    que pareciam suficientes não eram.
    1. `re.match(r'^[A-Z]{3}$', seas)` aceitava QUALQUER sigla de 3
       letras maiúsculas ('XYZ', 'ABC', ...) — trocado pelos 12 códigos
       trimestrais reais de CPC/RONI (`SEASONS_RONI_VALIDAS`, mesmo
       conjunto usado no espelho JS `_SEAS_ULTIMO_MES` de
       docs/index.html).
    2. `abs(val) > 5` não rejeita `NaN`: em Python, qualquer comparação
       com NaN é `False`, então `abs(float('nan')) > 5` também é
       `False` — a linha passava pela barreira física como se fosse um
       valor plausível. Trocado por `not math.isfinite(val)` checado
       ANTES do limite físico (mesma ordem de ideias do
       `parse_psl_anual`/armadilha 6 do CLAUDE.md: nunca confiar só no
       limite físico quando o valor pode nem ser um número finito).

    Uma linha malformada/inválida é descartada (`continue`) e NUNCA
    sobrescreve `ultimo` — a última observação válida já encontrada é
    preservada, exatamente como antes desta correção.

    Retorna (temporada, ano, valor) do último registro válido, ou
    (None, None, None).
    """
    ultimo = (None, None, None)
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        seas, yr_s, val_s = parts
        if seas not in SEASONS_RONI_VALIDAS:
            continue
        try:
            yr  = int(yr_s)
            val = float(val_s)
        except ValueError:
            continue
        if not (1900 <= yr <= 2100) or not math.isfinite(val) or abs(val) > 5:
            continue
        ultimo = (seas, yr, round(val, 2))
    return ultimo


def _formatar_roni_trimestral_meta(roni):
    """Fase ENSO-RONI 4B.1.1: texto de `_meta.roni_trimestral` formatado
    a partir do MESMO dict `{'seas', 'ano', 'valor'}` que grava
    `const RONI` — nunca mais escrito à mão separadamente (achado da
    auditoria: o texto fixo anterior ficou congelado em JAS/2026
    enquanto `const RONI` já estava em ASO/2026)."""
    valor_fmt = f"{roni['valor']:+.2f}".replace('.', ',')
    return f"{valor_fmt}°C ({roni['seas']}/{roni['ano']}, oficial NOAA/CPC, ERSSTv6)"


# ══════════════════════════════════════════════════════
# ONI
# ══════════════════════════════════════════════════════
def calc_oni(nino34):
    """Média móvel de 3 meses centrada no mês do meio."""
    oni = {}
    for (y, m), v in nino34.items():
        ym1 = (y - 1, 12) if m == 1  else (y, m - 1)
        yp1 = (y + 1,  1) if m == 12 else (y, m + 1)
        if ym1 in nino34 and yp1 in nino34:
            oni[(y, m)] = round((nino34[ym1] + v + nino34[yp1]) / 3, 2)
    return oni


# ══════════════════════════════════════════════════════
# MONTAR ARRAYS PARA O DASHBOARD
# ══════════════════════════════════════════════════════
def build_series(nino34, tsa):
    """
    Série MENSAL — SOMENTE valores mensais reais de `nino34`/`tsa` (e
    `oni`, derivado deles por `calc_oni`). Mês sem dado mensal real
    ainda (tipicamente o mês corrente, que a CPC só publica depois) é
    `null`, nunca preenchido com a leitura semanal.

    Correção (revisão externa, 2ª rodada, item "Correção 2"): a versão
    anterior preenchia o mês corrente com `wk_val` (a leitura semanal
    mais recente) sempre que faltava dado mensal — sem checar de QUE
    mês a própria leitura semanal era. Bug real confirmado nos dados:
    em 15/10/2026, a semana mais recente válida de wksst9120.for
    estava centrada em 23/09/2026 (set/2026, não out/2026) — a leitura
    foi inserida no ponto de out/2026 do eixo mensal, rotulando um
    valor de setembro como se fosse outubro (visível no gráfico do
    Monitor ENSO: um "salto" fantasma em out/26 criado só pela
    promoção indevida da leitura semanal). A leitura semanal continua
    disponível — só não mistura mais nesta série; ver `wk_lbl`/`wk_val`
    em `update_html()`, usados só no card D.now, com a DATA PRÓPRIA
    da leitura semanal, nunca a de "hoje".
    """
    TODAY = date.today()
    oni   = calc_oni(nino34)

    # Jan/2023 até mês atual inclusive
    labels_o, n34_o, oni_o, tsa_o = [], [], [], []
    y, m = 2023, 1
    while (y, m) <= (TODAY.year, TODAY.month):
        lbl = f'"{m:02d}/{str(y)[2:]}"'
        n34 = nino34.get((y, m))
        o   = oni.get((y, m))
        t   = tsa.get((y, m))

        labels_o.append(lbl)
        n34_o.append(str(n34) if n34 is not None else 'null')
        oni_o.append(str(o)   if o   is not None else 'null')
        tsa_o.append(str(t)   if t   is not None else 'null')

        m += 1
        if m > 12:
            y, m = y + 1, 1

    return {'labels': labels_o, 'nino34': n34_o, 'oni': oni_o, 'tsa': tsa_o}


def latest_non_null(series, key):
    for lbl, v in zip(reversed(series['labels']), reversed(series[key])):
        if v != 'null':
            return lbl.strip('"'), float(v)
    return None, None


def label_fmt(lbl):
    """'06/26' → 'jun/2026'"""
    meses = ['jan','fev','mar','abr','mai','jun',
             'jul','ago','set','out','nov','dez']
    try:
        mm, yy = lbl.split('/')
        return f"{meses[int(mm)-1]}/20{yy}"
    except Exception:
        return lbl


def _escolher_nino34_para_card_agora(wk_lbl, wk_val, lbl_mensal, val_mensal):
    """
    Decide o par (rótulo, valor) de Niño 3.4 pro card "agora" (D.now)
    — função pura, testável sem tocar o HTML. Prefere a leitura
    SEMANAL só quando ela for do mesmo mês do último valor MENSAL real
    disponível, ou mais recente — nunca promove uma leitura semanal
    desatualizada (de um mês anterior ao último mensal já publicado)
    ao card "agora". O rótulo final sempre reflete a DATA PRÓPRIA do
    valor escolhido (nunca "hoje", nunca o mês corrente do calendário).

    Correção (revisão externa, 2ª rodada, item "Correção 2") — casos
    cobertos explicitamente em teste: falha da fonte semanal (`wk_val`
    None → usa mensal), ausência de valor mensal (`lbl_mensal` None →
    usa semanal, não há com o que comparar), semana desatualizada
    (semanal mais velha que o último mensal → mantém o mensal), virada
    de mês (semanal do mês novo, mensal ainda do mês velho → usa
    semanal, é mais recente).
    """
    if wk_val is None or wk_lbl is None:
        return lbl_mensal, val_mensal
    try:
        dt_semanal = datetime.strptime(wk_lbl, '%d%b%Y')
    except Exception:
        return lbl_mensal, val_mensal

    if lbl_mensal is not None:
        mm_s, yy_s = dt_semanal.month, dt_semanal.year
        mm_m, yy_m = int(lbl_mensal.split('/')[0]), int('20' + lbl_mensal.split('/')[1])
        if (yy_s, mm_s) < (yy_m, mm_m):
            return lbl_mensal, val_mensal

    return dt_semanal.strftime('%m/%y'), wk_val


def _ultima_aquisicao_aceita(prov, hash_ativo=None):
    """
    Fase ENSO-RONI-MIGRAÇÃO 3B.2, Correção 2: mais recente aquisição
    ACEITA no manifesto — `estado_promocao` em `roni_hist._ESTADOS_
    ACEITOS` ('promovida', 'reaproveitada_sem_mudanca',
    'observada_texto_diferente_valor_identico'). Deliberadamente mais
    ampla que `roni_hist._ultima_promocao_valida()` (que considera só
    'promovida'): uma aquisição reaproveitada sem mudança, ou uma
    observação textual diferente mas com valor idêntico, É evidência
    real de que o valor ainda é válido, mesmo sem reescrever
    `roni_historico.csv` — por isso conta aqui, mas nunca uma
    aquisição rejeitada.

    Só para APRESENTAÇÃO (a data mostrada no card, `RONI.atualizado`)
    — não decide promoção nem grava nada; essa decisão continua
    inteiramente em `roni_historico.processar_aquisicao()`. Por isso
    vive aqui, em vez de em `roni_historico.py`: evita uma 2ª noção de
    "aceita" nesse módulo só para uso de apresentação.

    `hash_ativo` (Fase 3B.3, Ajuste residual 2): quando informado,
    filtra adicionalmente por `hash_sha256 == hash_ativo` — garante que
    a linha escolhida é efetivamente COMPATÍVEL com o conteúdo
    atualmente ativo, não apenas "aceita" em algum momento do passado.
    Isso nunca exclui `reaproveitada_sem_mudanca` (que, por construção
    em `processar_aquisicao()`, só recebe esse estado quando o hash já
    bate com o ativo da época) nem `observada_texto_diferente_valor_
    identico` legítima para a série ativa atual — só descarta uma
    aquisição aceita cujo hash não corresponde à série hoje ativa,
    cenário que indicaria uma versão anterior, já superada por uma
    promoção posterior.

    Retorna a linha (Series do pandas) ou `None` se não houver nenhuma
    aquisição aceita (e compatível, quando `hash_ativo` é informado)
    registrada.
    """
    if prov is None or prov.empty:
        return None
    aceitas = prov[prov['estado_promocao'].isin(roni_hist._ESTADOS_ACEITOS)]
    if hash_ativo is not None:
        aceitas = aceitas[aceitas['hash_sha256'] == hash_ativo]
    if aceitas.empty:
        return None
    return aceitas.sort_values('coletado_em_utc').iloc[-1]


def _formatar_data_aquisicao(coletado_em_utc):
    """Converte o timestamp ISO UTC do manifesto (`coletado_em_utc`)
    para o formato DD/MM/AAAA usado no card. Nunca inventa uma data —
    se o valor estiver ausente ou em formato não reconhecido, devolve
    `None` (o chamador decide o que fazer, nunca substitui por TODAY)."""
    if not coletado_em_utc:
        return None
    try:
        return datetime.fromisoformat(str(coletado_em_utc)).strftime('%d/%m/%Y')
    except (ValueError, TypeError):
        return None


def _resolver_data_atualizado_roni(prov, avisos_prov, bloco_roni_antigo, hash_ativo=None):
    """
    Fase ENSO-RONI-MIGRAÇÃO 3B.3, Ajustes residuais 1 e 2: decide o
    valor de `RONI.atualizado` — extraída de `update_html()` para ser
    testável isoladamente, sem precisar simular todo o contrato dessa
    função.

    Ordem de preferência, NUNCA `TODAY`:
      1. Evidência do manifesto (`_ultima_aquisicao_aceita`) — a data
         real da última aquisição aceita E COMPATÍVEL com a série
         ativa (`hash_ativo`, Ajuste residual 2: nunca uma aquisição
         aceita no passado cujo conteúdo já foi superado por uma
         promoção posterior).
      2. Se a proveniência não puder ser lida com confiança, ou não
         houver nenhuma aquisição aceita/compatível, preserva o valor
         JÁ PUBLICADO em `bloco_roni_antigo` (evidência de uma
         execução anterior, não inventada agora).
      3. Na ausência TOTAL de qualquer evidência, devolve `None`
         ("indisponível") — nunca um bootstrap com a data de hoje.

    `prov`/`avisos_prov`: retorno de `roni_hist.ler_proveniencia_seguro()`.
    `bloco_roni_antigo`: texto do `const RONI = {...};` já publicado no
    HTML (`re.Match.group()` ou `None` se o bloco não existir).
    `hash_ativo`: hash do snapshot atualmente ativo (ver
    `_ultima_aquisicao_aceita`) — `None` desativa o filtro de
    compatibilidade (compatibilidade retroativa com chamadores que
    ainda não o determinaram).
    """
    ultima_aceita = None if avisos_prov else _ultima_aquisicao_aceita(prov, hash_ativo=hash_ativo)
    data = (_formatar_data_aquisicao(ultima_aceita['coletado_em_utc'])
            if ultima_aceita is not None else None)
    if data is None and bloco_roni_antigo:
        m_antigo = re.search(r"atualizado:\s*'([\d/]+)'", bloco_roni_antigo)
        data = m_antigo.group(1) if m_antigo else None
    return data


def montar_roni_hist():
    """
    Fase ENSO-RONI-MIGRAÇÃO 3B: deriva a representação compacta do
    histórico RONI para `const RONI_HIST` no dashboard, EXCLUSIVAMENTE
    a partir do estado já persistido e comprovadamente íntegro em
    `data/roni_historico.csv`/`data/roni_proveniencia.csv` — nunca faz
    uma nova aquisição, nunca grava nada (a arquitetura de snapshot/
    manifesto/promoção é da PR #77 e não é tocada por esta função).

    Reaproveita `roni_hist.verificar_integridade_roni()` como barreira
    — se a base não estiver comprovadamente íntegra, devolve
    `(None, avisos)` e o chamador preserva o que já estiver publicado
    (mesmo contrato de `roni is None` já usado para `const RONI`
    abaixo). Isso distingue explicitamente falha de integridade (avisos
    detalhados, nunca mascarados) de falha de rede normal — uma falha
    de rede desta execução nem chega a afetar esta função, que só lê o
    que já está persistido de execuções anteriores.

    Usa `roni_hist._ler_serie_persistida()`/`roni_hist.
    _ultima_promocao_valida()` — funções com underscore por convenção,
    mas do mesmo pacote/módulo-irmão, já desenhadas (Fase 2.2A, Seção
    5) para serem a fonte única de verdade sobre "qual é a série/
    promoção ativa". Reutilizá-las aqui evita uma 4ª implementação
    independente da mesma regra, em vez de reler o CSV/manifesto à mão.

    Retorna (dict, []) em sucesso ou (None, avisos) se a base não puder
    ser representada com confiança.
    """
    ok, avisos = roni_hist.verificar_integridade_roni()
    if not ok:
        return None, avisos
    df = roni_hist._ler_serie_persistida()
    if df is None or df.empty:
        return None, ['série RONI ainda não inicializada — nada a representar no histórico']
    df = df.sort_values('mes_central').reset_index(drop=True)
    prov, avisos_prov = roni_hist.ler_proveniencia_seguro()
    if avisos_prov:
        return None, avisos_prov
    ultima = roni_hist._ultima_promocao_valida(prov)
    labels = [f"{r['temporada']}/{int(r['ano'])}" for _, r in df.iterrows()]
    valores = [round(float(r['valor']), 2) for _, r in df.iterrows()]
    return {
        'fonte': roni_hist.RONI_URL,
        'versao_metodologica': roni_hist.VERSAO_METODOLOGICA,
        'snapshot_sha256': str(df['snapshot_sha256'].iloc[-1]),
        'aquisicao_id': str(ultima['aquisicao_id']) if ultima is not None else None,
        'coletado_em_utc': str(ultima['coletado_em_utc']) if ultima is not None else None,
        'primeiro_trimestre': labels[0],
        'ultimo_trimestre': labels[-1],
        'n_observacoes': len(labels),
        'labels': labels,
        'valores': valores,
    }, []


def _escrever_roni_hist_no_html(html, dados_hist):
    """
    Insere/substitui `const RONI_HIST` em `html`. Extraída de
    `update_html()` (Fase ENSO-RONI-MIGRAÇÃO 3B) só para ser testável
    isoladamente, sem precisar simular todo o contrato de `update_html()`
    — a lógica em si não muda. `dados_hist` já deve vir de
    `montar_roni_hist()` e não deve ser `None` aqui: o chamador decide,
    antes de chamar esta função, se há dados para escrever.

    Retorna o HTML com o bloco inserido/substituído, ou `None` se o
    marcador `const RONI` (âncora para primeira inserção) não existir.
    """
    novo_hist = 'const RONI_HIST = ' + json.dumps(dados_hist, ensure_ascii=False) + ';'
    antigo_hist = re.search(r"const RONI_HIST = \{[^}]*\};", html)
    if antigo_hist:
        return html[:antigo_hist.start()] + novo_hist + html[antigo_hist.end():]
    ancora = re.search(r"const RONI = \{[^}]*\};", html)
    if ancora:
        pos = ancora.end()
        return html[:pos] + '\n' + novo_hist + html[pos:]
    return None


# ══════════════════════════════════════════════════════
# ATUALIZAR HTML
# ══════════════════════════════════════════════════════
def update_html(series, wk_lbl, wk_val, roni=None):
    html = DASHBOARD.read_text(encoding='utf-8')
    original = html

    # ── Séries do Monitor ENSO ──────────────────────────────────────────
    # ATENÇÃO: operar SOMENTE dentro do bloco `indices:{...}`.
    # Um re.sub global em 'labels:[...]' também casaria dentro de
    # 'fc_labels:[...]' e de 'clim: { labels: [...] }', destruindo o eixo X
    # dos gráficos de previsão e de balanço hídrico.
    ini = html.find('indices:')
    if ini < 0:
        print('  ⚠ bloco indices: não encontrado — séries não atualizadas')
        return False
    fim = html.find('fc_labels:', ini)          # o bloco termina antes disto
    if fim < 0:
        fim = ini + 20000
    bloco = html[ini:fim]

    bloco = re.sub(r'labels:\[[^\]]+\]',
                   f'labels:[{",".join(series["labels"])}]', bloco, count=1)
    bloco = re.sub(r'nino34:\[[^\]]+\]',
                   f'nino34:[{",".join(series["nino34"])}]', bloco, count=1)
    bloco = re.sub(r'oni:\s*\[[^\]]+\]',
                   f'oni:   [{",".join(series["oni"])}]', bloco, count=1)
    bloco = re.sub(r'tsa:\s*\[[^\]]+\]',
                   f'tsa:   [{",".join(series["tsa"])}]', bloco, count=1)

    html = html[:ini] + bloco + html[fim:]

    # D.now — cards do Monitor ENSO
    lbl_n, val_n = latest_non_null(series, 'nino34')
    lbl_o, val_o = latest_non_null(series, 'oni')
    lbl_t, val_t = latest_non_null(series, 'tsa')

    lbl_n, val_n = _escolher_nino34_para_card_agora(wk_lbl, wk_val, lbl_n, val_n)

    TODAY = date.today()
    if val_n is not None and val_o is not None:
        new_now = (
            'now: {\n'
            f'    nino34: ["{label_fmt(lbl_n)}", {val_n}],  '
            f'// Atualizado {TODAY.strftime("%d/%m/%Y")} — PSL/NOAA\n'
            f'    oni:    ["{label_fmt(lbl_o)}", {val_o}],  '
            f'// ONI (média 3m)\n'
            f'    tsa:    ["{label_fmt(lbl_t) if lbl_t else "—"}", '
            f'{val_t if val_t is not None else 0}]  '
            f'// TSA mensal\n'
            '  }'
        )
        old_now = re.search(r'now:\s*\{[^}]+\}', html)
        if old_now:
            html = html[:old_now.start()] + new_now + html[old_now.end():]

    # RONI — objeto próprio, separado de `now:{...}`, deliberadamente:
    # é um trimestre (não um mês), atualiza numa cadência diferente
    # (~mensal, checado no cron dia 1-5), e misturar os dois campos num
    # só regex frágil (ver armadilha 2 do CLAUDE.md) arrisca corromper
    # ambos. Rótulo 'RONI (oficial NOAA)' — ver CLAUDE.md armadilha 9,
    # nunca confundir com `oni` acima ('ONI-aprox').
    # Se o fetch desta execução falhou (roni is None), NÃO mexe na
    # linha existente — preserva o último valor real, igual à
    # persistência de TSA/PDO/CHC-Preliminar (nunca grava null/zero
    # por cima de um dado bom só porque a fonte ficou fora do ar).
    if roni is not None:
        # Fase ENSO-RONI-MIGRAÇÃO 3B.2, Correção 2 + Fase 3B.3, Ajuste
        # residual 1: `atualizado` NUNCA é TODAY — isso confundia "data
        # de execução do pipeline" (sempre hoje) com "data em que este
        # valor foi de fato reconfirmado por uma aquisição aceita" (que,
        # numa falha de rede prolongada, pode ser semanas ou meses
        # atrás). A data vem da evidência registrada no manifesto
        # (`_ultima_aquisicao_aceita`) — nunca inventada. Se o
        # manifesto não puder ser lido com confiança ou não tiver
        # nenhuma aquisição aceita (ex.: primeira inicialização, sem
        # nenhum histórico ainda), preserva o valor já publicado no
        # HTML (evidência de uma execução anterior, não inventada
        # agora). Removido o bootstrap que usava TODAY como último
        # recurso (Fase 3B.3): na ausência TOTAL de qualquer evidência
        # (nem manifesto, nem HTML anterior com data válida),
        # `atualizado` vira `null` — "indisponível" é sempre preferível
        # a uma data fabricada, mesmo numa primeira inicialização.
        old_roni = re.search(r"const RONI = \{[^}]*\};", html)
        prov_roni, avisos_prov_roni = roni_hist.ler_proveniencia_seguro()
        for a in avisos_prov_roni:
            print(f'  ⚠ RONI.atualizado: proveniência não pôde ser lida com confiança '
                  f'({a}) — preservando data já publicada')
        # Ajuste residual 2 (Fase 3B.3): hash da série ATIVA agora —
        # `roni is not None` já garante que `_ultimo_se_integro()`
        # confirmou a base íntegra, então reler aqui é seguro (mesma
        # base já validada, nunca uma nova aquisição).
        df_serie_ativa = roni_hist._ler_serie_persistida()
        hash_ativo = (str(df_serie_ativa.sort_values('mes_central')['snapshot_sha256'].iloc[-1])
                      if df_serie_ativa is not None and not df_serie_ativa.empty else None)
        data_atualizado = _resolver_data_atualizado_roni(
            prov_roni, avisos_prov_roni, old_roni.group() if old_roni else None,
            hash_ativo=hash_ativo)

        valor_atualizado_js = f"'{data_atualizado}'" if data_atualizado is not None else 'null'
        new_roni = (
            f"const RONI = {{ seas: '{roni['seas']}', ano: {roni['ano']}, "
            f"valor: {roni['valor']}, atualizado: {valor_atualizado_js} }};"
        )
        if old_roni:
            html = html[:old_roni.start()] + new_roni + html[old_roni.end():]
        else:
            print('  ⚠ const RONI não encontrado no HTML — card RONI '
                  'precisa ser adicionado manualmente uma vez (ver CLAUDE.md armadilha 9)')

    # RONI_HIST — histórico oficial completo para o gráfico (Fase
    # ENSO-RONI-MIGRAÇÃO 3B). Deriva do estado JÁ PERSISTIDO e
    # comprovadamente íntegro (nunca de uma nova aquisição) — ver
    # `montar_roni_hist()`. Se a base não estiver íntegra ou ainda não
    # existir, os avisos são impressos e o bloco existente no HTML é
    # preservado sem alteração (mesma disciplina de `const RONI`
    # acima): uma falha aqui NUNCA é mascarada como simples
    # indisponibilidade de rede desta execução.
    dados_hist, avisos_hist = montar_roni_hist()
    for a in avisos_hist:
        print(f'  ⚠ RONI_HIST: {a}')
    if dados_hist is not None:
        html_novo = _escrever_roni_hist_no_html(html, dados_hist)
        if html_novo is not None:
            html = html_novo
        else:
            print('  ⚠ RONI_HIST: marcador const RONI não encontrado — '
                  'bloco RONI_HIST não pôde ser inserido')

    # Data de atualização
    dt_str = TODAY.strftime('%d/%m/%Y')
    html = re.sub(r"data:\s*'[\d/]+'",       f"data:       '{dt_str}'", html)
    html = re.sub(r"atualizado_em:\s*'[\d/]+'",
                  f"atualizado_em: '{dt_str}'", html)

    # _meta.dash_proxima / _meta.divergencia — Fase ENSO-INTEGRIDADE
    # 3B.8A: os dois eram texto fixo, escritos uma vez à mão e nunca
    # mais atualizados (dash_proxima chegou a ficar meses no passado
    # frente à própria emissão do dashboard). Regenerados a cada
    # execução, dentro do mesmo bloco `const CPC_IRI = {...}` já
    # delimitado (CLAUDE.md armadilha 2), nunca por re.sub global.
    ini_meta = html.find('const CPC_IRI = {')
    fim_meta = html.find('\n};', ini_meta) if ini_meta >= 0 else -1
    if ini_meta >= 0 and fim_meta >= 0:
        fim_meta += 3
        bloco_meta = html[ini_meta:fim_meta]
        proxima = _proxima_atualizacao_mensal(TODAY)
        bloco_meta = _upsert_campo_meta(
            bloco_meta, 'dash_proxima',
            f'{proxima.day}/{_NOMES_MESES_PT[proxima.month - 1]}/{proxima.year}')
        bloco_meta = _upsert_campo_meta(
            bloco_meta, 'divergencia', _gerar_divergencia_cpc_iri(bloco_meta))
        # Fase ENSO-RONI 4B.1.1: `roni_trimestral` regenerado a partir
        # do MESMO `roni` dict que grava `const RONI` acima — nunca
        # mais um texto fixo escrito à mão (achado da auditoria: ficou
        # congelado em JAS/2026 enquanto `const RONI` já avançava para
        # ASO/2026). Mesma disciplina de preservar o último valor real
        # quando o fetch desta execução falha (roni is None): não
        # sobrescreve com nada, não apaga o que já estava lá.
        if roni is not None:
            bloco_meta = _upsert_campo_meta(
                bloco_meta, 'roni_trimestral', _formatar_roni_trimestral_meta(roni))
        html = html[:ini_meta] + bloco_meta + html[fim_meta:]
    else:
        print('  ⚠ const CPC_IRI não encontrado — dash_proxima/divergencia não atualizados')

    changed = html != original
    if changed:
        DASHBOARD.write_text(html, encoding='utf-8')
    return changed


# ══════════════════════════════════════════════════════
# HISTÓRICO — master_monthly.csv e serie_subst.csv
# ══════════════════════════════════════════════════════
MASTER_PATH = ROOT / 'data' / 'master_monthly.csv'
SUBST_PATH  = ROOT / 'data' / 'serie_subst.csv'


def backup_csv(path):
    """Cópia .bak antes de qualquer escrita — sobrescreve o backup anterior."""
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + '.bak'))


def _tsa_persistido(tsa):
    """Último valor real de TSA disponível no dict, ou (None, None)."""
    chaves = sorted(tsa.keys())
    if not chaves:
        return None, None
    ult = chaves[-1]
    return tsa[ult], ult


def _pdo_estimado(pdo):
    """Média dos últimos 3 meses reais de PDO disponíveis no dict, ou
    (None, []). Nunca o último valor isolado — um mês atípico não deve
    ser propagado como se fosse a característica do ano inteiro.

    Devolve (valor, [as 3 chaves (ano,mes) usadas]) — Fase
    ENSO-INTEGRIDADE: a revisão externa pediu explicitamente que os
    TRÊS meses-base sejam registrados na proveniência, nunca resumidos
    a um único 'mes_fonte' (ao contrário de TSA, que persiste de 1 só
    mês)."""
    chaves = sorted(pdo.keys())
    if len(chaves) < 3:
        return None, []
    base = chaves[-3:]
    return round(sum(pdo[k] for k in base) / 3, 2), base


def atualizar_master_monthly(nino34, tsa, pdo):
    """
    Acrescenta a data/master_monthly.csv os meses com Niño 3.4 real
    disponível que ainda não constam na série. TSA/PDO ausentes usam
    persistência/estimativa (nunca zero), sinalizadas no log. Colunas
    que não vêm dessa fonte (estações, clim, anom, soi) ficam vazias —
    não inventadas.

    Fase ENSO-INTEGRIDADE: cada valor gravado (observado, persistido
    ou estimado) também é registrado em proveniencia_indices.py, no
    MOMENTO exato em que a origem é conhecida — nunca inferido depois
    por quem só lê o master_monthly.csv.
    """
    df = pd.read_csv(MASTER_PATH)
    existentes = set(zip(df['year'].astype(int), df['month'].astype(int)))
    oni = calc_oni(nino34)

    tsa_val, tsa_key        = _tsa_persistido(tsa)
    pdo_media3, pdo_meses_b = _pdo_estimado(pdo)

    novas = []
    proveniencia_pendente = []   # [(y, m, indice, valor, classif, meses_base, metodo), ...]
    for (y, m) in sorted(nino34.keys()):
        if (y, m) in existentes:
            continue

        proveniencia_pendente.append((y, m, 'nino34', nino34[(y, m)], 'observado',
                                       [f'{y}-{m:02d}'], 'observacao_direta'))

        if (y, m) in tsa:
            t = tsa[(y, m)]
            proveniencia_pendente.append((y, m, 'tsa', t, 'observado',
                                           [f'{y}-{m:02d}'], 'observacao_direta'))
        elif tsa_val is not None:
            t = tsa_val
            print(f"  ⚠ master_monthly {m:02d}/{y}: TSA sem dado real — "
                  f"persistência de {tsa_key[1]:02d}/{tsa_key[0]} ({t})")
            proveniencia_pendente.append((y, m, 'tsa', t, 'persistido',
                                           [f'{tsa_key[0]}-{tsa_key[1]:02d}'],
                                           'persistencia_ultimo_real'))
        else:
            t = None

        if (y, m) in pdo:
            p = pdo[(y, m)]
            proveniencia_pendente.append((y, m, 'pdo', p, 'observado',
                                           [f'{y}-{m:02d}'], 'observacao_direta'))
        elif pdo_media3 is not None:
            p = pdo_media3
            meses_base_fmt = [f'{ky}-{km:02d}' for (ky, km) in pdo_meses_b]
            print(f"  ⚠ master_monthly {m:02d}/{y}: PDO sem dado real — "
                  f"estimativa (média 3m de {', '.join(meses_base_fmt)}) = {p}")
            proveniencia_pendente.append((y, m, 'pdo', p, 'estimado',
                                           meses_base_fmt, 'media_3_meses'))
        else:
            p = None

        novas.append({
            'year': y, 'month': m, 'date': f'{y}-{m:02d}-01',
            'nino34': nino34[(y, m)], 'oni': oni.get((y, m)),
            'tsa': t, 'pdo': p,
        })

    if not novas:
        return 0

    backup_csv(MASTER_PATH)
    df = pd.concat([df, pd.DataFrame(novas)], ignore_index=True, sort=False)
    df = df.sort_values(['year', 'month']).reset_index(drop=True)
    df.to_csv(MASTER_PATH, index=False)

    # Fase ENSO-INTEGRIDADE 3A.1: caminho derivado de MASTER_PATH (lido
    # do módulo em tempo de chamada) — um teste que já faz
    # patch.object(update_indices, 'MASTER_PATH', tmp) redireciona a
    # proveniência para o mesmo tmpdir automaticamente.
    caminho_prov = MASTER_PATH.parent / 'indices_proveniencia.csv'
    agora = datetime.now().isoformat()
    for (y, m, indice, valor, classif, meses_base, metodo) in proveniencia_pendente:
        prov.registrar('master_monthly.csv', y, m, indice, valor, classif,
                        meses_base, 'update_indices.py (fetch ao vivo)', metodo,
                        verificado_em=agora, caminho=caminho_prov)

    return len(novas)


def corrigir_serie_subst(nino34, tsa, pdo):
    """
    Corrige em data/serie_subst.csv as linhas já existentes com
    nino34=tsa=pdo=0 — resíduo do bug em que um mês ausente no master
    era gravado como ENSO neutro. Atualiza os índices no lugar,
    preservando prec, date e fonte. É esta série que treina o SARIMAX.

    Fase ENSO-INTEGRIDADE: registra a proveniência de cada valor
    corrigido, no mesmo padrão de atualizar_master_monthly().
    """
    df = pd.read_csv(SUBST_PATH)
    tsa_val, tsa_key        = _tsa_persistido(tsa)
    pdo_media3, pdo_meses_b = _pdo_estimado(pdo)

    zeradas = df[(df['nino34'] == 0) & (df['tsa'] == 0) & (df['pdo'] == 0)]
    corrigidas = 0
    linhas_tocadas = []
    proveniencia_pendente = []
    for idx, row in zeradas.iterrows():
        y, m = int(row['ano']), int(row['mes'])
        if (y, m) not in nino34:
            continue  # sem Niño 3.4 real tampouco — não mexe

        proveniencia_pendente.append((y, m, 'nino34', nino34[(y, m)], 'observado',
                                       [f'{y}-{m:02d}'], 'observacao_direta'))

        if (y, m) in tsa:
            t = tsa[(y, m)]
            proveniencia_pendente.append((y, m, 'tsa', t, 'observado',
                                           [f'{y}-{m:02d}'], 'observacao_direta'))
        elif tsa_val is not None:
            t = tsa_val
            print(f"  ⚠ serie_subst {m:02d}/{y}: TSA sem dado real — "
                  f"persistência de {tsa_key[1]:02d}/{tsa_key[0]} ({t})")
            proveniencia_pendente.append((y, m, 'tsa', t, 'persistido',
                                           [f'{tsa_key[0]}-{tsa_key[1]:02d}'],
                                           'persistencia_ultimo_real'))
        else:
            t = row['tsa']

        if (y, m) in pdo:
            p = pdo[(y, m)]
            proveniencia_pendente.append((y, m, 'pdo', p, 'observado',
                                           [f'{y}-{m:02d}'], 'observacao_direta'))
        elif pdo_media3 is not None:
            p = pdo_media3
            meses_base_fmt = [f'{ky}-{km:02d}' for (ky, km) in pdo_meses_b]
            print(f"  ⚠ serie_subst {m:02d}/{y}: PDO sem dado real — "
                  f"estimativa (média 3m de {', '.join(meses_base_fmt)}) = {p}")
            proveniencia_pendente.append((y, m, 'pdo', p, 'estimado',
                                           meses_base_fmt, 'media_3_meses'))
        else:
            p = row['pdo']

        df.at[idx, 'nino34'] = nino34[(y, m)]
        df.at[idx, 'tsa']    = t
        df.at[idx, 'pdo']    = p
        corrigidas += 1
        linhas_tocadas.append(f'{m:02d}/{y}')

    if corrigidas:
        backup_csv(SUBST_PATH)
        df.to_csv(SUBST_PATH, index=False)
        print(f"  ✅ serie_subst.csv: corrigidas {', '.join(linhas_tocadas)}")
        # Fase ENSO-INTEGRIDADE 3A.1: caminho derivado de SUBST_PATH
        # (lido em tempo de chamada) — mesma disciplina de
        # atualizar_master_monthly().
        caminho_prov = SUBST_PATH.parent / 'indices_proveniencia.csv'
        agora = datetime.now().isoformat()
        for (y, m, indice, valor, classif, meses_base, metodo) in proveniencia_pendente:
            prov.registrar('serie_subst.csv', y, m, indice, valor, classif,
                            meses_base, 'update_indices.py (fetch ao vivo)', metodo,
                            verificado_em=agora, caminho=caminho_prov)
    return corrigidas


# ══════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════
def main():
    TODAY = date.today()
    print(f"\n{'='*55}")
    print(f"  ÍNDICES OCEÂNICOS — {TODAY.strftime('%d/%m/%Y')}")
    print(f"{'='*55}")

    nino34, tsa, pdo = {}, {}, {}

    # 1. CPC sstoi.indices (fonte primária — formato simples)
    print("\n[1/6] CPC sstoi.indices (primário)…")
    try:
        text   = fetch('https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices')
        nino34 = parse_sstoi(text)
        last   = max(nino34)
        print(f"  ✅ Niño 3.4: {len(nino34)} meses | último: {last[1]:02d}/{last[0]}")
    except Exception as e:
        print(f"  ⚠ sstoi.indices falhou: {e} — tentando PSL…")
        try:
            text   = fetch('https://psl.noaa.gov/data/correlation/nina34.data')
            nino34 = parse_psl_anual(text)
            last   = max(nino34)
            print(f"  ✅ PSL nina34: {len(nino34)} meses | último: {last[1]:02d}/{last[0]}")
        except Exception as e2:
            print(f"  ❌ Ambas as fontes falharam: {e2}")

    # 2. PSL tsa.data
    print("\n[2/6] PSL tsa.data…")
    try:
        text = fetch('https://psl.noaa.gov/data/correlation/tsa.data')
        tsa  = parse_psl_anual(text)
        last_t = max(tsa)
        print(f"  ✅ TSA: {len(tsa)} meses | último: {last_t[1]:02d}/{last_t[0]}")
    except Exception as e:
        print(f"  ⚠ TSA indisponível (não crítico): {e}")

    if not nino34:
        print("\n❌ Sem dados de Niño 3.4 — abortando")
        return 1

    # 3. PSL pdo.data
    print("\n[3/6] PSL pdo.data…")
    try:
        text = fetch('https://psl.noaa.gov/data/correlation/pdo.data')
        pdo  = parse_psl_anual(text)
        last_p = max(pdo)
        print(f"  ✅ PDO: {len(pdo)} meses | último: {last_p[1]:02d}/{last_p[0]}")
    except Exception as e:
        print(f"  ⚠ PDO indisponível (não crítico): {e}")

    # 4. CPC semanal — 4 regiões (Niño1+2, Niño3, Niño3.4, Niño4)
    print("\n[4/6] CPC wksst9120.for (semanal, 4 regiões)…")
    wk_lbl, wk_regioes, wk_val = None, None, None
    try:
        text = fetch('https://www.cpc.ncep.noaa.gov/data/indices/wksst9120.for')
        wk_lbl, wk_regioes = parse_wksst(text)
        if wk_regioes is not None:
            wk_val = wk_regioes['nino34']['anom']
            resumo = ' | '.join(
                f"{r}={wk_regioes[r]['anom']:+.2f}°C" for r in WKSST_REGIOES)
            print(f"  ✅ Semanal ({wk_lbl}): {resumo}")
    except Exception as e:
        print(f"  ⚠ Semanal indisponível: {e}")

    # 5. CPC RONI — série histórica oficial, snapshot imutável e
    # proveniência (Fase ENSO-RONI-MIGRAÇÃO 2). `parse_roni()` acima
    # permanece intocado (parser tolerante legado — mantém seu
    # contrato para quem ainda o chama/testa). O CARD do dashboard
    # agora é alimentado pelo MESMO pipeline estrito que grava
    # data/roni_historico.csv (ver scripts/roni_historico.py) — nunca
    # por um valor que esse mecanismo tenha rejeitado; em falha de
    # coleta ou rejeição, `roni_hist.processar_aquisicao()` já devolve
    # o último trimestre válido persistido, preservando o comportamento
    # informativo que o dashboard já tinha.
    print("\n[5/7] CPC RONI — série histórica, snapshot e proveniência…")
    roni = None
    try:
        resultado_roni = roni_hist.processar_aquisicao()
        for aviso in resultado_roni['avisos']:
            print(f"  ⚠ RONI: {aviso}")
        if resultado_roni['estado_promocao'] not in ('promovida', 'reaproveitada_sem_mudanca'):
            print(f"  ⚠ RONI: aquisição rejeitada ({resultado_roni['estado_promocao']}) — "
                  f"série histórica e card preservam o último valor válido")
        if resultado_roni['ultimo'] is not None:
            roni = resultado_roni['ultimo']
            print(f"  ✅ RONI: {roni['seas']}/{roni['ano']} → {roni['valor']:+.2f}°C "
                  f"(oficial NOAA, série histórica validada — não é o mesmo número que "
                  f"nosso ONI-aprox)")
    except Exception as e:
        print(f"  ⚠ RONI indisponível: {e}")

    # 6. CPC — tabela oficial de probabilidades de fase ENSO por trimestre
    # (ver CPC_PROBABILIDADES_URL — já automatizada desde a Fase
    # ENSO-DADOS; synopsis/narrativa continuam manuais, ver
    # lembrete_cpc_thursday.yml/lembrete_iri_thursday.yml).
    print("\n[6/9] CPC — probabilidades de fase ENSO por trimestre…")
    cpc_probabilidades = {}
    cpc_prob_emissao = None
    try:
        text = fetch(CPC_PROBABILIDADES_URL)
        cpc_probabilidades = parse_cpc_probabilidades(text)
        cpc_prob_emissao = extrair_emissao_cpc_probabilidades(text)
        if cpc_probabilidades:
            print(f"  ✅ CPC probabilidades: {len(cpc_probabilidades)} trimestre(s) "
                  f"válido(s) na tabela oficial (emissão: {cpc_prob_emissao or '—'})")
        else:
            print("  ⚠ CPC probabilidades: página buscada, mas nenhuma linha válida "
                  "extraída, OU o ano de cada trimestre não pôde ser alinhado com "
                  "segurança (estrutura pode ter mudado) — CPC_IRI.cpc preservado")
    except Exception as e:
        print(f"  ⚠ CPC probabilidades indisponível: {e} — CPC_IRI.cpc preservado")

    # 7. CPC — metadados do Diagnostic Discussion (data de emissão, próxima
    # emissão, status categórico do Alert System — NUNCA a Synopsis, ver
    # comentário em parse_cpc_diagnostic_discussion_metadata). Nova nesta
    # fase (ENSO-AUTO, 19/10/2026) — verificado contra a página real.
    print("\n[7/9] CPC — metadados do Diagnostic Discussion (data/status)…")
    cpc_dd_metadados = {}
    try:
        text = fetch(CPC_DIAGNOSTIC_DISCUSSION_URL)
        cpc_dd_metadados = parse_cpc_diagnostic_discussion_metadata(text)
        if cpc_dd_metadados.get('emissao'):
            print(f"  ✅ Diagnostic Discussion: emissão {cpc_dd_metadados['emissao']} · "
                  f"status {cpc_dd_metadados.get('alert_status', '—')} · "
                  f"próxima {cpc_dd_metadados.get('proxima', '—')}")
        else:
            print("  ⚠ Diagnostic Discussion: data de emissão não encontrada "
                  "(estrutura da página pode ter mudado) — metadados preservados")
    except Exception as e:
        print(f"  ⚠ Diagnostic Discussion indisponível: {e} — metadados preservados")

    # 8. IRI — mecanismo semiautomático de detecção de mudança (best-effort,
    # nunca bloqueia o job, nunca extrai probabilidade — ver comentário em
    # verificar_mudanca_pagina_iri). Resultado é só um SINAL pro lembrete
    # mensal (lembrete_iri_thursday.yml), nunca substitui a extração manual
    # nem é apresentado como confirmação de nova emissão oficial.
    #
    # Todo o bloco é propositalmente defensivo (try/except amplo) —
    # Correção 2 (revisão externa 3ª rodada): "não permitir que falhas
    # do IRI interrompam a atualização dos índices CPC". Os índices
    # CPC/oceânicos já foram processados nos passos 1-7 acima, mas o
    # passo 9 (histórico) ainda vem depois — uma exceção não tratada
    # aqui derrubaria main() antes de chegar lá.
    print("\n[8/9] IRI — verificação de mudança na página (best-effort)…")
    estado_iri = 'unavailable'
    try:
        hash_anterior = ler_hash_iri()

        iri_html = None
        try:
            iri_html = fetch(IRI_URL, timeout=20)
        except Exception as e:
            print(f"  ⚠ IRI não alcançável deste runner: {e} — hash preservado, sem sinalização")

        hash_novo, estado_iri = verificar_mudanca_pagina_iri(iri_html, hash_anterior)
        if hash_novo and hash_novo != hash_anterior:
            gravar_hash_iri(hash_novo)

        if estado_iri == 'changed':
            print("  🔔 Conteúdo da página do IRI mudou desde a última checagem — "
                  "sinal de possível nova emissão, NUNCA uma confirmação; extração "
                  "oficial continua manual (ver Issue mensal)")
        elif estado_iri == 'initialized':
            print("  ℹ primeira checagem — hash inicial gravado, nada a comparar ainda "
                  "(nunca soa como mudança na primeira coleta)")
        elif estado_iri == 'unchanged':
            print("  ✅ sem mudança detectada na página do IRI desde a última checagem")
        else:
            print("  ⚠ IRI indisponível nesta execução — hash anterior preservado")
    except Exception as e:
        # Nunca deixa uma falha inesperada aqui interromper o passo 9.
        estado_iri = 'unavailable'
        print(f"  ⚠ verificação do IRI falhou de forma inesperada: {e} — ignorada, "
              f"índices CPC/oceânicos já processados não são afetados")

    # Resultado vem DIRETO da função Python (não inferido de `git diff`
    # pelo workflow — Correção 2) — exposto como output do step do
    # GitHub Actions quando a execução roda lá.
    _emitir_output_github('iri_estado', estado_iri)

    # 9. Histórico — master_monthly.csv e serie_subst.csv
    print("\n[9/9] Atualizando histórico (master_monthly.csv / serie_subst.csv)…")
    n_master = atualizar_master_monthly(nino34, tsa, pdo)
    n_serie  = corrigir_serie_subst(nino34, tsa, pdo)
    print(f"  master_monthly.csv: {n_master} mês(es) adicionados")
    print(f"  serie_subst.csv: {n_serie} linha(s) corrigidas")

    # Montar e atualizar
    series  = build_series(nino34, tsa)
    changed = update_html(series, wk_lbl, wk_val, roni)

    if cpc_probabilidades:
        html = DASHBOARD.read_text(encoding='utf-8')
        novo_html, mudou_cpc = atualizar_cpc_probabilidades_no_html(
            html, cpc_probabilidades, emissao=cpc_prob_emissao)
        if mudou_cpc:
            DASHBOARD.write_text(novo_html, encoding='utf-8')
            changed = True

    if cpc_dd_metadados.get('emissao'):
        html = DASHBOARD.read_text(encoding='utf-8')
        novo_html, mudou_dd = atualizar_cpc_diagnostic_discussion_metadata_no_html(
            html, cpc_dd_metadados)
        if mudou_dd:
            DASHBOARD.write_text(novo_html, encoding='utf-8')
            changed = True

    lbl_n, val_n = latest_non_null(series, 'nino34')
    lbl_o, val_o = latest_non_null(series, 'oni')
    lbl_t, val_t = latest_non_null(series, 'tsa')

    print(f"\n  Niño 3.4 : {val_n:+.2f}°C ({label_fmt(lbl_n)})")
    print(f"  ONI-aprox: {val_o:+.2f}°C ({label_fmt(lbl_o)}) — média 3m do Niño 3.4 bruto")
    if val_t:
        print(f"  TSA      : {val_t:+.2f}°C ({label_fmt(lbl_t)})")
    if wk_val:
        print(f"  Semanal  : {wk_val:+.2f}°C ({wk_lbl})")
    if roni:
        print(f"  RONI     : {roni['valor']:+.2f}°C ({roni['seas']}/{roni['ano']}) — oficial NOAA")

    print(f"\n  Alterações: {'sim' if changed else 'nenhuma'}")
    print(f"{'='*55}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
