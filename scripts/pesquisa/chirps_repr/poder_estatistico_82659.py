#!/usr/bin/env python3
"""poder_estatistico_82659.py -- Fase CHIRPS-REPR, fechamento (prompt N2), item 2.

Poder estatistico do teste de Pettitt sobre a serie RELATIVA
(diferenca = posto_82659 - serie_subst, mesma convencao de
veredito_h1h2h3.py/proveniencia_revisao.teste_relativo) para set e out,
via simulacao: insere quebras sinteticas de magnitude crescente, em
posicao de ano ALEATORIA (nao fixada no ano suspeito), repete N vezes
por magnitude, mede a fracao de rejeicoes a p<0.05 (poder de UM teste,
sem correcao de multiplicidade -- a correcao e so para os 12 testes
simultaneos do veredito, nao para esta curva).

Compara a magnitude minima detectavel a ~80% de poder com a magnitude
REAL observada na serie relativa (diferenca de medias pre/pos-1996,
mesmos anos usados em homogeneidade_mensal_82659.py) -- responde
explicitamente se o INDETERMINADO e por falta de poder (amostra
pequena) ou por ausencia de efeito real.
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
OUT = PESQ / 'poder_estatistico_82659.json'
MESES_PT = {9: 'set', 10: 'out'}

N_REPETICOES_POR_MAGNITUDE = 800
SEMENTE = 20261208  # data desta rodada, fixa para reprodutibilidade
MAGNITUDES_MM = [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100]
MARGEM_ANOS_BORDA = 3  # nunca insere a quebra nos primeiros/ultimos N anos (pettitt exige n>=3 de cada lado com sentido pratico)


def construir_serie_relativa(mes):
    posto = pd.read_csv(RAW / 'inmet_82659_mensal.csv')
    ss = pd.read_csv(ROOT / 'data' / 'serie_subst.csv')[['ano', 'mes', 'prec']]
    p_posto = posto[posto.mes == mes][['ano', 'prec']].rename(columns={'prec': 'posto'})
    p_ss = ss[ss.mes == mes][['ano', 'prec']].rename(columns={'prec': 'serie_subst'})
    m = p_posto.merge(p_ss, on='ano').dropna().sort_values('ano')
    m = m.assign(diferenca=m['posto'] - m['serie_subst'])
    return m


def poder_para_magnitude(diferenca_real, magnitude_mm, n_rep, rng):
    """Fracao de rejeicoes (p<0.05, Pettitt) ao inserir uma quebra
    sintetica de `magnitude_mm` numa posicao de ano aleatoria, repetido
    `n_rep` vezes. A serie base e a propria serie relativa REAL
    (preserva a variancia/autocorrelacao real), com a quebra sintetica
    SOMADA a partir de uma posicao aleatoria -- nao gera dado do nada,
    perturba o dado real."""
    n = len(diferenca_real)
    if n < 2 * MARGEM_ANOS_BORDA + 2:
        return None
    rejeicoes = 0
    for _ in range(n_rep):
        pos = rng.integers(MARGEM_ANOS_BORDA, n - MARGEM_ANOS_BORDA)
        serie_sintetica = diferenca_real.copy()
        serie_sintetica[pos:] = serie_sintetica[pos:] - magnitude_mm
        _, _, p = hom.pettitt(serie_sintetica)
        if p < 0.05:
            rejeicoes += 1
    return rejeicoes / n_rep


def magnitude_para_80pct(magnitudes, poderes):
    """Interpolacao linear simples entre os 2 pontos que cercam 0.80 no
    eixo de poder. Se nenhum ponto atinge 0.80, retorna None (reporta
    isso explicitamente, nao extrapola)."""
    for i in range(len(poderes) - 1):
        if poderes[i] <= 0.80 <= poderes[i + 1]:
            if poderes[i + 1] == poderes[i]:
                return magnitudes[i]
            frac = (0.80 - poderes[i]) / (poderes[i + 1] - poderes[i])
            return magnitudes[i] + frac * (magnitudes[i + 1] - magnitudes[i])
    return None


def main():
    rng = np.random.default_rng(SEMENTE)
    resultado = {
        'metodo': (
            f'Serie relativa diferenca=posto_82659-serie_subst (mesma convencao de '
            f'veredito_h1h2h3.py). Para cada magnitude (mm), insere uma quebra sintetica '
            f'(subtrai a magnitude a partir de um ano aleatorio, com margem de '
            f'{MARGEM_ANOS_BORDA} anos nas bordas) e roda Pettitt sem correcao de '
            f'multiplicidade (poder de 1 teste). {N_REPETICOES_POR_MAGNITUDE} repeticoes '
            f'por magnitude, semente fixa {SEMENTE} para reprodutibilidade. Grade de '
            f'magnitudes testadas (mm): {MAGNITUDES_MM}.'
        ),
    }

    for mes in (9, 10):
        nome_mes = MESES_PT[mes]
        m = construir_serie_relativa(mes)
        diferenca_real = m['diferenca'].to_numpy(dtype=float)
        n = len(diferenca_real)

        poderes = []
        for mag in MAGNITUDES_MM:
            p = poder_para_magnitude(diferenca_real, mag, N_REPETICOES_POR_MAGNITUDE, rng)
            poderes.append(p)

        mag_80 = magnitude_para_80pct(MAGNITUDES_MM, poderes)

        # Magnitude REAL observada: diferenca de medias da serie relativa
        # pre(1985-1995)/pos(1996-presente), mesmos anos que entraram na
        # serie relativa construida acima (overlap posto x serie_subst).
        pre = m[(m.ano >= 1985) & (m.ano <= 1995)]
        pos = m[m.ano >= 1996]
        mag_real_mm = None
        if len(pre) >= 2 and len(pos) >= 2:
            mag_real_mm = abs(float(pre['diferenca'].mean() - pos['diferenca'].mean()))

        if mag_80 is None:
            diagnostico = (
                'Poder NAO atinge 80% em nenhuma magnitude testada (grade ate '
                f'{MAGNITUDES_MM[-1]}mm) -- amostra (n={n} anos) tem poder baixo '
                'de forma generalizada para esta serie relativa. Isso por si so '
                'ja e evidencia de FALTA DE PODER, independente da magnitude real.'
            )
        elif mag_real_mm is not None:
            if mag_real_mm >= mag_80:
                diagnostico = (
                    f'A magnitude REAL observada ({mag_real_mm:.1f}mm) e MAIOR OU IGUAL '
                    f'a magnitude minima detectavel a 80% de poder ({mag_80:.1f}mm) -- '
                    'o teste TERIA poder suficiente para detectar uma quebra desse '
                    'tamanho. O resultado INDETERMINADO dos 12 testes do veredito '
                    '(nenhum p<0.05) e mais consistente com AUSENCIA DE EFEITO '
                    'detectavel nesta comparacao especifica (posto a 87km, n=1), '
                    'nao com falta de poder.'
                )
            else:
                diagnostico = (
                    f'A magnitude REAL observada ({mag_real_mm:.1f}mm) e MENOR que a '
                    f'magnitude minima detectavel a 80% de poder ({mag_80:.1f}mm) -- '
                    'o teste NAO teria poder suficiente para detectar de forma '
                    'confiavel uma quebra do tamanho real observado. O resultado '
                    'INDETERMINADO e mais consistente com FALTA DE PODER (amostra '
                    'pequena, n=1 posto) do que com ausencia de efeito real.'
                )
        else:
            diagnostico = 'Magnitude real nao pode ser calculada (amostra pre/pos insuficiente).'

        resultado[nome_mes] = {
            'n_anos_serie_relativa': n,
            'curva_poder': {str(mag): poderes[i] for i, mag in enumerate(MAGNITUDES_MM)},
            'magnitude_minima_detectavel_80pct_mm': mag_80,
            'magnitude_real_observada_mm': mag_real_mm,
            'diagnostico_poder_vs_efeito': diagnostico,
        }

    OUT.write_text(json.dumps(resultado, indent=2, ensure_ascii=False))
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    print(f'\nsalvo em {OUT}')


if __name__ == '__main__':
    main()
