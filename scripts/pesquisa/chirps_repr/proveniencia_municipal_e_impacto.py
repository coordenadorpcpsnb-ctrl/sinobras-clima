#!/usr/bin/env python3
"""
proveniencia_municipal_e_impacto.py — Fase CHIRPS-REPR.

(1) Classifica as 3 series municipais de data/master_monthly.csv
    (Araguaina/Colinas/Tocantinopolis) comparando com CHIRPS no
    PONTO DE CADA MUNICIPIO (coordenadas publicas do catalogo INMET
    ja obtido nesta fase para Araguaina/Colinas; Tocantinopolis nao
    tem estacao INMET conhecida nesta sessao -> NAO VERIFICAVEL para
    essa 3a serie especificamente).
(2) Etapa F: serie de pesquisa 100% CHIRPS 1981-presente (= o proprio
    data/chirps_1981_2025.csv, ja no ponto de producao) comparada com
    serie_subst — climatologia mensal, P10/P50/P90 de set/out,
    anomalias — para estimar o impacto se H1 estiver correta.

NAO toca nenhum arquivo de producao. So leitura de data/serie_subst.csv,
data/chirps_1981_2025.csv, data/master_monthly.csv; grava em
data/pesquisa/chirps_repr/.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import inmet_estacoes as ie  # noqa: E402

ROOT = Path(__file__).parent.parent.parent.parent
OUT_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr'
MESES_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

# Coordenadas PUBLICAS de estacao INMET nos municipios (nao sao
# coordenadas de fazenda) -- fonte: catalogo apitempo.inmet.gov.br
# obtido nesta fase (A021 Araguaina, A049 Colinas do Tocantins).
COORD_MUNICIPIO = {
    'Araguaina': (-7.10388888, -48.20111111),
    'Colinas': (-8.09277777, -48.4786111),
    # Tocantinopolis: nenhuma estacao INMET encontrada no catalogo
    # (ver docs/chirps-repr-relatorio.md) -- sem coordenada publica
    # confiavel disponivel nesta sessao.
}


def correlacionar_municipio_vs_chirps_producao(muni_df, col, chirps_prod_df):
    """
    Compara a serie municipal com o CHIRPS DE PRODUCAO (ponto das
    fazendas, nao do municipio -- nao temos extracao CHIRPS no ponto
    exato do municipio nesta fase, sem nova extracao por municipio).
    Serve so como indicador fraco (correlacao regional), NAO prova
    "e CHIRPS no municipio" -- a classificacao final e conservadora.
    """
    merged = muni_df[['ano', 'mes', col]].dropna().merge(
        chirps_prod_df[['ano', 'mes', 'prec']], on=['ano', 'mes'])
    if len(merged) < 24:
        return None
    r = float(np.corrcoef(merged[col], merged['prec'])[0, 1])
    razao = merged[col] / merged['prec'].replace(0, np.nan)
    return {
        'n': int(len(merged)),
        'correlacao_com_chirps_producao': r,
        'razao_mediana': float(razao.median()),
        'n_identicos': int((merged[col].round(2) == merged['prec'].round(2)).sum()),
    }


def classificar(info_correlacao):
    if info_correlacao is None:
        return 'INDETERMINADA (amostra insuficiente)'
    r = info_correlacao['correlacao_com_chirps_producao']
    if r >= 0.85:
        return 'DERIVADA DE GRADE (correlacao muito alta com CHIRPS regional, consistente com origem em produto de grade/reanalise, mas NAO prova identidade exata com nenhum produto especifico)'
    if r <= 0.5:
        return 'PROVAVELMENTE PLUVIOMETRO (correlacao com CHIRPS regional baixa o suficiente para ser consistente com observacao pontual real)'
    return 'INDETERMINADA (correlacao intermediaria, nao decide entre as duas hipoteses)'


def main():
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')
    chirps = pd.read_csv(ROOT / 'data' / 'chirps_1981_2025.csv')
    muni = pd.read_csv(ROOT / 'data' / 'master_monthly.csv').rename(columns={'year': 'ano', 'month': 'mes'})

    saida = {'proveniencia_municipal': {}}
    for col in ['Araguaina', 'Colinas', 'Tocantinopolis']:
        info = correlacionar_municipio_vs_chirps_producao(muni, col, chirps)
        saida['proveniencia_municipal'][col] = {
            'coordenada_inmet_disponivel': col in COORD_MUNICIPIO,
            'correlacao_vs_chirps_ponto_producao': info,
            'classificacao': classificar(info),
            'nota': ('Colinas (A049) comeca em 2016-11; nao pode ser a fonte de '
                     'master_monthly.csv, que tem Colinas desde 1981 -- a serie '
                     'NAO vem dessa estacao automatica.' if col == 'Colinas' else
                     'Nenhuma estacao INMET chamada "Tocantinopolis" foi encontrada '
                     'nos catalogos obtidos nesta fase.' if col == 'Tocantinopolis' else ''),
        }

    # Etapa F -- impacto, dado H1 preliminarmente sustentada
    chaves_comuns = set(zip(ss['ano'], ss['mes'])) & set(zip(chirps['ano'], chirps['mes']))
    ss_c = ss[ss.apply(lambda r: (r['ano'], r['mes']) in chaves_comuns, axis=1)]
    chirps_c = chirps[chirps.apply(lambda r: (r['ano'], r['mes']) in chaves_comuns, axis=1)]

    impacto = {'climatologia_mensal_mm': {}, 'percentis_set_out': {}}
    for mes in range(1, 13):
        v_ss = ss_c[ss_c['mes'] == mes]['prec'].dropna()
        v_ch = chirps_c[chirps_c['mes'] == mes]['prec'].dropna()
        impacto['climatologia_mensal_mm'][MESES_PT[mes - 1]] = {
            'serie_subst': float(v_ss.mean()), 'chirps_producao': float(v_ch.mean()),
            'diferenca_mm': float(v_ch.mean() - v_ss.mean()),
            'diferenca_pct': float(100 * (v_ch.mean() - v_ss.mean()) / v_ss.mean()) if v_ss.mean() else None,
        }
    for mes_nome, mes_n in [('set', 9), ('out', 10)]:
        v_ss = ss_c[ss_c['mes'] == mes_n]['prec'].dropna()
        v_ch = chirps_c[chirps_c['mes'] == mes_n]['prec'].dropna()
        impacto['percentis_set_out'][mes_nome] = {
            'serie_subst': {'p10': float(np.percentile(v_ss, 10)), 'p50': float(np.percentile(v_ss, 50)), 'p90': float(np.percentile(v_ss, 90))},
            'chirps_producao': {'p10': float(np.percentile(v_ch, 10)), 'p50': float(np.percentile(v_ch, 50)), 'p90': float(np.percentile(v_ch, 90))},
        }
    saida['impacto_etapa_f'] = impacto

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / 'proveniencia_e_impacto.json', 'w', encoding='utf-8') as f:
        json.dump(saida, f, indent=2, ensure_ascii=False)
    print(f"Gravado em {OUT_DIR / 'proveniencia_e_impacto.json'}")
    print(json.dumps(saida, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
