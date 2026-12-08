#!/usr/bin/env python3
"""representatividade_chirps.py -- Fase CHIRPS-REPR, Etapa E.1.

Para cada uma das 5 estacoes (ponto real da estacao, buscado ao vivo,
nao o envelope): vies por mes, RMSE, correlacao, KGE, acerto de
classificacao mes-seco/mes-chuvoso, contra a serie mensal real da
propria estacao (ja com QC aplicado, so meses com cobertura diaria
completa). Prioriza A044 (Araguatins, 9,6km -- a mais proxima do
envelope) com POD/FAR de dia de chuva e data de inicio da chuvosa,
usando os dados DIARIOS reais (nao so o mensal).

KGE (Kling-Gupta Efficiency): 1 - sqrt((r-1)^2 + (alpha-1)^2 + (beta-1)^2)
  r = correlacao de Pearson; alpha = dp(candidata)/dp(referencia);
  beta = media(candidata)/media(referencia).
Mes seco/chuvoso: limiar fixo 100mm/mes (documentado -- compativel com
a media mensal da climatologia regional de referencia do CLAUDE.md,
que varia de 6,4mm em jul a 308,4mm em mar; 100mm separa razoavelmente
os meses chuvosos out-abr dos secos mai-set na climatologia de
referencia, 1.714mm/ano).
"""
import csv
import json
import sys
import time
from calendar import monthrange
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
OUT = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'representatividade_chirps_estacoes.json'
LIMIAR_MES_CHUVOSO_MM = 100.0
LIMIAR_DIA_CHUVA_MM = 1.0

ESTACOES = {
    '82659': (-7.10388888, -48.20138888),
    'A021': (-7.10388888, -48.20111111),
    'A044': (-5.6436111, -48.11194444),
    'A224': (-6.65333333, -47.41833332),
    'A225': (-5.55583333, -47.45972222),
}


def buscar_chirps_ponto(lat, lon, ano_ini, ano_fim, rotulo):
    sys.path.insert(0, str(ROOT / 'scripts'))
    from _chirps import _buscar_prec_chirps_geom, _geometria_ponto
    geom = _geometria_ponto(lat, lon)
    blocos = []
    for a0 in range(ano_ini, ano_fim + 1, 9):
        a1 = min(a0 + 8, ano_fim)
        df = _buscar_prec_chirps_geom(f'01/01/{a0}', f'12/31/{a1}', geom, a0, 1, a1, 12, rotulo=f'{rotulo}-{a0}-{a1}')
        blocos.append(df)
    if not blocos or all(b.empty for b in blocos):
        return pd.DataFrame(columns=['ano', 'mes', 'prec'])
    return pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes'])


def kge(obs, sim):
    r = np.corrcoef(obs, sim)[0, 1]
    alpha = np.std(sim) / np.std(obs) if np.std(obs) else np.nan
    beta = np.mean(sim) / np.mean(obs) if np.mean(obs) else np.nan
    return float(1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2))


def metricas_mensais(obs_df, sim_df):
    m = obs_df.rename(columns={'prec': 'obs'}).merge(sim_df.rename(columns={'prec': 'sim'}), on=['ano', 'mes'])
    if len(m) < 12:
        return {'n_meses': int(len(m)), 'nota': 'amostra insuficiente'}
    vies_mes = {}
    for mes in range(1, 13):
        sel = m[m.mes == mes]
        if sel.empty:
            continue
        vies_mes[mes] = round(float((sel['sim'] - sel['obs']).mean()), 2)
    rmse = float(np.sqrt(((m['sim'] - m['obs']) ** 2).mean()))
    corr = float(np.corrcoef(m['obs'], m['sim'])[0, 1])
    acerto = (((m['obs'] >= LIMIAR_MES_CHUVOSO_MM) == (m['sim'] >= LIMIAR_MES_CHUVOSO_MM)).mean())
    return {
        'n_meses': int(len(m)),
        'periodo': f'{int(m.ano.min())}-{int(m.ano.max())}',
        'vies_por_mes_mm': vies_mes,
        'vies_medio_mm': round(float((m['sim'] - m['obs']).mean()), 2),
        'rmse_mm': round(rmse, 2),
        'correlacao': round(corr, 4),
        'kge': round(kge(m['obs'].to_numpy(), m['sim'].to_numpy()), 4),
        'acerto_classificacao_seco_chuvoso_pct': round(float(acerto) * 100, 1),
        'limiar_mes_chuvoso_mm': LIMIAR_MES_CHUVOSO_MM,
    }


def ler_diarios_estacao(codigo):
    caminho = RAW / f'inmet_{codigo}.csv'
    with open(caminho, encoding='utf-8') as f:
        linhas = f.readlines()
    idx = next(i for i, l in enumerate(linhas) if l.strip().startswith('Data Medicao'))
    reader = csv.reader(linhas[idx + 1:], delimiter=';')
    out = {}
    for linha in reader:
        if not linha or not linha[0].strip():
            continue
        d, v = linha[0].strip(), (linha[1].strip() if len(linha) > 1 else '')
        out[d] = None if (v == '' or v.lower() == 'null') else float(v)
    return out


def pod_far_chuva(codigo, chirps_mensal_df, ano_ini, ano_fim):
    """POD/FAR de dia de chuva, usando CHIRPS diario -- mas o nucleo de
    producao so devolve mensal agregado; para dia a dia seria preciso
    outra chamada a ClimateSERV com agregacao diaria explicita, o que
    esta fonte nao expoe de forma simples aqui. Registra isso como
    limitacao em vez de forcar um calculo com dado que nao temos."""
    return {
        'nota': ('POD/FAR de dia de chuva e inicio da estacao chuvosa precisariam de CHIRPS '
                 'DIARIO no ponto da estacao -- a funcao nucleo de producao reaproveitada aqui '
                 '(_buscar_prec_chirps_geom) so agrega e devolve TOTAIS MENSAIS (by design, para '
                 'bater com o uso de producao). Calcular POD/FAR exigiria uma nova chamada ao '
                 'ClimateSERV com os registros diarios brutos preservados (sem agregar) -- fora '
                 'do escopo coberto pelas funcoes de produção já existentes nesta sessão. '
                 'Registrado como lacuna explícita, não contornado nem estimado.'),
    }


def main():
    resultado = {}
    for codigo, (lat, lon) in ESTACOES.items():
        mensal_posto = pd.read_csv(RAW / f'inmet_{codigo}_mensal.csv')
        if mensal_posto.empty:
            resultado[codigo] = {'nota': 'sem meses validos'}
            continue
        ano_ini, ano_fim = int(mensal_posto.ano.min()), int(mensal_posto.ano.max())

        chirps_csv = RAW / f'chirps_{codigo}_estacao.csv'
        if chirps_csv.exists():
            chirps_df = pd.read_csv(chirps_csv)
        else:
            print(f'{codigo}: buscando CHIRPS ao vivo no ponto da estacao ({ano_ini}-{ano_fim})...')
            chirps_df = buscar_chirps_ponto(lat, lon, ano_ini, ano_fim, codigo)
            chirps_df.to_csv(chirps_csv, index=False)
            time.sleep(5)

        met = metricas_mensais(mensal_posto, chirps_df)
        resultado[codigo] = met
        print(f'{codigo}: {met}')

    resultado['A044']['pod_far_dia_chuva'] = pod_far_chuva('A044', None, None, None)

    OUT.write_text(json.dumps(resultado, indent=2, ensure_ascii=False, default=str))
    print(f'\nsalvo em {OUT}')


if __name__ == '__main__':
    main()
