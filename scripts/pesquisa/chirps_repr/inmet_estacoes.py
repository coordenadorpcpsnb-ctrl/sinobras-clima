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


def _poligono_envelope():
    """Carrega o poligono do envelope real das fazendas
    (data/fazendas.geojson) via _farm_geometry — import local para nao
    exigir shapely/pyproj em quem so usa as funcoes de parsing acima."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import _farm_geometry as geo
    return geo.poligono(), geo._TO_UTM


def distancia_borda_envelope_km(lat, lon):
    """
    Distancia em km de um ponto (estacao) até a BORDA mais proxima do
    envelope real das fazendas (data/fazendas.geojson) — nunca até o
    centro/centroide. Ponto dentro do poligono -> 0.0 (esta "dentro",
    nao "a 0km de distancia" no sentido de proximidade external —
    quem chama decide se quer tratar isso como faixa 'dentro').

    So devolve o numero de distancia resultante — nunca imprime nem
    grava o ponto de referencia (vertice/borda) usado no calculo, so a
    estacao (lat/lon, publica) e o numero final.
    """
    from shapely.geometry import Point
    from shapely.ops import transform as shp_transform

    poly, to_utm = _poligono_envelope()
    pt = Point(lon, lat)
    if poly.contains(pt):
        return 0.0
    poly_utm = shp_transform(to_utm, poly)
    pt_utm = shp_transform(to_utm, pt)
    return poly_utm.exterior.distance(pt_utm) / 1000.0


def faixa_distancia_envelope(dist_km, dentro=False):
    """Faixas pedidas para o inventario de estacoes: dentro, <50,
    50-100, 100-200, >200 km (da BORDA do envelope, nao do centro)."""
    if dentro or dist_km <= 0.0:
        return 'dentro'
    if dist_km < 50:
        return '<50km'
    if dist_km < 100:
        return '50-100km'
    if dist_km < 200:
        return '100-200km'
    return '>200km'


def periodo_cobre_quebra(inicio_operacao, fim_operacao, quebra_ini=1985, quebra_fim=2005):
    """
    Classifica a cobertura temporal da estacao em relacao a janela que
    atravessa a quebra de setembro investigada em serie_subst.csv
    (1985-2005, ver docs/chirps-repr-relatorio.md): 'completa' (cobre
    toda a janela), 'parcial' (cobre parte dela) ou 'nenhuma'.

    `inicio_operacao`/`fim_operacao` sao strings 'YYYY-MM-DD' ou None
    (None em fim_operacao = estacao ainda operante, considerada ate
    hoje). Ano invalido/ausente em inicio_operacao -> 'nenhuma' (nunca
    presume cobertura sem dado).
    """
    if not inicio_operacao or len(str(inicio_operacao)) < 4:
        return 'nenhuma'
    try:
        ano_ini = int(str(inicio_operacao)[0:4])
    except ValueError:
        return 'nenhuma'

    if fim_operacao and len(str(fim_operacao)) >= 4:
        try:
            ano_fim = int(str(fim_operacao)[0:4])
        except ValueError:
            ano_fim = 9999
    else:
        ano_fim = 9999  # ainda operante (ou data de fim ilegivel) -> cobre até hoje

    if ano_ini > quebra_fim or ano_fim < quebra_ini:
        return 'nenhuma'
    if ano_ini <= quebra_ini and ano_fim >= quebra_fim:
        return 'completa'
    return 'parcial'


def classificar_prioridade(estacao, dist_km, dentro=False):
    """
    Prioridade ALTA/MEDIA/BAIXA para o inventario de estacoes, exatamente
    conforme pedido:
    - ALTA: convencional (tipo contém 'convencional', case-insensitive)
      + cobertura 'completa' da janela 1985-2005 + distancia <=200km
      (dentro do envelope conta como <=200km).
    - MEDIA: cobertura 'parcial' da janela 1985-2005 (qualquer tipo,
      <=200km), OU automatica com distancia <100km (util para validar
      CHIRPS recente, nao para a quebra historica).
    - BAIXA: qualquer outro caso (inclui 'nenhuma' cobertura e >200km).

    `estacao` e um dict no formato de `carregar_catalogo` (precisa de
    'tipo', 'inicio_operacao', 'fim_operacao').
    """
    tipo = (estacao.get('tipo') or '').lower()
    cobertura = periodo_cobre_quebra(estacao.get('inicio_operacao'), estacao.get('fim_operacao'))
    dist_ok_200 = dentro or dist_km <= 200
    dist_ok_100 = dentro or dist_km < 100

    if 'convencional' in tipo and cobertura == 'completa' and dist_ok_200:
        return 'ALTA'
    if cobertura == 'parcial' and dist_ok_200:
        return 'MEDIA'
    if 'automatica' in tipo and dist_ok_100:
        return 'MEDIA'
    return 'BAIXA'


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
