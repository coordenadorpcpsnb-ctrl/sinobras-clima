#!/usr/bin/env python3
"""
analisar_homogeneidade.py — Fase CHIRPS-REPR.

Aplica Pettitt/SNHT/Buishand/Mann-Kendall+Sen a:
  - serie_subst['prec']            (data/serie_subst.csv, SOMENTE LEITURA)
  - chirps_1981_2025['prec']       (data/chirps_1981_2025.csv, ja existia)
  - era5land['prec']               (data/pesquisa/chirps_repr/raw_externo/,
                                     obtido nesta fase via Open-Meteo)
  - 3 colunas municipais           (data/master_monthly.csv, SOMENTE LEITURA,
                                     so diagnostico — nao confirmadas posto)

Testes relativos serie_subst vs. CHIRPS e vs. ERA5-Land (razao/diferenca
mes a mes), com Bonferroni e FDR sobre os 12 testes mensais.

NAO altera nenhum arquivo de entrada. Grava somente em
data/pesquisa/chirps_repr/.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import homogeneidade as hom  # noqa: E402

ROOT = Path(__file__).parent.parent.parent.parent
OUT_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr'
MESES_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

ANO_FIM_PRE = 1995  # 1981-1995 vs 1996-presente, consistente com achados anteriores


def carregar_series():
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')
    chirps = pd.read_csv(ROOT / 'data' / 'chirps_1981_2025.csv')
    era5 = pd.read_csv(OUT_DIR / 'raw_externo' / 'era5land_openmeteo_1981_2025.csv')
    muni = pd.read_csv(ROOT / 'data' / 'master_monthly.csv')
    muni = muni.rename(columns={'year': 'ano', 'month': 'mes'})
    return ss, chirps, era5, muni


def periodo_comum(*dfs):
    """Intersecta por (ano,mes) — nunca assume alinhamento por posicao."""
    chaves = None
    for d in dfs:
        s = set(zip(d['ano'], d['mes']))
        chaves = s if chaves is None else chaves & s
    return sorted(chaves)


def serie_por_mes_do_ano(df, mes, chaves_comuns, coluna='prec'):
    """Valores de 'coluna' no mes-calendario `mes`, restritos as chaves
    comuns, ordenados por ano — NaN removido (nunca virado 0)."""
    sub = df[df['mes'] == mes]
    sub = sub[sub.apply(lambda r: (r['ano'], r['mes']) in chaves_comuns, axis=1)]
    sub = sub.dropna(subset=[coluna]).sort_values('ano')
    return sub['ano'].to_numpy(), sub[coluna].to_numpy(dtype=float)


def homogeneidade_mensal_e_anual(df, nome_fonte, coluna='prec'):
    """Roda os 3 testes de quebra + MK/Sen para cada um dos 12 meses e
    para o total anual. Retorna dict estruturado."""
    resultado = {'fonte': nome_fonte, 'mensal': {}, 'anual': None}
    p_pettitt_mensal = []

    for mes in range(1, 13):
        anos, vals = serie_por_mes_do_ano(df, mes, set(zip(df['ano'], df['mes'])), coluna)
        if len(vals) < 10:
            resultado['mensal'][MESES_PT[mes - 1]] = {'n': len(vals), 'insuficiente': True}
            p_pettitt_mensal.append(1.0)
            continue
        K, ponto, p = hom.pettitt(vals)
        T, ponto_snht = hom.snht(vals)
        Q, R, ponto_buish = hom.buishand(vals)
        S, z, p_mk = hom.mann_kendall(vals)
        slope = hom.sen_slope(vals)
        ano_quebra = int(anos[ponto]) if ponto < len(anos) else None
        resultado['mensal'][MESES_PT[mes - 1]] = {
            'n': int(len(vals)),
            'pettitt_K': int(K), 'pettitt_p': float(p), 'pettitt_ano_quebra': ano_quebra,
            'snht_T': float(T), 'snht_ano_quebra': int(anos[ponto_snht]) if ponto_snht < len(anos) else None,
            'buishand_Q': float(Q), 'buishand_ano_quebra': int(anos[ponto_buish]) if ponto_buish < len(anos) else None,
            'mk_S': int(S), 'mk_p': float(p_mk), 'sen_slope_mm_ano': float(slope),
        }
        p_pettitt_mensal.append(p)

    rejeita_bonf, limiar_bonf = hom.bonferroni(p_pettitt_mensal, alpha=0.05)
    rejeita_fdr, p_fdr = hom.fdr_bh(p_pettitt_mensal, alpha=0.05)
    for i, mes_nome in enumerate(MESES_PT):
        if mes_nome in resultado['mensal'] and not resultado['mensal'][mes_nome].get('insuficiente'):
            resultado['mensal'][mes_nome]['pettitt_p_bonferroni_sig'] = bool(rejeita_bonf[i])
            resultado['mensal'][mes_nome]['pettitt_p_fdr_ajustado'] = float(p_fdr[i])
            resultado['mensal'][mes_nome]['pettitt_p_fdr_sig'] = bool(rejeita_fdr[i])
    resultado['bonferroni_limiar'] = float(limiar_bonf)

    anual = df.dropna(subset=[coluna]).groupby('ano')[coluna].sum()
    anual = anual[anual.index.isin(df.dropna(subset=[coluna]).groupby('ano')[coluna].count()[lambda s: s == 12].index)]
    if len(anual) >= 10:
        K, ponto, p = hom.pettitt(anual.to_numpy())
        T, ponto_snht = hom.snht(anual.to_numpy())
        Q, R, ponto_buish = hom.buishand(anual.to_numpy())
        S, z, p_mk = hom.mann_kendall(anual.to_numpy())
        anos_idx = anual.index.to_numpy()
        resultado['anual'] = {
            'n': int(len(anual)),
            'pettitt_K': int(K), 'pettitt_p': float(p), 'pettitt_ano_quebra': int(anos_idx[ponto]),
            'snht_T': float(T), 'buishand_Q': float(Q),
            'mk_S': int(S), 'mk_p': float(p_mk),
        }
    return resultado


def estatisticas_subperiodo(df, coluna='prec'):
    anual = df.dropna(subset=[coluna]).groupby('ano')[coluna].agg(['sum', 'count'])
    anual = anual[anual['count'] == 12]['sum']
    pre = anual[anual.index <= ANO_FIM_PRE]
    pos = anual[anual.index > ANO_FIM_PRE]
    meses_secos = df.dropna(subset=[coluna]).groupby('ano')[coluna].apply(lambda s: int((s < 10).sum()))

    def resumo(serie_anual, anos_idx_filtro):
        if len(serie_anual) == 0:
            return None
        ms = meses_secos[meses_secos.index.isin(anos_idx_filtro)]
        return {
            'n_anos': int(len(serie_anual)), 'media_mm': float(serie_anual.mean()),
            'dp_mm': float(serie_anual.std(ddof=1)) if len(serie_anual) > 1 else None,
            'cv_pct': float(100 * serie_anual.std(ddof=1) / serie_anual.mean()) if len(serie_anual) > 1 else None,
            'meses_secos_total': int(ms.sum()) if len(ms) else None,
        }

    return {'pre_1996': resumo(pre, pre.index), 'pos_1996': resumo(pos, pos.index)}


def teste_relativo(a, b, chaves_comuns, coluna_a='prec', coluna_b='prec'):
    """Razao e diferenca mes-a-mes (a/b, a-b), por mes-calendario, com
    Pettitt/Bonferroni/FDR sobre a RAZAO (mais robusta a escala que a
    diferenca absoluta para precipitacao)."""
    resultado = {}
    p_valores = []
    for mes in range(1, 13):
        sub_a = a[a['mes'] == mes][['ano', coluna_a]].dropna()
        sub_b = b[b['mes'] == mes][['ano', coluna_b]].dropna()
        merged = sub_a.merge(sub_b, on='ano', suffixes=('_a', '_b'))
        merged = merged[merged.apply(lambda r: (r['ano'], mes) in chaves_comuns, axis=1)]
        if len(merged) < 10:
            resultado[MESES_PT[mes - 1]] = {'n': len(merged), 'insuficiente': True}
            p_valores.append(1.0)
            continue
        col_a = coluna_a + '_a' if coluna_a == coluna_b else coluna_a
        col_b = coluna_b + '_b' if coluna_a == coluna_b else coluna_b
        va, vb = merged[col_a].to_numpy(dtype=float), merged[col_b].to_numpy(dtype=float)
        vb_safe = np.where(vb == 0, np.nan, vb)
        razao = va / vb_safe
        razao_validas = razao[~np.isnan(razao)]
        if len(razao_validas) < 10:
            resultado[MESES_PT[mes - 1]] = {'n': len(razao_validas), 'insuficiente': True}
            p_valores.append(1.0)
            continue
        K, ponto, p = hom.pettitt(razao_validas)
        resultado[MESES_PT[mes - 1]] = {
            'n': int(len(razao_validas)),
            'razao_mediana': float(np.median(razao_validas)),
            'diferenca_media_mm': float(np.mean(va - vb)),
            'pettitt_K_da_razao': int(K), 'pettitt_p_da_razao': float(p),
        }
        p_valores.append(p)
    rejeita_bonf, limiar = hom.bonferroni(p_valores, alpha=0.05)
    rejeita_fdr, p_fdr = hom.fdr_bh(p_valores, alpha=0.05)
    for i, mes_nome in enumerate(MESES_PT):
        if mes_nome in resultado and not resultado[mes_nome].get('insuficiente'):
            resultado[mes_nome]['bonferroni_sig'] = bool(rejeita_bonf[i])
            resultado[mes_nome]['fdr_p_ajustado'] = float(p_fdr[i])
            resultado[mes_nome]['fdr_sig'] = bool(rejeita_fdr[i])
    return resultado, float(limiar)


def main():
    ss, chirps, era5, muni = carregar_series()

    saida = {}
    saida['homogeneidade_absoluta'] = {
        'serie_subst': homogeneidade_mensal_e_anual(ss, 'serie_subst.csv'),
        'chirps_completo': homogeneidade_mensal_e_anual(chirps, 'chirps_1981_2025.csv (reaproveitado)'),
        'era5land': homogeneidade_mensal_e_anual(era5, 'era5land_openmeteo (obtido nesta fase)'),
    }

    # 3 series municipais — so diagnostico, nao confirmadas como posto
    diag_municipal = {}
    for col in ['Araguaina', 'Colinas', 'Tocantinopolis']:
        tmp = muni[['ano', 'mes', col]].dropna().rename(columns={col: 'prec'})
        if len(tmp) >= 20:
            diag_municipal[col] = homogeneidade_mensal_e_anual(tmp, f'master_monthly.csv::{col} (NAO confirmado como posto)')
    saida['homogeneidade_absoluta']['diagnostico_municipal_nao_confirmado'] = diag_municipal

    saida['subperiodo_1981_1995_vs_1996_presente'] = {
        'serie_subst': estatisticas_subperiodo(ss),
        'chirps_completo': estatisticas_subperiodo(chirps),
        'era5land': estatisticas_subperiodo(era5),
    }

    chaves_ss_chirps = set(periodo_comum(ss, chirps))
    chaves_ss_era5 = set(periodo_comum(ss, era5))
    rel_chirps, limiar_chirps = teste_relativo(ss, chirps, chaves_ss_chirps)
    rel_era5, limiar_era5 = teste_relativo(ss, era5, chaves_ss_era5)
    saida['teste_relativo_serie_subst_vs_chirps'] = {'por_mes': rel_chirps, 'bonferroni_limiar': limiar_chirps}
    saida['teste_relativo_serie_subst_vs_era5land'] = {'por_mes': rel_era5, 'bonferroni_limiar': limiar_era5}

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / 'resultados_homogeneidade.json', 'w', encoding='utf-8') as f:
        json.dump(saida, f, indent=2, ensure_ascii=False)

    print(f"Gravado em {OUT_DIR / 'resultados_homogeneidade.json'}")
    print()
    print("=== Pettitt anual ===")
    for fonte in ['serie_subst', 'chirps_completo', 'era5land']:
        a = saida['homogeneidade_absoluta'][fonte]['anual']
        if a:
            print(f"  {fonte}: K={a['pettitt_K']}, p={a['pettitt_p']:.4f}, ano_quebra~{a['pettitt_ano_quebra']}")
    print()
    print("=== Pettitt mensal (p bruto / p FDR), set/out/ago em destaque ===")
    for fonte in ['serie_subst', 'chirps_completo', 'era5land']:
        print(f"  -- {fonte} --")
        for mes_nome in ['ago', 'set', 'out', 'nov']:
            m = saida['homogeneidade_absoluta'][fonte]['mensal'].get(mes_nome, {})
            if m.get('insuficiente'):
                print(f"    {mes_nome}: n insuficiente")
                continue
            print(f"    {mes_nome}: K={m['pettitt_K']}, p={m['pettitt_p']:.4f}, "
                  f"p_fdr={m.get('pettitt_p_fdr_ajustado', float('nan')):.4f}, "
                  f"bonferroni_sig={m.get('pettitt_p_bonferroni_sig')}, ano~{m['pettitt_ano_quebra']}")


if __name__ == '__main__':
    main()
