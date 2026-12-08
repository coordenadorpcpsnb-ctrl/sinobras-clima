#!/usr/bin/env python3
"""homogeneidade_82659.py -- Fase CHIRPS-REPR.

Testa a homogeneidade do unico posto com cobertura historica longa
(82659, ARAGUAINA/TO, convencional, 1984-2026, 246/252 meses validos em
1985-2005) usando Pettitt/SNHT/Buishand (reaproveitados de
homogeneidade.py, sem modificacao) sobre:
  (a) a serie ANUAL do posto (anos com os 12 meses validos);
  (b) o acumulado ago-nov por ano (mesma janela de meses usada em
      teste_relativo_quebra.py para a quebra investigada).

NENHUMA estacao vizinha tem cobertura comparavel (as 4 automaticas
comecam em 2007-2009) -- a homogeneidade de 82659 NAO pode ser
verificada por dupla-massa/comparacao com vizinho nesta rodada. Essa
limitacao e registrada explicitamente no resultado, nao contornada.

Como teste alternativo, busca CHIRPS e ERA5-Land AO VIVO no proprio
ponto de 82659 (mesma funcao nucleo de producao, sem modificar o
arquivo) e roda o teste relativo (diferenca/razao/log-razao + Pettitt,
reaproveitando proveniencia_revisao.teste_relativo) entre o posto real
e cada fonte de satelite no mesmo ponto -- se o posto tiver uma quebra
que as fontes de satelite (no MESMO ponto) nao tem, é evidencia de
problema do PROPRIO POSTO, nao da regiao/CHIRPS.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import homogeneidade as hom  # noqa: E402
import proveniencia_revisao as pr  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
OUT = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'homogeneidade_82659.json'

LAT_82659 = -7.10388888
LON_82659 = -48.20138888  # mesma coordenada publica do cabecalho do CSV da propria estacao


def buscar_chirps_82659():
    """Em blocos de ~9 anos (pedidos de ~45 anos falham no lado do
    servidor do ClimateSERV -- CLAUDE.md armadilha 7/backfill_chirps_historico.py)."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    from _chirps import _buscar_prec_chirps_geom, _geometria_ponto
    geom = _geometria_ponto(LAT_82659, LON_82659)
    blocos = []
    for ano_ini in range(1981, 2026, 9):
        ano_fim = min(ano_ini + 8, 2025)
        for tentativa in range(3):
            df = _buscar_prec_chirps_geom(f'01/01/{ano_ini}', f'12/31/{ano_fim}', geom,
                                           ano_ini, 1, ano_fim, 12, rotulo=f'82659-{ano_ini}-{ano_fim}')
            if not df.empty:
                break
        blocos.append(df)
    if not blocos or all(b.empty for b in blocos):
        return pd.DataFrame(columns=['ano', 'mes', 'prec'])
    return pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes'])


def buscar_era5_82659():
    """Em blocos de ~9 anos, com retry/backoff para HTTP 429 (rate limit
    ja documentado em rodadas anteriores desta pesquisa)."""
    import time
    import urllib.request
    import json as _json
    from calendar import monthrange

    def _bloco(ano_ini, ano_fim):
        url = (f"https://archive-api.open-meteo.com/v1/archive"
               f"?latitude={LAT_82659}&longitude={LON_82659}"
               f"&start_date={ano_ini}-01-01&end_date={ano_fim}-12-31"
               f"&daily=precipitation_sum&timezone=America%2FSao_Paulo")
        for tentativa in range(5):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'sinobras-clima-pesquisa/1.0'})
                with urllib.request.urlopen(req, timeout=60) as r:
                    return _json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code == 429 and tentativa < 4:
                    espera = 20 * (tentativa + 1)
                    print(f'    ERA5 429 (rate limit), esperando {espera}s (tentativa {tentativa+1}/5)...')
                    time.sleep(espera)
                    continue
                print(f'    ERA5 bloco {ano_ini}-{ano_fim} indisponivel: {e}')
                return None
        return None

    por_mes = {}
    for ano_ini in range(1981, 2026, 9):
        ano_fim = min(ano_ini + 8, 2025)
        data = _bloco(ano_ini, ano_fim)
        if data is None:
            continue
        tempos = data['daily']['time']
        valores = data['daily']['precipitation_sum']
        for t, v in zip(tempos, valores):
            ano, mes, _ = (int(x) for x in t.split('-'))
            por_mes.setdefault((ano, mes), []).append(None if v is None else float(v))

    linhas = []
    for (ano, mes), vals in sorted(por_mes.items()):
        if len(vals) != monthrange(ano, mes)[1] or any(v is None for v in vals):
            continue
        linhas.append({'ano': ano, 'mes': mes, 'prec': round(sum(vals), 1)})
    return pd.DataFrame(linhas, columns=['ano', 'mes', 'prec'])


def main():
    mensal = pd.read_csv(RAW / 'inmet_82659_mensal.csv')

    # (a) serie anual -- só anos com os 12 meses
    contagem = mensal.groupby('ano').size()
    anos_completos = contagem[contagem == 12].index
    anual = mensal[mensal.ano.isin(anos_completos)].groupby('ano')['prec'].sum().sort_index()

    # (b) acumulado ago-nov por ano
    agonov = mensal[mensal.mes.isin([8, 9, 10, 11])]
    cont_agonov = agonov.groupby('ano').size()
    anos_agonov_completos = cont_agonov[cont_agonov == 4].index
    agonov_anual = agonov[agonov.ano.isin(anos_agonov_completos)].groupby('ano')['prec'].sum().sort_index()

    resultado = {
        'limitacao': ('Nenhuma estacao vizinha com cobertura comparavel esta disponivel nesta '
                       'rodada (as 4 automaticas do inventario comecam em 2007-2009) -- a '
                       'homogeneidade de 82659 NAO pode ser verificada por dupla-massa/comparacao '
                       'com posto vizinho. Testada aqui so internamente (serie anual/ago-nov '
                       'propria) e contra satelite no mesmo ponto (ver "vs_satelite_mesmo_ponto").'),
        'serie_anual': {
            'n_anos': int(len(anual)),
            'periodo': f'{int(anual.index.min())}-{int(anual.index.max())}' if len(anual) else None,
            'pettitt': dict(zip(('K', 'idx', 'p'), hom.pettitt(anual.to_numpy()))) if len(anual) >= 10 else 'amostra insuficiente',
            'snht': dict(zip(('T', 'idx'), hom.snht(anual.to_numpy()))) if len(anual) >= 10 else 'amostra insuficiente',
            'buishand': dict(zip(('Q', 'R', 'idx'), hom.buishand(anual.to_numpy()))) if len(anual) >= 10 else 'amostra insuficiente',
        },
        'acumulado_ago_nov_anual': {
            'n_anos': int(len(agonov_anual)),
            'periodo': f'{int(agonov_anual.index.min())}-{int(agonov_anual.index.max())}' if len(agonov_anual) else None,
            'pettitt': dict(zip(('K', 'idx', 'p'), hom.pettitt(agonov_anual.to_numpy()))) if len(agonov_anual) >= 10 else 'amostra insuficiente',
        },
    }
    if resultado['serie_anual']['pettitt'] != 'amostra insuficiente':
        idx = resultado['serie_anual']['pettitt']['idx']
        resultado['serie_anual']['ano_quebra_apontado'] = int(anual.index[idx])
    if resultado['acumulado_ago_nov_anual']['pettitt'] != 'amostra insuficiente':
        idx = resultado['acumulado_ago_nov_anual']['pettitt']['idx']
        resultado['acumulado_ago_nov_anual']['ano_quebra_apontado'] = int(agonov_anual.index[idx])

    chirps_csv = RAW / 'chirps_82659_1981_2025.csv'
    if chirps_csv.exists():
        chirps_82659 = pd.read_csv(chirps_csv)
        print(f'  CHIRPS (cache ja existente): {len(chirps_82659)} meses.')
    else:
        print('Buscando CHIRPS ao vivo no ponto de 82659 (pode levar alguns minutos)...')
        chirps_82659 = buscar_chirps_82659()
        chirps_82659.to_csv(chirps_csv, index=False)
        print(f'  CHIRPS: {len(chirps_82659)} meses obtidos.')

    era5_csv = RAW / 'era5_82659_1981_2025.csv'
    if era5_csv.exists():
        era5_82659 = pd.read_csv(era5_csv)
        print(f'  ERA5-Land (cache ja existente): {len(era5_82659)} meses.')
    else:
        print('Buscando ERA5-Land (Open-Meteo) ao vivo no ponto de 82659...')
        try:
            era5_82659 = buscar_era5_82659()
            era5_82659.to_csv(era5_csv, index=False)
            print(f'  ERA5-Land: {len(era5_82659)} meses obtidos.')
        except Exception as e:
            print(f'  ERA5-Land INDISPONIVEL nesta rodada ({e}) -- registrado como limitacao, nao contornado.')
            era5_82659 = pd.DataFrame(columns=['ano', 'mes', 'prec'])

    vs_satelite = {}
    fontes = [('CHIRPS_mesmo_ponto', chirps_82659, 'prec')]
    if not era5_82659.empty:
        fontes.append(('ERA5Land_mesmo_ponto', era5_82659, 'prec'))
    else:
        vs_satelite['ERA5Land_mesmo_ponto'] = 'INDISPONIVEL nesta rodada (Open-Meteo rate-limited / conexao instavel apos multiplas tentativas com backoff) -- nao contornado'
    for nome, df_sat, col in fontes:
        m = mensal.merge(df_sat.rename(columns={col: 'sat'}), on=['ano', 'mes'])
        if m.empty:
            vs_satelite[nome] = 'sem sobreposicao'
            continue
        rel = pr.teste_relativo(m['prec'], m['sat'], zero_tol=1.0)
        m2 = m.assign(diferenca=rel['diferenca'])
        por_mes_agonov = {}
        for mes in (8, 9, 10, 11):
            sel = m2[m2.mes == mes].sort_values('ano')
            serie = sel['diferenca'].dropna().to_numpy()
            anos_validos = sel.loc[sel['diferenca'].notna(), 'ano'].to_numpy()
            if len(serie) < 10:
                por_mes_agonov[mes] = {'n': int(len(serie)), 'nota': 'amostra insuficiente'}
                continue
            K, idx, p = hom.pettitt(serie)
            por_mes_agonov[mes] = {'n': int(len(serie)), 'K': K, 'p': p,
                                    'ano_quebra_apontado': int(anos_validos[idx])}
        vs_satelite[nome] = {
            'n_meses_sobrepostos': int(len(m)),
            'periodo_sobreposto': f'{int(m.ano.min())}-{int(m.ano.max())}',
            'pettitt_diferenca_por_mes_agonov': por_mes_agonov,
        }
    resultado['vs_satelite_mesmo_ponto'] = vs_satelite

    OUT.write_text(json.dumps(resultado, indent=2, ensure_ascii=False, default=str))
    print(json.dumps(resultado, indent=2, ensure_ascii=False, default=str))
    print(f'\nsalvo em {OUT}')


if __name__ == '__main__':
    main()
