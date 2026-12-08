#!/usr/bin/env python3
"""
buscar_envelope_e_centroide.py — CHIRPS-REPR, rodada "ponto vs área real".

Busca precipitação mensal 1981-2025 em 2 referências espaciais que
NÃO são o ponto de produção (FAZENDAS_LAT/LON = -7.80/-47.95, fora do
envelope real das fazendas):

  B = zonal sobre o envelope real (data/fazendas.geojson), via
      `buscar_prec_chirps_zonal` — reuso direto, sem alterar _chirps.py.
  C = ponto único no CENTROIDE do envelope real, via
      `_geometria_ponto` + `_buscar_prec_chirps_geom` (CHIRPS) e uma
      chamada equivalente ao Open-Meteo archive API (ERA5-Land) —
      mesma lógica de `_openmeteo.py::buscar_prec_openmeteo`, mas
      parametrizada por lat/lon em vez do FAZENDAS_LAT/LON fixo;
      _openmeteo.py não é importado nem alterado.

O centroide é calculado em memória (shapely) e NUNCA é impresso,
logado ou gravado em nenhum arquivo — nos CSVs de saída ele aparece
só como rótulo de fonte ('CHIRPS-centroide_envelope',
'ERA5-centroide_envelope'), nunca como valor numérico. Os CSVs de
saída têm só [ano, mes, prec, fonte] — nenhuma coordenada.

Quebrado em blocos de ~10 anos (mesma disciplina de
backfill_chirps_historico.py: ClimateSERV rejeita pedidos muito
longos numa única chamada síncrona) para CHIRPS; Open-Meteo aceita o
intervalo inteiro numa única chamada (mesma disciplina de
_openmeteo.py::buscar_prec_openmeteo).

Progresso salvo incrementalmente. Não faz parte do pipeline
automático — execução manual, só para esta pesquisa.
"""

import json
import sys
import time
import urllib.request
from calendar import monthrange
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

from _chirps import _buscar_prec_chirps_geom, _geometria_ponto  # noqa: E402
from _chirps import buscar_prec_chirps_zonal  # noqa: E402
from _farm_geometry import poligono  # noqa: E402

OUT_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr'
OUT_DIR.mkdir(parents=True, exist_ok=True)

PERIODOS = [
    (1981, 1, 1990, 12),
    (1991, 1, 2000, 12),
    (2001, 1, 2010, 12),
    (2011, 1, 2020, 12),
    (2021, 1, 2025, 12),
]


def _centroide_em_memoria():
    """Retorna (lat, lon) do centroide do envelope real — só em memória,
    nunca impresso nem gravado. Ordem GeoJSON é [lon, lat]."""
    c = poligono().centroid
    return c.y, c.x


def _buscar_bloco_com_retentativa(fn_bloco, rotulo_bloco, tentativas=3, espera_s=20):
    for t in range(tentativas):
        df = fn_bloco()
        if not df.empty:
            return df
        print(f"  {rotulo_bloco}: falhou, tentativa {t + 1}/{tentativas}")
        if t < tentativas - 1:
            time.sleep(espera_s)
    return pd.DataFrame(columns=['ano', 'mes', 'prec', 'fonte'])


def buscar_chirps_zonal_b(caminho_saida):
    """B — CHIRPS zonal sobre o envelope real, 1981-2025, em blocos de ~10 anos."""
    if caminho_saida.exists():
        print(f"  B (zonal) já existe em {caminho_saida.name}, pulando.")
        return pd.read_csv(caminho_saida)

    blocos = []
    for y_ini, m_ini, y_fim, m_fim in PERIODOS:
        rotulo = f"B-zonal {m_ini:02d}/{y_ini}-{m_fim:02d}/{y_fim}"
        print(f"=== {rotulo} ===")
        df = _buscar_bloco_com_retentativa(
            lambda y_ini=y_ini, m_ini=m_ini, y_fim=y_fim, m_fim=m_fim:
                buscar_prec_chirps_zonal(y_ini, m_ini, y_fim, m_fim),
            rotulo)
        if not df.empty:
            blocos.append(df[['ano', 'mes', 'prec', 'fonte']])
            pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes']).to_csv(caminho_saida, index=False)
            print(f"  OK: {len(df)} meses")
        else:
            print(f"  DESISTINDO deste bloco: {rotulo}")
        time.sleep(5)

    return pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes']) if blocos else pd.DataFrame(
        columns=['ano', 'mes', 'prec', 'fonte'])


def buscar_chirps_centroide_c(caminho_saida, lat, lon):
    """C — CHIRPS ponto único no centroide do envelope, 1981-2025, em blocos de ~10 anos."""
    if caminho_saida.exists():
        print(f"  C-CHIRPS (centroide) já existe em {caminho_saida.name}, pulando.")
        return pd.read_csv(caminho_saida)

    geom = _geometria_ponto(lat, lon)
    blocos = []
    for y_ini, m_ini, y_fim, m_fim in PERIODOS:
        rotulo = f"C-CHIRPS-centroide {m_ini:02d}/{y_ini}-{m_fim:02d}/{y_fim}"
        print(f"=== {rotulo} ===")
        ultimo_dia = monthrange(y_fim, m_fim)[1]
        ini = f'{m_ini:02d}/01/{y_ini}'
        fim = f'{m_fim:02d}/{ultimo_dia:02d}/{y_fim}'
        df = _buscar_bloco_com_retentativa(
            lambda ini=ini, fim=fim, y_ini=y_ini, m_ini=m_ini, y_fim=y_fim, m_fim=m_fim:
                _buscar_prec_chirps_geom(ini, fim, geom, y_ini, m_ini, y_fim, m_fim, rotulo='centroide_envelope'),
            rotulo)
        if not df.empty:
            df = df.copy()
            df['fonte'] = 'CHIRPS-centroide_envelope'
            blocos.append(df[['ano', 'mes', 'prec', 'fonte']])
            pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes']).to_csv(caminho_saida, index=False)
            print(f"  OK: {len(df)} meses")
        else:
            print(f"  DESISTINDO deste bloco: {rotulo}")
        time.sleep(5)

    return pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes']) if blocos else pd.DataFrame(
        columns=['ano', 'mes', 'prec', 'fonte'])


def _validar_e_agregar_dias_openmeteo_local(tempos, valores):
    """Cópia mínima e local da disciplina de validação diária do
    Open-Meteo (mesmo critério de _openmeteo.py::_validar_e_agregar_dias_openmeteo,
    reimplementada aqui só para não importar _openmeteo.py, que fixa
    FAZENDAS_LAT/LON no módulo)."""
    from datetime import datetime
    import math
    por_mes = {}
    meses_invalidados = set()
    for t_str, v in zip(tempos, valores):
        try:
            dt = datetime.strptime(str(t_str), '%Y-%m-%d').date()
        except (ValueError, TypeError):
            continue
        chave = (dt.year, dt.month)
        if v is None:
            meses_invalidados.add(chave)
            continue
        try:
            v_f = float(v)
        except (TypeError, ValueError):
            meses_invalidados.add(chave)
            continue
        if not math.isfinite(v_f) or v_f < 0:
            meses_invalidados.add(chave)
            continue
        dias_do_mes = por_mes.setdefault(chave, {})
        if dt.day in dias_do_mes:
            meses_invalidados.add(chave)
            continue
        dias_do_mes[dt.day] = v_f

    linhas = []
    for (ano, mes), dias_validos in por_mes.items():
        if (ano, mes) in meses_invalidados:
            continue
        n_dias_mes = monthrange(ano, mes)[1]
        if len(dias_validos) != n_dias_mes:
            continue
        linhas.append({'ano': ano, 'mes': mes, 'prec': round(sum(dias_validos.values()), 1)})
    return pd.DataFrame(linhas, columns=['ano', 'mes', 'prec'])


def buscar_era5_centroide_c(caminho_saida, lat, lon):
    """C — ERA5-Land (Open-Meteo archive) no centroide do envelope, 1981-2025,
    uma única chamada (mesma disciplina de buscar_prec_openmeteo: pedir o
    intervalo inteiro de uma vez evita rate limit)."""
    if caminho_saida.exists():
        print(f"  C-ERA5 (centroide) já existe em {caminho_saida.name}, pulando.")
        return pd.read_csv(caminho_saida)

    url = (
        f"https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={lat}&longitude={lon}"
        f"&start_date=1981-01-01&end_date=2025-12-31"
        f"&daily=precipitation_sum&timezone=America%2FSao_Paulo"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "sinobras-clima-pesquisa/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
        tempos = data["daily"]["time"]
        valores = data["daily"]["precipitation_sum"]
        mensal = _validar_e_agregar_dias_openmeteo_local(tempos, valores)
        mensal['fonte'] = 'ERA5-centroide_envelope'
        mensal.to_csv(caminho_saida, index=False)
        print(f"  OK: {len(mensal)} meses")
        return mensal
    except Exception as e:
        print(f"  ⚠ Open-Meteo (centroide) indisponível: {e}")
        return pd.DataFrame(columns=['ano', 'mes', 'prec', 'fonte'])


def main():
    lat, lon = _centroide_em_memoria()  # nunca impresso, nunca gravado

    print("=== B: CHIRPS zonal sobre o envelope real ===")
    buscar_chirps_zonal_b(OUT_DIR / 'chirps_zonal_B_1981_2025.csv')

    print("\n=== C: CHIRPS ponto único no centroide do envelope ===")
    buscar_chirps_centroide_c(OUT_DIR / 'chirps_centroide_C_1981_2025.csv', lat, lon)

    print("\n=== C: ERA5-Land no centroide do envelope ===")
    buscar_era5_centroide_c(OUT_DIR / 'era5_centroide_C_1981_2025.csv', lat, lon)

    print("\nCONCLUÍDO.")


if __name__ == '__main__':
    main()
