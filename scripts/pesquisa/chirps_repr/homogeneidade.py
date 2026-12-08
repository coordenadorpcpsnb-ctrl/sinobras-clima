#!/usr/bin/env python3
"""
homogeneidade.py — Fase CHIRPS-REPR.

Implementacao independente de 3 testes classicos de homogeneidade de
series climaticas, usados para investigar a quebra Set/Out ~1994-1996
em data/serie_subst.csv (ver docs/chirps-repr-relatorio.md).

Nenhuma funcao aqui le arquivo nenhum do repositorio — recebem um
array numpy/lista e devolvem o resultado do teste. Mantidas isoladas
de qualquer logica de producao.
"""
import math

import numpy as np


def pettitt(x):
    """
    Teste de Pettitt (nao-parametrico, baseado em postos).
    Retorna (K, ponto_de_quebra_0indexado, p_aproximado).
    `ponto_de_quebra` e o INDICE do ultimo elemento do primeiro segmento
    (ex.: 0 = quebra logo apos o primeiro elemento).
    p aproximado via formula assintotica (Pettitt, 1979).
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        raise ValueError("Pettitt exige n>=3")

    # U_t = soma_{i=1..t} soma_{j=t+1..n} sign(x_i - x_j)
    # Forma O(n^2) direta, deliberadamente simples para ser facil de
    # auditar/comparar com outra implementacao, dado que n aqui e <=550.
    sinais = np.sign(x[:, None] - x[None, :])  # sign(x_i - x_j)
    U = np.zeros(n - 1)
    for t in range(n - 1):
        U[t] = sinais[: t + 1, t + 1 :].sum()

    K = int(np.max(np.abs(U)))
    ponto = int(np.argmax(np.abs(U)))

    # p aproximado (Pettitt 1979, eq. assintotica)
    p = 2.0 * math.exp((-6.0 * K**2) / (n**3 + n**2))
    p = min(1.0, p)
    return K, ponto, p


def snht(x):
    """
    SNHT (Standard Normal Homogeneity Test, Alexandersson 1986),
    teste de quebra unica no nivel medio de uma serie padronizada.
    Retorna (T_max, ponto_de_quebra_0indexado) — ponto e o indice do
    ultimo elemento do primeiro segmento (T_v maximo em v=ponto+1,
    1-indexado na formula classica).
    Sem tabela critica embutida (p-valor por tabela exige
    interpolacao de tabela publicada — fora de escopo; o veredito
    usa o valor de T e o padrao de quebra, nao um p formal, como a
    literatura de homogeneizacao tipicamente faz para o SNHT).
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        raise ValueError("SNHT exige n>=3")
    media = x.mean()
    dp = x.std(ddof=0)
    if dp == 0:
        return 0.0, 0

    z = (x - media) / dp
    Ts = np.zeros(n - 1)
    for v in range(1, n):
        z1 = z[:v]
        z2 = z[v:]
        z1m = z1.mean()
        z2m = z2.mean()
        Ts[v - 1] = v * z1m**2 + (n - v) * z2m**2

    idx = int(np.argmax(Ts))
    return float(Ts[idx]), idx


def buishand(x):
    """
    Teste de Buishand (soma acumulada de desvios padronizados).
    Retorna (Q, R, ponto_de_quebra_0indexado) onde Q = max|S_k| e
    R = max(S)-min(S), ambos sobre a soma acumulada
    S_k = soma_{i=1..k} (x_i - media)/dp. `ponto` e o k (1-indexado
    na formula classica, aqui devolvido 0-indexado) de max|S_k|.
    Sem tabela critica embutida (mesma observacao do SNHT acima).
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        raise ValueError("Buishand exige n>=3")
    media = x.mean()
    dp = x.std(ddof=0)
    if dp == 0:
        return 0.0, 0.0, 0

    S = np.cumsum((x - media) / dp)
    Q = float(np.max(np.abs(S)))
    R = float(np.max(S) - np.min(S))
    ponto = int(np.argmax(np.abs(S)))
    return Q, R, ponto


def mann_kendall(x):
    """
    Teste de Mann-Kendall (tendencia monotonica), com correcao de
    variancia para empates. Retorna (S, z, p_bicaudal).
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        raise ValueError("Mann-Kendall exige n>=3")

    S = 0
    for k in range(n - 1):
        S += np.sum(np.sign(x[k + 1 :] - x[k]))

    # correcao de variancia para empates
    _, contagens = np.unique(x, return_counts=True)
    termo_empates = np.sum(contagens * (contagens - 1) * (2 * contagens + 5))
    var_S = (n * (n - 1) * (2 * n + 5) - termo_empates) / 18.0

    if S > 0:
        z = (S - 1) / math.sqrt(var_S) if var_S > 0 else 0.0
    elif S < 0:
        z = (S + 1) / math.sqrt(var_S) if var_S > 0 else 0.0
    else:
        z = 0.0

    p = 2.0 * (1.0 - _normal_cdf(abs(z)))
    return int(S), float(z), float(p)


def sen_slope(x):
    """Estimador de inclinacao de Sen (mediana das inclinacoes par a par)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        raise ValueError("Sen exige n>=2")
    inclinacoes = []
    for i in range(n - 1):
        for j in range(i + 1, n):
            inclinacoes.append((x[j] - x[i]) / (j - i))
    return float(np.median(inclinacoes))


def _normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def bonferroni(p_valores, alpha=0.05):
    """Retorna lista de bool (rejeita H0 de homogeneidade) apos Bonferroni."""
    m = len(p_valores)
    limiar = alpha / m
    return [p <= limiar for p in p_valores], limiar


def fdr_bh(p_valores, alpha=0.05):
    """
    Benjamini-Hochberg FDR. Retorna (rejeita[bool por indice original],
    p_ajustado[por indice original]).
    """
    p = np.asarray(p_valores, dtype=float)
    m = len(p)
    ordem = np.argsort(p)
    p_ordenado = p[ordem]

    p_ajustado_ordenado = np.empty(m)
    menor_ate_agora = 1.0
    for i in range(m - 1, -1, -1):
        valor = p_ordenado[i] * m / (i + 1)
        menor_ate_agora = min(menor_ate_agora, valor)
        p_ajustado_ordenado[i] = menor_ate_agora

    p_ajustado = np.empty(m)
    p_ajustado[ordem] = p_ajustado_ordenado
    rejeita = p_ajustado <= alpha
    return rejeita.tolist(), p_ajustado.tolist()
