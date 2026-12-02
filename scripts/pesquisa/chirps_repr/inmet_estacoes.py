#!/usr/bin/env python3
"""
inmet_estacoes.py — Fase CHIRPS-REPR.

So o METADADO de estacoes INMET (catalogo /estacoes/T e /estacoes/M da
apitempo.inmet.gov.br) e usado aqui. O endpoint de dados historicos
nao devolveu dado real nesta fase (ver docs/chirps-repr-relatorio.md,
secao de verificacao de rede) — por isso as funcoes de parsing de
serie diaria/mensal abaixo sao testadas so com dado SINTETICO/mock,
nunca com precipitacao real do INMET.
"""
import math


def carregar_catalogo(lista_json):
    """Recebe a lista ja decodificada de JSON de /estacoes/T ou
    /estacoes/M e devolve uma lista de dicts normalizados. Nunca
    inventa campo ausente: usa None, nunca 0 ou string vazia como
    substituto silencioso."""
    normalizado = []
    for x in lista_json:
        lat_raw, lon_raw = x.get('VL_LATITUDE'), x.get('VL_LONGITUDE')
        try:
            lat = float(lat_raw) if lat_raw is not None else None
            lon = float(lon_raw) if lon_raw is not None else None
        except (TypeError, ValueError):
            lat = lon = None
        normalizado.append({
            'codigo': x.get('CD_ESTACAO'),
            'nome': x.get('DC_NOME'),
            'uf': x.get('SG_ESTADO'),
            'tipo': x.get('TP_ESTACAO'),
            'situacao': x.get('CD_SITUACAO'),
            'inicio_operacao': x.get('DT_INICIO_OPERACAO'),
            'fim_operacao': x.get('DT_FIM_OPERACAO'),
            'lat': lat,
            'lon': lon,
        })
    return normalizado


def haversine_km(lat1, lon1, lat2, lon2):
    """Distancia em km entre dois pontos. Usada so em memoria para
    classificar em faixa — nunca grava o valor exato em arquivo
    versionado quando um dos pontos e o centroide das fazendas."""
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def faixa_distancia(dist_km):
    if dist_km < 50:
        return '<50km'
    if dist_km < 100:
        return '50-100km'
    if dist_km < 200:
        return '100-200km'
    return '>200km'


def filtrar_candidatos(catalogo, lat_ref, lon_ref, raio_km=250):
    """Devolve candidatos dentro do raio, com distancia calculada so
    para ordenacao/filtragem em memoria — o chamador decide se
    persiste a faixa (nunca o valor exato, quando lat_ref/lon_ref for
    o centroide das fazendas)."""
    out = []
    for x in catalogo:
        if x['lat'] is None or x['lon'] is None:
            continue
        d = haversine_km(lat_ref, lon_ref, x['lat'], x['lon'])
        if d <= raio_km:
            out.append({**x, 'dist_km': d, 'faixa': faixa_distancia(d)})
    return sorted(out, key=lambda c: c['dist_km'])


def parsear_serie_mensal_de_diarios(registros_diarios, campo_prec='CHUVA'):
    """
    Agrega uma lista de registros diarios (dict com 'DT_MEDICAO'
    'YYYY-MM-DD' e o campo de precipitacao) em totais mensais.

    Regra obrigatoria: um mes com QUALQUER dia faltando, com valor
    None, ou com string vazia e marcado AUSENTE (None no resultado),
    nunca 0.0 — nao ha como distinguir "choveu 0mm" de "dado nao
    coletado" sem a contagem de dias completa do mes.

    NUNCA testado com dado real do INMET nesta fase (ver docs/
    chirps-repr-relatorio.md) — so com mock/sintetico.
    """
    import calendar
    from collections import defaultdict

    por_mes = defaultdict(dict)  # (ano,mes) -> {dia: valor_ou_None}
    for r in registros_diarios:
        data = r.get('DT_MEDICAO')
        if not data or len(data) != 10:
            continue
        try:
            ano, mes, dia = int(data[0:4]), int(data[5:7]), int(data[8:10])
        except ValueError:
            continue
        valor_raw = r.get(campo_prec)
        try:
            valor = float(valor_raw) if valor_raw not in (None, '', 'null') else None
        except (TypeError, ValueError):
            valor = None
        por_mes[(ano, mes)][dia] = valor

    resultado = {}
    for (ano, mes), dias in por_mes.items():
        n_dias_mes = calendar.monthrange(ano, mes)[1]
        dias_cobertos = set(dias.keys())
        if dias_cobertos != set(range(1, n_dias_mes + 1)):
            resultado[(ano, mes)] = None
            continue
        valores = list(dias.values())
        if any(v is None for v in valores):
            resultado[(ano, mes)] = None
            continue
        if any(v < 0 for v in valores):
            resultado[(ano, mes)] = None
            continue
        resultado[(ano, mes)] = round(sum(valores), 2)
    return resultado
