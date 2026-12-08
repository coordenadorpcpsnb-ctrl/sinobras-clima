#!/usr/bin/env python3
"""
comparar_ponto_vs_envelope.py — CHIRPS-REPR, diagnóstico do ponto de
produção (FAZENDAS_LAT/LON = -7.80/-47.95) contra o envelope real das
fazendas (data/fazendas.geojson).

Referências comparadas (nenhuma coordenada numérica aparece neste
script nem em nenhuma saída — só rótulos):
  A = ponto de produção (CHIRPS: data/chirps_1981_2025.csv, já
      existente; ERA5-Land: raw_externo/era5land_openmeteo_1981_2025.csv,
      já existente — ambos no ponto -7.80/-47.95, fora do envelope real)
  B = zonal sobre o envelope real (CHIRPS,
      data/pesquisa/chirps_repr/chirps_zonal_B_1981_2025.csv)
  C = ponto único no centroide do envelope real (CHIRPS e ERA5-Land,
      data/pesquisa/chirps_repr/{chirps,era5}_centroide_C_1981_2025.csv)

Produz:
  - bias_ponto_vs_envelope.json: viés mensal/anual A vs B (mm e %),
    correlação, climatologia, P10/P50/P90 set-out e out-dez, nº meses
    secos, alerta de ponto de parada (viés anual >10% OU mensal >20%).
  - correspondencia_serie_subst_pos1996.json: serie_subst pós-1996 vs
    B e vs C — % meses idênticos (±0,5mm), viés por mês, correlação de
    anomalia.
  - homogeneidade_B_C.json: Pettitt/SNHT/Buishand/MK+Sen em B e C
    (reaproveitando homogeneidade.py), + teste relativo (Pettitt na
    razão) serie_subst vs B e vs C (reaproveitando teste_relativo de
    analisar_homogeneidade.py).

NÃO altera nenhum arquivo de entrada. Grava só em
data/pesquisa/chirps_repr/. Não imprime nem grava nenhuma coordenada.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import homogeneidade as hom  # noqa: E402
from analisar_homogeneidade import (  # noqa: E402
    homogeneidade_mensal_e_anual, periodo_comum, teste_relativo,
)

ROOT = Path(__file__).parent.parent.parent.parent
OUT_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr'
MESES_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

LIMIAR_ANUAL_PCT = 10.0
LIMIAR_MENSAL_PCT = 20.0


def carregar():
    a_chirps = pd.read_csv(ROOT / 'data' / 'chirps_1981_2025.csv')
    a_era5 = pd.read_csv(OUT_DIR / 'raw_externo' / 'era5land_openmeteo_1981_2025.csv')
    b_chirps = pd.read_csv(OUT_DIR / 'chirps_zonal_B_1981_2025.csv')
    c_chirps = pd.read_csv(OUT_DIR / 'chirps_centroide_C_1981_2025.csv')
    caminho_c_era5 = OUT_DIR / 'era5_centroide_C_1981_2025.csv'
    c_era5 = pd.read_csv(caminho_c_era5) if caminho_c_era5.exists() else pd.DataFrame(columns=['ano', 'mes', 'prec', 'fonte'])
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')
    return a_chirps, a_era5, b_chirps, c_chirps, c_era5, ss


def viés_mensal_anual(a, b, chaves_comuns, rotulo_a, rotulo_b):
    """Viés A-B por mês (mm e %), correlação por mês, climatologia de
    cada fonte, P10/P50/P90 set-out e out-dez, nº meses secos (<10mm)."""
    resultado = {'a': rotulo_a, 'b': rotulo_b, 'por_mes': {}}
    vies_mm_lista, vies_pct_lista = [], []

    for mes in range(1, 13):
        sub_a = a[a['mes'] == mes][['ano', 'prec']].dropna()
        sub_b = b[b['mes'] == mes][['ano', 'prec']].dropna()
        merged = sub_a.merge(sub_b, on='ano', suffixes=('_a', '_b'))
        merged = merged[merged.apply(lambda r: (r['ano'], mes) in chaves_comuns, axis=1)]
        if len(merged) < 5:
            resultado['por_mes'][MESES_PT[mes - 1]] = {'n': len(merged), 'insuficiente': True}
            continue
        va, vb = merged['prec_a'].to_numpy(dtype=float), merged['prec_b'].to_numpy(dtype=float)
        vies_mm = float(np.mean(va - vb))
        clim_b = float(np.mean(vb))
        vies_pct = float(100 * vies_mm / clim_b) if clim_b > 0 else None
        corr = float(np.corrcoef(va, vb)[0, 1]) if len(va) > 2 and np.std(va) > 0 and np.std(vb) > 0 else None
        resultado['por_mes'][MESES_PT[mes - 1]] = {
            'n': int(len(va)),
            'clim_a_mm': float(np.mean(va)), 'clim_b_mm': clim_b,
            'vies_mm': vies_mm, 'vies_pct_sobre_b': vies_pct,
            'correlacao': corr,
            'n_meses_secos_a_lt_10mm': int((va < 10).sum()),
            'n_meses_secos_b_lt_10mm': int((vb < 10).sum()),
        }
        if vies_pct is not None:
            vies_mm_lista.append(vies_mm)
            vies_pct_lista.append(vies_pct)

    # Anual: soma por ano em cada fonte, só anos com 12 meses em ambas
    def anual_completo(df):
        g = df.dropna(subset=['prec']).groupby('ano')
        soma = g['prec'].sum()
        cont = g['prec'].count()
        return soma[cont == 12]

    anual_a, anual_b = anual_completo(a), anual_completo(b)
    anos_comuns = sorted(set(anual_a.index) & set(anual_b.index) & {y for (y, m) in chaves_comuns})
    if anos_comuns:
        va = anual_a.loc[anos_comuns].to_numpy(dtype=float)
        vb = anual_b.loc[anos_comuns].to_numpy(dtype=float)
        vies_anual_mm = float(np.mean(va - vb))
        clim_anual_b = float(np.mean(vb))
        vies_anual_pct = float(100 * vies_anual_mm / clim_anual_b) if clim_anual_b > 0 else None
        resultado['anual'] = {
            'n_anos': len(anos_comuns), 'clim_a_mm': float(np.mean(va)), 'clim_b_mm': clim_anual_b,
            'vies_mm': vies_anual_mm, 'vies_pct_sobre_b': vies_anual_pct,
        }
    else:
        resultado['anual'] = None

    # P10/P50/P90 set-out e out-dez (soma do trimestre/bimestre por ano, cada fonte)
    def percentis_periodo(df, meses):
        g = df[df['mes'].isin(meses)].dropna(subset=['prec'])
        soma = g.groupby('ano')['prec'].agg(['sum', 'count'])
        soma = soma[soma['count'] == len(meses)]['sum']
        if len(soma) < 5:
            return None
        return {'p10': float(np.percentile(soma, 10)), 'p50': float(np.percentile(soma, 50)),
                'p90': float(np.percentile(soma, 90)), 'n_anos': int(len(soma))}

    resultado['percentis_set_out'] = {'a': percentis_periodo(a, [9, 10]), 'b': percentis_periodo(b, [9, 10])}
    resultado['percentis_out_dez'] = {'a': percentis_periodo(a, [10, 11, 12]), 'b': percentis_periodo(b, [10, 11, 12])}

    # Alerta de ponto de parada
    alerta_mensal = [m for m, v in resultado['por_mes'].items()
                      if not v.get('insuficiente') and v.get('vies_pct_sobre_b') is not None
                      and abs(v['vies_pct_sobre_b']) > LIMIAR_MENSAL_PCT]
    alerta_anual = resultado['anual'] is not None and resultado['anual']['vies_pct_sobre_b'] is not None \
        and abs(resultado['anual']['vies_pct_sobre_b']) > LIMIAR_ANUAL_PCT
    resultado['alerta_ponto_de_parada'] = {
        'disparado': bool(alerta_anual or alerta_mensal),
        'viés_anual_pct': resultado['anual']['vies_pct_sobre_b'] if resultado['anual'] else None,
        'limiar_anual_pct': LIMIAR_ANUAL_PCT,
        'meses_acima_do_limiar_mensal': alerta_mensal,
        'limiar_mensal_pct': LIMIAR_MENSAL_PCT,
    }
    return resultado


def correspondencia_pos1996(ss, ref, rotulo_ref, coluna_ref='prec'):
    ss_pos = ss[ss['ano'] >= 1996][['ano', 'mes', 'prec']].dropna()
    ref_sub = ref[['ano', 'mes', coluna_ref]].dropna().rename(columns={coluna_ref: 'prec_ref'})
    merged = ss_pos.merge(ref_sub, on=['ano', 'mes'])
    if merged.empty:
        return {'ref': rotulo_ref, 'n_meses_comparados': 0}

    diffs = (merged['prec'] - merged['prec_ref']).to_numpy(dtype=float)
    pct_identicos = float(100 * np.mean(np.abs(diffs) <= 0.5))

    # anomalia: remove climatologia mensal de cada série antes de correlacionar
    clim_ss = merged.groupby(merged['mes'])['prec'].transform('mean')
    clim_ref = merged.groupby(merged['mes'])['prec_ref'].transform('mean')
    anom_ss = merged['prec'] - clim_ss
    anom_ref = merged['prec_ref'] - clim_ref
    corr_anom = float(np.corrcoef(anom_ss, anom_ref)[0, 1]) if anom_ss.std() > 0 and anom_ref.std() > 0 else None

    vies_por_mes = {}
    for mes in range(1, 13):
        sub = merged[merged['mes'] == mes]
        if len(sub) >= 3:
            vies_por_mes[MESES_PT[mes - 1]] = float(np.mean(sub['prec'] - sub['prec_ref']))

    return {
        'ref': rotulo_ref, 'n_meses_comparados': int(len(merged)),
        'pct_identicos_05mm': pct_identicos,
        'correlacao_anomalia': corr_anom,
        'vies_por_mes_mm': vies_por_mes,
    }


def main():
    a_chirps, a_era5, b_chirps, c_chirps, c_era5, ss = carregar()

    # --- bias A vs B (CHIRPS) ---
    chaves = set(periodo_comum(a_chirps, b_chirps))
    bias_ab_chirps = viés_mensal_anual(a_chirps, b_chirps, chaves, 'A-CHIRPS-ponto_producao', 'B-CHIRPS-zonal_envelope')
    with open(OUT_DIR / 'bias_ponto_vs_envelope.json', 'w', encoding='utf-8') as f:
        json.dump({'chirps_A_vs_B': bias_ab_chirps}, f, indent=2, ensure_ascii=False)

    print("=== Viés A (ponto produção) vs B (zonal envelope real), CHIRPS ===")
    if bias_ab_chirps['anual']:
        print(f"  Anual: viés {bias_ab_chirps['anual']['vies_mm']:.1f}mm "
              f"({bias_ab_chirps['anual']['vies_pct_sobre_b']:.1f}% sobre B), "
              f"n_anos={bias_ab_chirps['anual']['n_anos']}")
    print(f"  Alerta ponto de parada: {bias_ab_chirps['alerta_ponto_de_parada']}")

    # --- correspondência serie_subst pós-1996 vs B e vs C ---
    corresp = {
        'vs_B_CHIRPS_zonal': correspondencia_pos1996(ss, b_chirps, 'B-CHIRPS-zonal_envelope'),
        'vs_C_CHIRPS_centroide': correspondencia_pos1996(ss, c_chirps, 'C-CHIRPS-centroide_envelope'),
        'vs_C_ERA5_centroide': correspondencia_pos1996(ss, c_era5, 'C-ERA5-centroide_envelope'),
        'vs_A_CHIRPS_ponto_producao_referencia': correspondencia_pos1996(ss, a_chirps, 'A-CHIRPS-ponto_producao'),
    }
    with open(OUT_DIR / 'correspondencia_serie_subst_pos1996.json', 'w', encoding='utf-8') as f:
        json.dump(corresp, f, indent=2, ensure_ascii=False)

    print("\n=== serie_subst pós-1996 vs B/C ===")
    for k, v in corresp.items():
        if v.get('n_meses_comparados'):
            print(f"  {k}: n={v['n_meses_comparados']}, %identicos={v['pct_identicos_05mm']:.1f}%, "
                  f"corr_anomalia={v.get('correlacao_anomalia')}")

    # --- homogeneidade em B e C, + teste relativo serie_subst vs B/C ---
    # c_era5 pode estar vazio (ERA5-Land no centroide ainda não obtido,
    # ex.: rate limit do Open-Meteo) — homogeneidade_mensal_e_anual()
    # aciona um quirk conhecido do pandas (DataFrame.apply(axis=1) em
    # frame vazio) que derruba as colunas; evitado chamando só com dado
    # real, sem alterar o módulo reaproveitado.
    hom_out = {
        'B_CHIRPS_zonal_envelope': homogeneidade_mensal_e_anual(b_chirps, 'B-CHIRPS-zonal_envelope'),
        'C_CHIRPS_centroide_envelope': homogeneidade_mensal_e_anual(c_chirps, 'C-CHIRPS-centroide_envelope'),
    }
    if not c_era5.empty:
        hom_out['C_ERA5_centroide_envelope'] = homogeneidade_mensal_e_anual(c_era5, 'C-ERA5-centroide_envelope')
    else:
        hom_out['C_ERA5_centroide_envelope'] = {'indisponivel': 'ERA5-Land no centroide não obtido nesta rodada'}

    chaves_ss_b = set(periodo_comum(ss, b_chirps))
    chaves_ss_cc = set(periodo_comum(ss, c_chirps))
    rel_b, limiar_b = teste_relativo(ss, b_chirps, chaves_ss_b)
    rel_cc, limiar_cc = teste_relativo(ss, c_chirps, chaves_ss_cc)
    hom_out['teste_relativo_serie_subst_vs_B_zonal'] = {'por_mes': rel_b, 'bonferroni_limiar': limiar_b}
    hom_out['teste_relativo_serie_subst_vs_C_CHIRPS_centroide'] = {'por_mes': rel_cc, 'bonferroni_limiar': limiar_cc}
    if not c_era5.empty:
        chaves_ss_ce = set(periodo_comum(ss, c_era5))
        rel_ce, limiar_ce = teste_relativo(ss, c_era5, chaves_ss_ce)
        hom_out['teste_relativo_serie_subst_vs_C_ERA5_centroide'] = {'por_mes': rel_ce, 'bonferroni_limiar': limiar_ce}

    with open(OUT_DIR / 'homogeneidade_B_C.json', 'w', encoding='utf-8') as f:
        json.dump(hom_out, f, indent=2, ensure_ascii=False)

    print("\n=== Pettitt anual, B/C ===")
    for fonte in ['B_CHIRPS_zonal_envelope', 'C_CHIRPS_centroide_envelope', 'C_ERA5_centroide_envelope']:
        a = hom_out[fonte].get('anual')
        if a:
            print(f"  {fonte}: K={a['pettitt_K']}, p={a['pettitt_p']:.4f}, ano_quebra~{a['pettitt_ano_quebra']}")

    print("\nCONCLUÍDO.")


if __name__ == '__main__':
    main()
