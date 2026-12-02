#!/usr/bin/env python3
"""analisar_revisao.py -- roda os itens 1-3 da revisao v2 da Fase
CHIRPS-REPR usando proveniencia_revisao.py sobre os dados ja
adquiridos (data/serie_subst.csv, data/chirps_1981_2025.csv,
data/chirps_v3_historico/, data/pesquisa/chirps_repr/raw_externo/,
data/master_monthly.csv). So leitura + grava resultado em
data/pesquisa/chirps_repr/. Nao toca arquivo de producao."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import proveniencia_revisao as pr  # noqa: E402

ROOT = Path(__file__).parent.parent.parent.parent
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
OUT = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'resultados_revisao_v2.json'

MESES_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def item1_proveniencia_municipal():
    ss_master = pd.read_csv(ROOT / 'data' / 'master_monthly.csv')
    resultado = {}
    for nome_col, nome_arq in [('Araguaina', 'araguaina'), ('Colinas', 'colinas')]:
        muni = ss_master[['year', 'month', nome_col]].rename(
            columns={'year': 'ano', 'month': 'mes', nome_col: 'v_muni'}).dropna()
        chirps_muni = pd.read_csv(RAW / f'chirps_municipio_{nome_arq}.csv').rename(columns={'prec': 'v_chirps'})

        corr = pr.correlacao_anomalia_por_subperiodo(
            muni, chirps_muni, 'v_muni', 'v_chirps', split_year=1996)
        merged = muni.merge(chirps_muni, on=['ano', 'mes'])
        pct_ident = pr.pct_meses_identicos(merged['v_muni'], merged['v_chirps'], tol=0.5)
        dist = pr.distribuicao_diferencas(merged['v_muni'], merged['v_chirps'])
        freq_muni = pr.freq_zero_exato(merged['v_muni'])
        freq_chirps = pr.freq_zero_exato(merged['v_chirps'])

        classif = pr.classificar_pluviometro_vs_grade(
            corr['pre']['correlacao_anomalia'], corr['pos']['correlacao_anomalia'],
            pct_ident, freq_muni['pct_zero_exato'], freq_chirps['pct_zero_exato'])

        resultado[nome_col] = {
            'n_meses_comparados': int(len(merged)),
            'correlacao_anomalia_pre_1996': corr['pre'],
            'correlacao_anomalia_pos_1996': corr['pos'],
            'pct_meses_identicos_tol_0_5mm': pct_ident,
            'distribuicao_diferencas_mm': dist,
            'freq_zero_exato_serie_municipal': freq_muni,
            'freq_zero_exato_chirps_municipio': freq_chirps,
            'classificacao': classif,
        }
    # Tocantinopolis: sem estacao INMET conhecida -> sem coordenada publica
    # confiavel para buscar CHIRPS no ponto certo nesta sessao.
    resultado['Tocantinopolis'] = {
        'classificacao': 'NAO VERIFICAVEL (nenhuma coordenada publica de referencia '
                          'disponivel para este municipio nesta sessao -- nenhuma estacao '
                          'INMET chamada Tocantinopolis existe no catalogo obtido)',
    }
    return resultado


def item2_origem_pos_1996():
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')
    ss_post = ss[ss['ano'] >= 1996][['ano', 'mes', 'prec']]

    candidatos = {}

    ch_prod = pd.read_csv(ROOT / 'data' / 'chirps_1981_2025.csv').rename(columns={'prec': 'cand'})
    candidatos['CHIRPS_ponto_producao_v2_classico_climateserv'] = ch_prod

    v3 = pd.read_csv(ROOT / 'data' / 'chirps_v3_historico' / 'chirps_v3_1981_2011.csv')
    v3 = v3[v3['status'] == 'ok'][['ano', 'mes', 'valor_mm']].rename(columns={'valor_mm': 'cand'})
    candidatos['CHIRPS_v3_mesmo_ponto'] = v3

    era5 = pd.read_csv(RAW / 'era5land_openmeteo_1981_2025.csv').rename(columns={'prec': 'cand'})
    candidatos['ERA5Land_openmeteo_mesmo_ponto'] = era5

    out = {}
    for nome, cand in candidatos.items():
        m = ss_post.merge(cand, on=['ano', 'mes'], how='inner')
        if len(m) < 12:
            out[nome] = {'n': int(len(m)), 'nota': 'cobertura insuficiente para este candidato'}
            continue
        diff = m['prec'] - m['cand']
        pct_ident = pr.pct_meses_identicos(m['prec'], m['cand'], tol=0.5)
        vies_mes = diff.groupby(m['mes']).mean()
        out[nome] = {
            'n': int(len(m)),
            'pct_meses_identicos_tol_0_5mm': pct_ident,
            'correlacao_bruta': float(np.corrcoef(m['prec'], m['cand'])[0, 1]),
            'vies_medio_mm_por_mes': {MESES_PT[int(mes) - 1]: round(float(v), 2) for mes, v in vies_mes.items()},
            'vies_medio_global_mm': float(diff.mean()),
        }

    melhor = max((n for n in out if 'pct_meses_identicos_tol_0_5mm' in out[n]),
                 key=lambda n: out[n]['pct_meses_identicos_tol_0_5mm'], default=None)
    if melhor and out[melhor]['pct_meses_identicos_tol_0_5mm'] >= 60:
        conclusao = f'serie_subst pos-1996 == {melhor} (>= 60% dos meses identicos a 0,5mm)'
    elif melhor and out[melhor]['pct_meses_identicos_tol_0_5mm'] >= 20:
        conclusao = (f'serie_subst pos-1996 e PARCIALMENTE consistente com {melhor} '
                     f'({out[melhor]["pct_meses_identicos_tol_0_5mm"]:.1f}% identicos) -- '
                     'possivel mistura ao longo do tempo (cascata CHIRPS Final/Preliminar/'
                     'ERA5-Land, cada mes capturado num momento diferente), nao uma captura '
                     'unica -- NAO VERIFICAVEL como "= este candidato" sem registro de fonte '
                     'por mes, que nao existe no repositorio')
    else:
        conclusao = 'NAO VERIFICAVEL -- nenhum candidato bate com frequencia suficiente'

    out['_conclusao'] = conclusao
    return out


def item3_teste_relativo_revisado():
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')
    ch = pd.read_csv(ROOT / 'data' / 'chirps_1981_2025.csv').rename(columns={'prec': 'chirps'})
    era5 = pd.read_csv(RAW / 'era5land_openmeteo_1981_2025.csv').rename(columns={'prec': 'era5'})

    m = ss.merge(ch, on=['ano', 'mes']).merge(era5, on=['ano', 'mes'])

    resultado = {}
    for ref_nome, ref_col in [('CHIRPS', 'chirps'), ('ERA5Land', 'era5')]:
        rel = pr.teste_relativo(m['prec'], m[ref_col], zero_tol=1.0)
        mes_resultados = {}
        for mes in range(8, 12):  # ago-nov
            sel = m['mes'] == mes
            for campo in ('diferenca', 'razao', 'log_razao'):
                serie = rel[campo][sel].dropna()
                if len(serie) < 5:
                    continue
                # teste t simples de media != 0 (suficiente para indicar se
                # o viés relativo é sistematico nesse recorte, mes/campo)
                from scipy import stats
                t, p = stats.ttest_1samp(serie, 0.0)
                mes_resultados.setdefault(MESES_PT[mes - 1], {})[campo] = {
                    'n': int(len(serie)), 'media': float(serie.mean()), 'p_valor_vs_zero': float(p),
                }
        resultado[ref_nome] = mes_resultados
        resultado[f'{ref_nome}_meses_descartados_denominador_proximo_de_zero'] = \
            rel['n_meses_denominador_proximo_de_zero_descartados_da_razao']

    return resultado


def main():
    print('=== Item 1: proveniencia municipal (anomalia por subperiodo) ===')
    r1 = item1_proveniencia_municipal()
    for k, v in r1.items():
        print(f"  {k}: {v.get('classificacao')}")

    print('\n=== Item 2: origem do trecho pos-1996 ===')
    r2 = item2_origem_pos_1996()
    print(' ', r2.get('_conclusao'))

    print('\n=== Item 3: teste relativo revisado ===')
    r3 = item3_teste_relativo_revisado()

    OUT.write_text(json.dumps({'item1_proveniencia_municipal': r1,
                                'item2_origem_pos_1996': r2,
                                'item3_teste_relativo': r3}, indent=2, ensure_ascii=False, default=str))
    print(f'\nSalvo em {OUT}')


if __name__ == '__main__':
    main()
