#!/usr/bin/env python3
"""homogeneidade_mensal_82659.py -- Fase CHIRPS-REPR, fechamento (prompt N2), item 1.

Homogeneidade MENSAL (nao so anual) do posto 82659 (ARAGUAINA/TO, unico
com cobertura 1985-2005) para ago/set/out/nov, com Pettitt/SNHT/Buishand
e correcao Bonferroni/FDR para os 4 testes simultaneos.

Tambem compara media/DP de set e out em 1985-1995 vs 1996-presente nas
3 series (posto 82659, serie_subst, CHIRPS-envelope), usando a
INTERSECCAO de anos com dado valido nas 3 (nao os anos completos de
cada serie isoladamente -- para a comparacao ser justa).

Leitura pedida pelo responsavel do projeto:
  - queda em set/out TAMBEM no posto            -> favorece H2
  - queda ausente no posto mas presente na serie -> favorece H1
Reportado sem forcar -- se for ambiguo, dito explicitamente.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import homogeneidade as hom  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
PESQ = ROOT / 'data' / 'pesquisa' / 'chirps_repr'
OUT = PESQ / 'homogeneidade_mensal_82659.json'
MESES_PT = {8: 'ago', 9: 'set', 10: 'out', 11: 'nov'}


def serie_mensal_absoluta(df, mes):
    """Serie absoluta (ano, valor) de um mes especifico, ordenada por ano,
    SEM preencher ausencia -- so os anos com dado valido entram."""
    sel = df[df.mes == mes].sort_values('ano')
    sel = sel.dropna(subset=['prec'])
    return sel['ano'].to_numpy(), sel['prec'].to_numpy(dtype=float)


def main():
    posto = pd.read_csv(RAW / 'inmet_82659_mensal.csv')
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')[['ano', 'mes', 'prec']]
    ch_env = pd.read_csv(PESQ / 'chirps_zonal_B_1981_2025.csv').rename(columns={'prec': 'prec'})[['ano', 'mes', 'prec']]

    resultado = {'nota_metodo': (
        'Series absolutas mensais do posto 82659 (sem preenchimento de '
        'ausencia). Testes de homogeneidade (Pettitt/SNHT/Buishand) rodados '
        'so no posto -- SNHT/Buishand nao se aplicam a series relativas '
        'de outra fonte, que ja foram testadas via Pettitt na serie relativa '
        'em veredito_h1h2h3_dados_reais.json (rodada anterior).'
    )}

    # --- 1. Homogeneidade mensal absoluta do posto (Pettitt/SNHT/Buishand) ---
    testes_posto = {}
    ps_pettitt = []
    chaves_pettitt = []
    for mes in (8, 9, 10, 11):
        anos, vals = serie_mensal_absoluta(posto, mes)
        nome_mes = MESES_PT[mes]
        if len(vals) < 10:
            testes_posto[nome_mes] = {'n': int(len(vals)), 'nota': 'amostra insuficiente (<10)'}
            continue
        K, idx, p = hom.pettitt(vals)
        T, idx_snht = hom.snht(vals)
        Q, R, idx_buishand = hom.buishand(vals)
        testes_posto[nome_mes] = {
            'n': int(len(vals)),
            'primeiro_ano': int(anos[0]),
            'ultimo_ano': int(anos[-1]),
            'pettitt': {'K': K, 'p': p, 'ano_quebra_apontado': int(anos[idx])},
            'snht': {'T': T, 'ano_quebra_apontado': int(anos[idx_snht])},
            'buishand': {'Q': Q, 'R': R, 'ano_quebra_apontado': int(anos[idx_buishand])},
        }
        ps_pettitt.append(p)
        chaves_pettitt.append(nome_mes)

    if ps_pettitt:
        bonf_rej, limiar_bonf = hom.bonferroni(ps_pettitt)
        fdr_rej, p_fdr = hom.fdr_bh(ps_pettitt)
        resultado['multiplicidade_pettitt_4_meses'] = {
            chaves_pettitt[i]: {
                'p_bruto': ps_pettitt[i],
                'significativo_bonferroni': bool(bonf_rej[i]),
                'p_fdr': float(p_fdr[i]),
                'significativo_fdr': bool(fdr_rej[i]),
            }
            for i in range(len(ps_pettitt))
        }
        resultado['limiar_bonferroni_4_testes'] = limiar_bonf

    resultado['homogeneidade_posto_82659_por_mes'] = testes_posto

    # --- 2. Comparacao media/DP pre/pos-quebra, 3 series, anos em comum ---
    comparacao = {}
    for mes in (9, 10):
        nome_mes = MESES_PT[mes]
        p_posto = posto[posto.mes == mes][['ano', 'prec']].rename(columns={'prec': 'posto'})
        p_ss = ss[ss.mes == mes][['ano', 'prec']].rename(columns={'prec': 'serie_subst'})
        p_ch = ch_env[ch_env.mes == mes][['ano', 'prec']].rename(columns={'prec': 'chirps_envelope'})
        m3 = p_posto.merge(p_ss, on='ano').merge(p_ch, on='ano').dropna()
        anos_comuns = m3['ano'].to_numpy()

        pre = m3[(m3.ano >= 1985) & (m3.ano <= 1995)]
        pos = m3[m3.ano >= 1996]

        bloco = {
            'n_anos_pre_1985_1995': int(len(pre)),
            'n_anos_pos_1996': int(len(pos)),
            'anos_pre': [int(a) for a in sorted(pre['ano'].tolist())],
            'anos_pos_amostra_ate_10': [int(a) for a in sorted(pos['ano'].tolist())[:10]],
            'n_anos_pos_total': int(len(pos)),
        }
        for serie_nome, col in [('posto_82659', 'posto'), ('serie_subst', 'serie_subst'), ('chirps_envelope', 'chirps_envelope')]:
            if len(pre) >= 2 and len(pos) >= 2:
                bloco[serie_nome] = {
                    'media_pre': float(pre[col].mean()),
                    'dp_pre': float(pre[col].std(ddof=1)),
                    'media_pos': float(pos[col].mean()),
                    'dp_pos': float(pos[col].std(ddof=1)),
                    'diferenca_media_pos_menos_pre': float(pos[col].mean() - pre[col].mean()),
                    'razao_media_pos_sobre_pre': float(pos[col].mean() / pre[col].mean()) if pre[col].mean() != 0 else None,
                }
            else:
                bloco[serie_nome] = {'nota': 'amostra pre ou pos insuficiente (<2 anos) para media/DP'}
        comparacao[nome_mes] = bloco

    resultado['comparacao_media_dp_pre_pos_quebra_anos_comuns'] = comparacao

    # --- 3. Leitura (sem forcar) ---
    leitura = {}
    for mes in ('set', 'out'):
        bloco = comparacao[mes]
        posto_info = bloco.get('posto_82659', {})
        ss_info = bloco.get('serie_subst', {})
        if 'media_pre' not in posto_info or 'media_pre' not in ss_info:
            leitura[mes] = 'amostra insuficiente para leitura (ver nota em comparacao)'
            continue
        queda_posto = posto_info['diferenca_media_pos_menos_pre'] < 0
        queda_subst = ss_info['diferenca_media_pos_menos_pre'] < 0
        mag_posto_pct = 100 * posto_info['diferenca_media_pos_menos_pre'] / posto_info['media_pre'] if posto_info['media_pre'] else None
        mag_subst_pct = 100 * ss_info['diferenca_media_pos_menos_pre'] / ss_info['media_pre'] if ss_info['media_pre'] else None
        if queda_subst and queda_posto:
            direcao = 'queda TAMBEM presente no posto -- favorece H2 (sinal climatico real), nao decide por si so (posto=87km, n de anos pequeno)'
        elif queda_subst and not queda_posto:
            direcao = 'queda ausente no posto (posto estavel ou em alta) mas presente em serie_subst -- favorece H1 (artefato de composicao), nao decide por si so'
        elif not queda_subst:
            direcao = 'serie_subst nao mostra queda pre/pos nesta janela de anos comuns -- nao ha padrao de queda a explicar aqui com esta amostra'
        else:
            direcao = 'padrao ambiguo'
        leitura[mes] = {
            'queda_no_posto': bool(queda_posto),
            'queda_em_serie_subst': bool(queda_subst),
            'magnitude_pct_posto': mag_posto_pct,
            'magnitude_pct_serie_subst': mag_subst_pct,
            'leitura': direcao,
        }
    resultado['leitura_h1_vs_h2'] = leitura

    OUT.write_text(json.dumps(resultado, indent=2, ensure_ascii=False))
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    print(f'\nsalvo em {OUT}')


if __name__ == '__main__':
    main()
