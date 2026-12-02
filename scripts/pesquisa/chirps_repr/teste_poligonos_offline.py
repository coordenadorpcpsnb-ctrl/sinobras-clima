#!/usr/bin/env python3
"""
teste_poligonos_offline.py — Fase CHIRPS-REPR: compara serie_subst.csv
pós-1996 com CHIRPS calculado sobre os polígonos REAIS das fazendas,
em vez do envelope público (data/fazendas.geojson) ou do ponto único de
produção.

ESTE SCRIPT NÃO DEVE RODAR NO AMBIENTE DO REPOSITÓRIO — exige um
arquivo com os perímetros reais das fazendas, que não é (e nunca deve
ser) versionado aqui. Rode isto SÓ localmente, na sua máquina, com o
arquivo apontado por SINOBRAS_FAZENDAS_PATH. Instruções de execução no
Windows: ver docs/chirps-repr-teste-offline.md.

Garantia de privacidade: este script NUNCA grava coordenada, nome de
fazenda ou série por fazenda em nenhum arquivo. Só grava a série
REGIONAL agregada (já achatada, sem identificar fazenda individual) e
as métricas de comparação, em data/pesquisa/chirps_repr/offline/.

Formato esperado do arquivo em SINOBRAS_FAZENDAS_PATH: GeoJSON
FeatureCollection, uma feature por fazenda (Polygon ou MultiPolygon),
WGS84 (EPSG:4326). Qualquer atributo em 'properties' (nome, id) é
ignorado — nunca lido para os arquivos de saída.

Fontes de raster testadas (best-effort — se uma não estiver disponível
para um mês, esse mês fica ausente nessa fonte, nunca vira zero):
  - CHIRPS v3.0 mensal (COG): data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/
  - CHIRPS-2.0 "clássico" mensal (tif): data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/tifs/
    (mesma família usada em produção via ClimateSERV — aqui baixado
    direto, para poder fazer as 3 variantes de agregação por polígono,
    o que a API do ClimateSERV não expõe por fazenda individual).
"""

import json
import os
import sys
import tempfile
import urllib.request
from calendar import monthrange
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent.parent
SERIE_SUBST_PATH = ROOT / 'data' / 'serie_subst.csv'
SAIDA_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'offline'

ENV_VAR_POLIGONOS = 'SINOBRAS_FAZENDAS_PATH'

CHIRPS_V3_COG_URL = (
    'https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/'
    'chirps-v3.0.{ano}.{mes:02d}.cog'
)
CHIRPS_V2_CLASSIC_URL = (
    'https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/tifs/'
    'chirps-v2.0.{ano}.{mes:02d}.tif.gz'
)

PRIMEIRO_ANO_POS_1996 = 1996


# ───────────────────────────── polígonos ──────────────────────────────

def carregar_poligonos_reais(caminho):
    """
    Lê o GeoJSON apontado por `caminho` e retorna lista de geometrias
    shapely (uma por fazenda). Nunca lê/retorna 'properties' — só a
    geometria. Lança FileNotFoundError/ValueError com mensagem clara se
    o arquivo não existir ou não tiver o formato esperado.
    """
    from shapely.geometry import shape

    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(
            f"arquivo de polígonos não encontrado em '{caminho}' "
            f"(variável de ambiente {ENV_VAR_POLIGONOS})"
        )
    with open(caminho, encoding='utf-8') as f:
        gj = json.load(f)

    if gj.get('type') != 'FeatureCollection' or not gj.get('features'):
        raise ValueError(
            f"'{caminho}' não é um GeoJSON FeatureCollection com features "
            "(uma por fazenda)"
        )
    geoms = [shape(feat['geometry']) for feat in gj['features']]
    if not geoms:
        raise ValueError(f"'{caminho}' não tem nenhuma feature de geometria")
    return geoms


def _area_ha(geom):
    import pyproj
    from shapely.ops import transform
    to_utm = pyproj.Transformer.from_crs(
        'EPSG:4326', 'EPSG:32723', always_xy=True
    ).transform
    return transform(to_utm, geom).area / 10000


# ───────────────────────────── raster ──────────────────────────────

def _baixar_raster(url, timeout_segundos=180):
    """Baixa um raster (tif/cog, possivelmente .gz) para um arquivo
    temporário. Retorna o Path ou None se a URL não existir/falhar
    (nunca levanta por 404 — isso é esperado para meses sem cobertura
    de uma fonte específica)."""
    import gzip
    import shutil

    sufixo = '.tif.gz' if url.endswith('.gz') else Path(url).suffix or '.tif'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'sinobras-clima-pesquisa/1.0'})
        with urllib.request.urlopen(req, timeout=timeout_segundos) as r:
            dados = r.read()
    except Exception:
        return None

    tmp_bruto = Path(tempfile.mktemp(suffix=sufixo))
    tmp_bruto.write_bytes(dados)

    if sufixo == '.tif.gz':
        tmp_tif = Path(tempfile.mktemp(suffix='.tif'))
        try:
            with gzip.open(tmp_bruto, 'rb') as fin, open(tmp_tif, 'wb') as fout:
                shutil.copyfileobj(fin, fout)
        finally:
            tmp_bruto.unlink(missing_ok=True)
        return tmp_tif
    return tmp_bruto


def zonal_stats_por_poligono(raster_path, geoms):
    """
    Roda rasterstats.zonal_stats para CADA polígono (fazenda)
    separadamente, com `raster_out=True` para também poder calcular a
    média de todos os pixels pooled. Retorna lista de dicts
    {'mean', 'count', 'pixels': np.array} — um por fazenda, na MESMA
    ordem de `geoms` (nunca associado a nome/id de fazenda no retorno
    dos agregados finais, só usado internamente aqui).
    """
    from rasterstats import zonal_stats
    from shapely.geometry import mapping

    resultados = []
    for geom in geoms:
        stats = zonal_stats(
            mapping(geom), str(raster_path),
            stats=['mean', 'count'], nodata=-9999, raster_out=True,
        )
        if not stats or stats[0]['mean'] is None or stats[0]['count'] == 0:
            resultados.append({'mean': None, 'count': 0, 'pixels': np.array([])})
            continue
        arr = stats[0]['mini_raster_array']
        valido = arr.compressed() if hasattr(arr, 'compressed') else arr[np.isfinite(arr)]
        resultados.append({
            'mean': float(stats[0]['mean']),
            'count': int(stats[0]['count']),
            'pixels': np.asarray(valido, dtype=float),
        })
    return resultados


def agregar_tres_variantes(resultados_por_fazenda, areas_ha):
    """
    A partir da lista de resultados por fazenda (zonal_stats_por_poligono)
    e das áreas correspondentes (mesma ordem), calcula as 3 variantes
    pedidas. Faltando TODAS as fazendas no mês, retorna None nas 3
    (ausente, nunca zero).
    """
    validos = [(r, a) for r, a in zip(resultados_por_fazenda, areas_ha) if r['mean'] is not None]
    if not validos:
        return {'media_simples': None, 'media_ponderada_area': None, 'media_todos_pixels': None}

    medias = [r['mean'] for r, _ in validos]
    areas = [a for _, a in validos]

    media_simples = float(np.mean(medias))
    media_ponderada = float(np.average(medias, weights=areas))

    todos_pixels = np.concatenate([r['pixels'] for r, _ in validos if r['pixels'].size > 0])
    media_todos_pixels = float(np.mean(todos_pixels)) if todos_pixels.size > 0 else None

    return {
        'media_simples': media_simples,
        'media_ponderada_area': media_ponderada,
        'media_todos_pixels': media_todos_pixels,
    }


# ───────────────────────────── série mensal ──────────────────────────────

def construir_serie_regional(geoms, ano_ini, mes_ini, ano_fim, mes_fim, fonte):
    """
    Para cada mês no intervalo, baixa o raster de `fonte` ('v2' ou
    'v3'), roda zonal_stats_por_poligono + agregar_tres_variantes.
    Retorna DataFrame [ano, mes, media_simples, media_ponderada_area,
    media_todos_pixels] — só a série regional, nunca por fazenda.
    """
    areas_ha = [_area_ha(g) for g in geoms]
    template = CHIRPS_V3_COG_URL if fonte == 'v3' else CHIRPS_V2_CLASSIC_URL

    linhas = []
    ano, mes = ano_ini, mes_ini
    while (ano, mes) <= (ano_fim, mes_fim):
        url = template.format(ano=ano, mes=mes)
        raster_path = _baixar_raster(url)
        if raster_path is None:
            linhas.append({'ano': ano, 'mes': mes,
                            'media_simples': None, 'media_ponderada_area': None,
                            'media_todos_pixels': None})
        else:
            try:
                res = zonal_stats_por_poligono(raster_path, geoms)
                agregados = agregar_tres_variantes(res, areas_ha)
                linhas.append({'ano': ano, 'mes': mes, **agregados})
            finally:
                raster_path.unlink(missing_ok=True)
        mes += 1
        if mes > 12:
            mes = 1
            ano += 1
    return pd.DataFrame(linhas)


# ───────────────────────────── comparação ──────────────────────────────

def comparar_com_serie_subst(serie_regional_df, coluna_variante):
    """
    Compara uma variante da série regional (coluna_variante em
    serie_regional_df) com serie_subst.csv pós-1996, mês a mês.
    Retorna dict com viés médio por mês-calendário (1-12), % de meses
    idênticos (diferença absoluta < 0,5mm) e correlação de Pearson —
    ignora meses ausentes em qualquer uma das duas séries (nunca trata
    ausência como zero).
    """
    subst = pd.read_csv(SERIE_SUBST_PATH)
    subst = subst[subst['ano'] >= PRIMEIRO_ANO_POS_1996][['ano', 'mes', 'prec']]

    m = serie_regional_df.merge(subst, on=['ano', 'mes'], how='inner')
    m = m.dropna(subset=[coluna_variante, 'prec'])
    if m.empty:
        return {'n_meses_comparados': 0, 'vies_por_mes': {}, 'pct_identicos': None, 'correlacao': None}

    diff = m[coluna_variante] - m['prec']
    vies_por_mes = {
        int(mc): round(float(g.mean()), 2)
        for mc, g in diff.groupby(m['mes'])
    }
    pct_identicos = round(100.0 * (diff.abs() < 0.5).mean(), 1)
    correlacao = round(float(m[coluna_variante].corr(m['prec'])), 4) if len(m) >= 3 else None

    return {
        'n_meses_comparados': int(len(m)),
        'vies_por_mes': vies_por_mes,
        'pct_identicos': pct_identicos,
        'correlacao': correlacao,
    }


# ───────────────────────────── main ──────────────────────────────

def main():
    caminho = os.environ.get(ENV_VAR_POLIGONOS)
    if not caminho:
        print(
            f"\n  ⚠ Variável de ambiente {ENV_VAR_POLIGONOS} não definida.\n"
            f"  Este script precisa de um arquivo GeoJSON com os perímetros\n"
            f"  reais das fazendas (fora deste repositório — nunca versionado).\n"
            f"  Defina {ENV_VAR_POLIGONOS} apontando para esse arquivo e rode de novo.\n"
            f"  Ver docs/chirps-repr-teste-offline.md para instruções no Windows.\n"
        )
        return 1

    try:
        geoms = carregar_poligonos_reais(caminho)
    except (FileNotFoundError, ValueError) as e:
        print(f"\n  ❌ {e}\n")
        return 1

    print(f"  {len(geoms)} polígono(s) carregado(s) de {ENV_VAR_POLIGONOS} (coordenadas não serão gravadas)")

    ultimo_ano_mes = pd.read_csv(SERIE_SUBST_PATH)[['ano', 'mes']].iloc[-1]
    ano_fim, mes_fim = int(ultimo_ano_mes['ano']), int(ultimo_ano_mes['mes'])

    SAIDA_DIR.mkdir(parents=True, exist_ok=True)
    resultado_final = {}

    for fonte in ('v3', 'v2'):
        print(f"\n  === CHIRPS {fonte} ===")
        serie = construir_serie_regional(
            geoms, PRIMEIRO_ANO_POS_1996, 1, ano_fim, mes_fim, fonte=fonte
        )
        serie_path = SAIDA_DIR / f'serie_regional_chirps_{fonte}.csv'
        serie.to_csv(serie_path, index=False)
        print(f"  série regional salva em {serie_path} ({serie[['media_simples']].notna().sum().iloc[0]} meses válidos)")

        metricas_fonte = {}
        for variante in ('media_simples', 'media_ponderada_area', 'media_todos_pixels'):
            metricas_fonte[variante] = comparar_com_serie_subst(serie, variante)
        resultado_final[f'chirps_{fonte}'] = metricas_fonte

    metricas_path = SAIDA_DIR / 'metricas_comparacao.json'
    with open(metricas_path, 'w', encoding='utf-8') as f:
        json.dump(resultado_final, f, ensure_ascii=False, indent=2)
    print(f"\n  ✅ métricas de comparação salvas em {metricas_path}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
