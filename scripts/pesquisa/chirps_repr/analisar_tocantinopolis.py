#!/usr/bin/env python3
"""
analisar_tocantinopolis.py — Fase CHIRPS-REPR.

Reclassifica a serie 'Tocantinopolis' de data/master_monthly.csv usando
a MESMA metodologia ja aplicada a Araguaina/Colinas
(proveniencia_revisao.py::classificar_pluviometro_vs_grade), para os
dois pontos publicos fornecidos pelo responsavel do projeto (sede
municipal e centroide do municipio) -- teste de sensibilidade: se a
classificacao divergir entre os dois pontos, isso e reportado
explicitamente, nunca escolhido um dos dois como "o certo" sem dizer.

Tambem compara com o CHIRPS do envelope das fazendas
(chirps_zonal_B_1981_2025.csv) so para contexto -- nao entra no
criterio de classificacao em si (que usa CHIRPS do proprio ponto do
municipio como referencia de grade, igual Araguaina/Colinas).

So leitura de data/master_monthly.csv. Nao toca arquivo de producao.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import proveniencia_revisao as pr  # noqa: E402

ROOT = Path(__file__).parent.parent.parent.parent
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
RESULTADOS_PATH = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'resultados_revisao_v2.json'


def analisar_ponto(nome_arquivo, muni):
    chirps_path = RAW / f'chirps_municipio_{nome_arquivo}.csv'
    if not chirps_path.exists():
        return {'classificacao': f'NAO VERIFICAVEL (arquivo {chirps_path.name} ausente)'}

    chirps_muni = pd.read_csv(chirps_path).rename(columns={'prec': 'v_chirps'})

    corr = pr.correlacao_anomalia_por_subperiodo(
        muni, chirps_muni, 'v_muni', 'v_chirps', split_year=1996)
    merged = muni.merge(chirps_muni, on=['ano', 'mes'])
    if merged.empty:
        return {'classificacao': 'NAO VERIFICAVEL (sem sobreposicao de meses)'}

    pct_ident = pr.pct_meses_identicos(merged['v_muni'], merged['v_chirps'], tol=0.5)
    dist = pr.distribuicao_diferencas(merged['v_muni'], merged['v_chirps'])
    freq_muni = pr.freq_zero_exato(merged['v_muni'])
    freq_chirps = pr.freq_zero_exato(merged['v_chirps'])

    classif = pr.classificar_pluviometro_vs_grade(
        corr['pre']['correlacao_anomalia'], corr['pos']['correlacao_anomalia'],
        pct_ident, freq_muni['pct_zero_exato'], freq_chirps['pct_zero_exato'])

    return {
        'n_meses_comparados': int(len(merged)),
        'correlacao_anomalia_pre_1996': corr['pre'],
        'correlacao_anomalia_pos_1996': corr['pos'],
        'pct_meses_identicos_tol_0_5mm': pct_ident,
        'distribuicao_diferencas_mm': dist,
        'freq_zero_exato_serie_municipal': freq_muni,
        'freq_zero_exato_chirps_municipio': freq_chirps,
        'classificacao': classif,
    }


def contexto_envelope(muni):
    env_path = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'chirps_zonal_B_1981_2025.csv'
    env = pd.read_csv(env_path).rename(columns={'prec': 'v_env'})
    merged = muni.merge(env, on=['ano', 'mes'])
    if merged.empty:
        return None
    corr = pr.correlacao_anomalia_por_subperiodo(muni, env, 'v_muni', 'v_env', split_year=1996)
    return {
        'n_meses_comparados': int(len(merged)),
        'correlacao_anomalia_pre_1996': corr['pre'],
        'correlacao_anomalia_pos_1996': corr['pos'],
        'pct_meses_identicos_tol_0_5mm': pr.pct_meses_identicos(merged['v_muni'], merged['v_env'], tol=0.5),
        'nota': 'so contexto -- nao entra no criterio de classificacao pluviometro-vs-grade',
    }


def main():
    ss_master = pd.read_csv(ROOT / 'data' / 'master_monthly.csv')
    muni = ss_master[['year', 'month', 'Tocantinopolis']].rename(
        columns={'year': 'ano', 'month': 'mes', 'Tocantinopolis': 'v_muni'}).dropna()

    resultado_sede = analisar_ponto('tocantinopolis_sede', muni)
    resultado_centroide = analisar_ponto('tocantinopolis_centroide', muni)
    ctx_envelope = contexto_envelope(muni)

    classif_sede = resultado_sede.get('classificacao')
    classif_centroide = resultado_centroide.get('classificacao')
    divergente = classif_sede != classif_centroide

    saida = {
        'ponto_sede_municipal': resultado_sede,
        'ponto_centroide_municipio': resultado_centroide,
        'contexto_vs_chirps_envelope_fazendas': ctx_envelope,
        'classificacao_depende_do_ponto_escolhido': divergente,
    }
    if divergente:
        saida['classificacao'] = (
            f'RESULTADO DEPENDE DO PONTO: sede municipal = {classif_sede!r}; '
            f'centroide do municipio = {classif_centroide!r}. Nao ha uma classificacao '
            f'unica robusta para Tocantinopolis nesta rodada -- ver os dois blocos '
            f'acima para o detalhe numerico de cada ponto.'
        )
    else:
        saida['classificacao'] = classif_sede

    print('Sede municipal:', classif_sede)
    print('Centroide do municipio:', classif_centroide)
    print('Diverge entre os dois pontos?', divergente)

    resultados = json.loads(RESULTADOS_PATH.read_text())
    resultados['item1_proveniencia_municipal']['Tocantinopolis'] = saida
    RESULTADOS_PATH.write_text(json.dumps(resultados, indent=2, ensure_ascii=False, default=str))
    print(f'\nAtualizado: {RESULTADOS_PATH}')
    return saida


if __name__ == '__main__':
    main()
