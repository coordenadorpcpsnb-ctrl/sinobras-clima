#!/usr/bin/env python3
"""
proveniencia_revisao.py — Fase CHIRPS-REPR, revisao v2.

Funcoes de analise reutilizaveis para discriminar pluviometro real de
produto de grade/satelite, mais robustas que correlacao bruta (que so
capta sazonalidade comum, nao a origem do dado):

- anomalia_mensal: remove a climatologia MENSAL de cada serie antes de
  comparar (climatologia calculada so com os dados da propria serie).
- correlacao_anomalia_por_subperiodo: correlaciona as anomalias de duas
  series, separando por subperiodo (ex.: antes/depois de uma quebra).
- pct_meses_identicos / distribuicao_diferencas: quantificam o quanto
  duas series batem em valor absoluto.
- freq_zero_exato: pluviometro real tem muitos zeros exatos em mes seco;
  produto de grade raramente da exatamente 0.000 -- bom discriminador.
- teste_relativo: diferenca, razao e log-razao entre duas series, mes a
  mes, com tratamento explicito de zero/quase-zero no denominador (nunca
  descarta silenciosamente -- marca como NaN e informa quantos).

Nao toca nenhum arquivo de producao.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def anomalia_mensal(df: pd.DataFrame, mes_col: str, val_col: str) -> pd.Series:
    """Valor do mes menos a climatologia desse mes-do-ano, calculada
    so com os dados da propria serie (nunca usa a climatologia de
    outra fonte)."""
    clim = df.groupby(mes_col)[val_col].transform('mean')
    return df[val_col] - clim


def correlacao_anomalia_por_subperiodo(a: pd.DataFrame, b: pd.DataFrame,
                                        val_a: str, val_b: str,
                                        ano_col: str = 'ano', mes_col: str = 'mes',
                                        split_year: int = 1996) -> dict:
    """Correlaciona a ANOMALIA mensal de `a` com a de `b`, separando
    antes/depois de `split_year` (>= split_year cai no subperiodo
    "pos"). Climatologia de cada subperiodo calculada separadamente
    dentro daquele subperiodo (para nao vazar informacao do outro
    lado da quebra)."""
    m = a.merge(b, on=[ano_col, mes_col], how='inner', suffixes=('_a', '_b'))
    out = {}
    for rotulo, cond in [('pre', m[ano_col] < split_year), ('pos', m[ano_col] >= split_year)]:
        sub = m[cond]
        if len(sub) < 24:
            out[rotulo] = {'n': int(len(sub)), 'correlacao_anomalia': None,
                           'motivo': 'amostra insuficiente (<24 meses)'}
            continue
        anom_a = anomalia_mensal(sub.rename(columns={val_a: 'v'}), mes_col, 'v')
        anom_b = anomalia_mensal(sub.rename(columns={val_b: 'v'}), mes_col, 'v')
        r = float(np.corrcoef(anom_a, anom_b)[0, 1])
        out[rotulo] = {'n': int(len(sub)), 'correlacao_anomalia': r}
    return out


def pct_meses_identicos(a: pd.Series, b: pd.Series, tol: float = 0.5) -> float:
    """% de meses com |a-b| < tol (mm)."""
    diff = (a - b).abs()
    return float((diff < tol).mean() * 100)


def distribuicao_diferencas(a: pd.Series, b: pd.Series) -> dict:
    diff = a - b
    return {
        'min': float(diff.min()), 'p25': float(diff.quantile(.25)),
        'mediana': float(diff.median()), 'p75': float(diff.quantile(.75)),
        'max': float(diff.max()), 'media': float(diff.mean()), 'dp': float(diff.std()),
    }


def freq_zero_exato(serie: pd.Series, tol: float = 1e-9) -> dict:
    """Fracao de meses com valor exatamente (ou quase exatamente) zero."""
    n = len(serie)
    n_zero = int((serie.abs() < tol).sum())
    return {'n': n, 'n_zero_exato': n_zero, 'pct_zero_exato': float(n_zero / n * 100) if n else None}


def teste_relativo(a: pd.Series, b: pd.Series, zero_tol: float = 1.0) -> dict:
    """Diferenca, razao e log-razao entre `a` e `b`, mes a mes.
    Quando `b` < zero_tol mm, razao e log-razao ficam NaN para aquele
    mes (nunca um numero absurdo por denominador quase-zero) -- conta
    quantos meses foram descartados dessa forma, nunca silenciosamente."""
    diff = a - b
    seguro = b.where(b >= zero_tol)
    n_descartados = int((b < zero_tol).sum())
    razao = a / seguro
    log_razao = np.log(a.where(a > 0) / seguro)
    return {
        'diferenca': diff, 'razao': razao, 'log_razao': log_razao,
        'n_meses_denominador_proximo_de_zero_descartados_da_razao': n_descartados,
    }


def classificar_pluviometro_vs_grade(corr_anom_pre, corr_anom_pos, pct_identicos,
                                      pct_zero_candidata, pct_zero_referencia) -> str:
    """Criterio explicito (documentado em docs/chirps-repr-relatorio.md):

    - DERIVADA DE GRADE: correlacao de ANOMALIA alta (>=0.80) em ambos
      os subperiodos E frequencia de zero exato da candidata proxima
      da referencia de grade (diferenca <5 pontos percentuais) E
      %identicos razoavelmente alto (>=15%). Produto de grade tende a
      repetir o padrao fino de outro produto de grade vizinho, mesmo
      sem ser byte-identico.
    - PROVAVELMENTE PLUVIOMETRO: frequencia de zero exato da candidata
      MUITO maior que a da referencia de grade (diferenca >=10 pontos
      percentuais, pluviometro real registra zero com mais frequencia
      que satelite em mes seco marginal) E correlacao de anomalia
      moderada/baixa (<0.80) em pelo menos um subperiodo.
    - INDETERMINADA: qualquer combinacao que nao bata limpo nos dois
      criterios acima -- NUNCA forcar uma classificacao forte so com
      evidencia parcial ou conflitante entre subperiodos.
    """
    def ok(x):
        return x is not None

    if not (ok(corr_anom_pre) and ok(corr_anom_pos)):
        return 'INDETERMINADA (amostra insuficiente em algum subperiodo)'

    diff_zero = pct_zero_candidata - pct_zero_referencia

    grade_forte = corr_anom_pre >= 0.80 and corr_anom_pos >= 0.80 and diff_zero < 5 and pct_identicos >= 15
    pluvio_forte = diff_zero >= 10 and (corr_anom_pre < 0.80 or corr_anom_pos < 0.80)

    if grade_forte and not pluvio_forte:
        return 'DERIVADA DE GRADE'
    if pluvio_forte and not grade_forte:
        return 'PROVAVELMENTE PLUVIOMETRO'
    return 'INDETERMINADA (criterios nao convergem ou evidencia parcial -- ver detalhe numerico)'
