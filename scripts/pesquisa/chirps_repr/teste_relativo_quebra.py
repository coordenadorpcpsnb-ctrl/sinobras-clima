#!/usr/bin/env python3
"""teste_relativo_quebra.py -- Fase CHIRPS-REPR v2, item 3 (corrigido).

O teste relativo correto para H1 e: ha uma QUEBRA (Pettitt) na serie
relativa (serie_subst op referencia) por volta de 1994-96? Nao "a media
da razao e diferente de 1/0" (isso testaria vies constante, nao quebra).
Roda Pettitt (reaproveitado de homogeneidade.py, sem modificacao) sobre
diferenca, razao e log-razao, mes a mes (ago-nov), contra CHIRPS e
ERA5-Land."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import homogeneidade as hom  # noqa: E402
import proveniencia_revisao as pr  # noqa: E402

ROOT = Path(__file__).parent.parent.parent.parent
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
OUT = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'resultados_teste_relativo_quebra.json'
MESES_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def main():
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')
    ch = pd.read_csv(ROOT / 'data' / 'chirps_1981_2025.csv').rename(columns={'prec': 'chirps'})
    era5 = pd.read_csv(RAW / 'era5land_openmeteo_1981_2025.csv').rename(columns={'prec': 'era5'})
    m = ss.merge(ch, on=['ano', 'mes']).merge(era5, on=['ano', 'mes']).sort_values(['mes', 'ano'])

    resultado = {}
    for ref_nome, ref_col in [('CHIRPS', 'chirps'), ('ERA5Land', 'era5')]:
        rel = pr.teste_relativo(m['prec'], m[ref_col], zero_tol=1.0)
        m2 = m.assign(diferenca=rel['diferenca'], razao=rel['razao'], log_razao=rel['log_razao'])
        por_mes = {}
        for mes in range(8, 12):
            sel = m2[m2['mes'] == mes].sort_values('ano')
            linha = {}
            for campo in ('diferenca', 'razao', 'log_razao'):
                serie = sel[campo].dropna().to_numpy()
                if len(serie) < 10:
                    linha[campo] = {'n': int(len(serie)), 'nota': 'amostra insuficiente para Pettitt'}
                    continue
                anos_validos = sel.loc[sel[campo].notna(), 'ano'].to_numpy()
                K, idx, p = hom.pettitt(serie)
                ano_quebra = int(anos_validos[idx])
                linha[campo] = {'n': int(len(serie)), 'K': K, 'p': p, 'ano_quebra_apontado': ano_quebra}
            por_mes[MESES_PT[mes - 1]] = linha
        resultado[ref_nome] = por_mes

    # Bonferroni/FDR sobre os p-valores de 'diferenca' (campo mais robusto,
    # sem problema de denominador) nos 2 referencias x 4 meses = 8 testes
    ps = []
    chaves = []
    for ref_nome, por_mes in resultado.items():
        for mes, campos in por_mes.items():
            if 'p' in campos.get('diferenca', {}):
                ps.append(campos['diferenca']['p'])
                chaves.append(f'{ref_nome}_{mes}_diferenca')
    if ps:
        bonf_rej, limiar_bonf = hom.bonferroni(ps)
        fdr_rej, p_fdr = hom.fdr_bh(ps)
        resultado['_multiplicidade_diferenca'] = {
            chaves[i]: {'p_bruto': ps[i], 'significativo_bonferroni': bool(bonf_rej[i]),
                        'p_fdr': float(p_fdr[i]), 'significativo_fdr': bool(fdr_rej[i])}
            for i in range(len(ps))
        }
        resultado['_limiar_bonferroni'] = limiar_bonf

    OUT.write_text(json.dumps(resultado, indent=2, ensure_ascii=False))
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    print(f'\nsalvo em {OUT}')


if __name__ == '__main__':
    main()
