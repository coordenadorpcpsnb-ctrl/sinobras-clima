#!/usr/bin/env python3
"""veredito_h1h2h3.py -- Fase CHIRPS-REPR, veredito final com dados reais.

Teste relativo de quebra (Pettitt sobre diferenca/razao/log-razao,
reaproveitando homogeneidade.pettitt + proveniencia_revisao.teste_relativo,
SEM reimplementar) nas comparacoes:
  serie_subst       vs posto(s)
  CHIRPS-envelope   vs posto(s)
  ERA5Land-envelope vs posto(s)

Regra de leitura EXATA (pedida pelo responsavel do projeto):
  - quebra SO em serie_subst (ausente nos postos)              -> H1
  - quebra em TODAS as fontes, incluindo os postos             -> H2
  - quebra nas fontes CHIRPS/ERA5 e AUSENTE nos postos         -> H3
  - qualquer outro padrao                                       -> INDETERMINADO

So 82659 (1984-2026) cobre o periodo da quebra (ago-nov, janela
1985-2005 usada em teste_relativo_quebra.py); as 4 automaticas
(2007-2009+) NAO cobrem esse periodo -- o teste de quebra so e
executado contra 82659. Isso e uma limitacao central, declarada
explicitamente no resultado (1 unico posto, a 87km), nao contornada.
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
PESQ = ROOT / 'data' / 'pesquisa' / 'chirps_repr'
OUT = PESQ / 'veredito_h1h2h3_dados_reais.json'
MESES_PT = {8: 'ago', 9: 'set', 10: 'out', 11: 'nov'}


def pettitt_por_mes_agonov(m2, campo='diferenca'):
    por_mes = {}
    for mes in (8, 9, 10, 11):
        sel = m2[m2.mes == mes].sort_values('ano')
        serie = sel[campo].dropna().to_numpy()
        anos_validos = sel.loc[sel[campo].notna(), 'ano'].to_numpy()
        if len(serie) < 10:
            por_mes[MESES_PT[mes]] = {'n': int(len(serie)), 'nota': 'amostra insuficiente para Pettitt (<10)'}
            continue
        K, idx, p = hom.pettitt(serie)
        por_mes[MESES_PT[mes]] = {'n': int(len(serie)), 'K': K, 'p': p,
                                   'ano_quebra_apontado': int(anos_validos[idx]),
                                   'significativo_p05': bool(p < 0.05)}
    return por_mes


def main():
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')[['ano', 'mes', 'prec']]
    ch_env = pd.read_csv(PESQ / 'chirps_zonal_B_1981_2025.csv').rename(columns={'prec': 'v'})[['ano', 'mes', 'v']]
    era5_env = pd.read_csv(PESQ / 'era5_centroide_C_1981_2025.csv').rename(columns={'prec': 'v'})[['ano', 'mes', 'v']]

    postos = {
        '82659': pd.read_csv(RAW / 'inmet_82659_mensal.csv'),
        'A021': pd.read_csv(RAW / 'inmet_A021_mensal.csv'),
        'A044': pd.read_csv(RAW / 'inmet_A044_mensal.csv'),
        'A224': pd.read_csv(RAW / 'inmet_A224_mensal.csv'),
        'A225': pd.read_csv(RAW / 'inmet_A225_mensal.csv'),
    }

    resultado = {'limitacao_central': (
        'Apenas 82659 (convencional, ARAGUAINA/TO, ~87km da borda do envelope) cobre o '
        'periodo investigado da quebra (1985-2005); as 4 estacoes automaticas comecam em '
        '2007-2009 e NAO permitem testar a quebra de 1994-96 diretamente. O teste de '
        'quebra ago-nov abaixo so e executado contra 82659 -- 1 unico posto, a 87km, nao '
        'uma rede. Qualquer veredito aqui e limitado por essa amostra de 1.'
    )}

    todos_p = []
    chaves_p = []

    for fonte_nome, fonte_df in [('serie_subst', ss), ('CHIRPS_envelope', ch_env), ('ERA5Land_envelope', era5_env)]:
        fonte_col = 'prec' if 'prec' in fonte_df.columns else 'v'
        bloco = {}
        for posto_nome, posto_df in postos.items():
            m = fonte_df.rename(columns={fonte_col: 'fonte'}).merge(
                posto_df.rename(columns={'prec': 'posto'}), on=['ano', 'mes'])
            if len(m) < 20:
                bloco[posto_nome] = {'n_meses_sobrepostos': int(len(m)), 'nota': 'sobreposicao insuficiente'}
                continue
            rel = pr.teste_relativo(m['posto'], m['fonte'], zero_tol=1.0)
            m2 = m.assign(diferenca=rel['diferenca'])
            por_mes = pettitt_por_mes_agonov(m2, 'diferenca')
            bloco[posto_nome] = {
                'n_meses_sobrepostos': int(len(m)),
                'periodo_sobreposto': f'{int(m.ano.min())}-{int(m.ano.max())}',
                'cobre_periodo_da_quebra_1985_2005': bool(m.ano.min() <= 1995 and m.ano.max() >= 2000),
                'pettitt_diferenca_por_mes_agonov': por_mes,
            }
            for mes_nome, r in por_mes.items():
                if 'p' in r:
                    todos_p.append(r['p'])
                    chaves_p.append(f'{fonte_nome}_vs_{posto_nome}_{mes_nome}')
        resultado[fonte_nome] = bloco

    if todos_p:
        bonf_rej, limiar_bonf = hom.bonferroni(todos_p)
        fdr_rej, p_fdr = hom.fdr_bh(todos_p)
        resultado['_multiplicidade'] = {
            chaves_p[i]: {'p_bruto': todos_p[i], 'significativo_bonferroni': bool(bonf_rej[i]),
                          'p_fdr': float(p_fdr[i]), 'significativo_fdr': bool(fdr_rej[i])}
            for i in range(len(todos_p))
        }
        resultado['_limiar_bonferroni'] = limiar_bonf

    # Veredito: só é avaliável contra 82659 (o único com sobreposição na janela da quebra)
    quebra_subst_82659 = any(
        r.get('significativo_p05') for r in resultado['serie_subst'].get('82659', {}).get(
            'pettitt_diferenca_por_mes_agonov', {}).values() if isinstance(r, dict)
    )
    quebra_chirps_82659 = any(
        r.get('significativo_p05') for r in resultado['CHIRPS_envelope'].get('82659', {}).get(
            'pettitt_diferenca_por_mes_agonov', {}).values() if isinstance(r, dict)
    )
    quebra_era5_82659 = any(
        r.get('significativo_p05') for r in resultado['ERA5Land_envelope'].get('82659', {}).get(
            'pettitt_diferenca_por_mes_agonov', {}).values() if isinstance(r, dict)
    )

    if quebra_subst_82659 and not quebra_chirps_82659 and not quebra_era5_82659:
        padrao = 'H1'
    elif quebra_subst_82659 and quebra_chirps_82659 and quebra_era5_82659:
        padrao = 'H2'
    elif (quebra_chirps_82659 or quebra_era5_82659) and not quebra_subst_82659:
        padrao = 'H3'
    else:
        padrao = 'INDETERMINADO'

    resultado['veredito'] = {
        'quebra_serie_subst_vs_82659_p05': quebra_subst_82659,
        'quebra_chirps_envelope_vs_82659_p05': quebra_chirps_82659,
        'quebra_era5_envelope_vs_82659_p05': quebra_era5_82659,
        'padrao_observado': padrao,
        'classificacao_final': (
            f'{padrao} -- mas classificado como SUSTENTADA NO MAXIMO MODERADA (nunca FORTE) '
            'porque se apoia em 1 unico posto a 87km do envelope, nao numa rede de postos. '
            'Amostra de 1 nao permite distinguir com confianca forte entre efeito local do '
            'posto/microclima e sinal regional real.'
        ) if padrao != 'INDETERMINADO' else (
            'INDETERMINADO -- o padrao observado nos testes nao bate limpo em nenhuma das '
            '3 regras de leitura (H1/H2/H3); ver campos acima para o detalhe por fonte.'
        ),
    }

    OUT.write_text(json.dumps(resultado, indent=2, ensure_ascii=False, default=str))
    print(json.dumps(resultado['veredito'], indent=2, ensure_ascii=False))
    print(f'\nsalvo em {OUT}')


if __name__ == '__main__':
    main()
