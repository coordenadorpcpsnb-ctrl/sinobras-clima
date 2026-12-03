#!/usr/bin/env python3
"""
_openmeteo.py — busca de precipitação via Open-Meteo ERA5-Land
Compartilhado por fetch_monthly_data.py e update_dashboard.py — não
duplicar esta função nos dois scripts.
"""

import math
import time
import urllib.request, urllib.error, json, calendar
from datetime import datetime
from functools import reduce

import pandas as pd

# OBSOLETO desde claude/fix-localizacao-envelope (ver
# docs/correcao-localizacao.md e CLAUDE.md armadilha 10): este ponto
# foi gravado em d463f5a (28/07/2026) como "centroide das 34 fazendas",
# mas está a ~230km do envelope real (data/fazendas.geojson) — ERRO
# PROVÁVEL. Mantido só porque update_dashboard.py ainda importa estes
# nomes (import não usado depois do import) — buscar_prec_openmeteo()
# não usa mais estas constantes, usa a grade de pontos dentro do
# envelope (ver _grade_pontos_envelope).
FAZENDAS_LAT = -7.80
FAZENDAS_LON = -47.95


def _meses_da_janela(ano_ini, mes_ini, ano_fim, mes_fim):
    """Lista (ano,mes) de ano_ini/mes_ini até ano_fim/mes_fim, inclusive."""
    meses, y, m = [], ano_ini, mes_ini
    while (y, m) <= (ano_fim, mes_fim):
        meses.append((y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return meses


def _validar_e_agregar_dias_openmeteo(tempos, valores, ano_ini, mes_ini, ano_fim, mes_fim):
    """
    Mesma disciplina de `_chirps.py::_validar_e_agregar_dias` — um mês
    só entra no resultado quando TODOS os dias do calendário têm
    exatamente uma data válida com valor numérico finito e não
    negativo. `daily.time` já vem como string ISO 'YYYY-MM-DD' (sem
    ambiguidade de formato, ao contrário de `date` no ClimateSERV) no
    fuso pedido na própria URL (America/Sao_Paulo) — não há conversão
    de fuso a fazer aqui, o dia calendário já é o dia correto.

    Nunca converte `None`/valor ausente em zero: só uma observação
    numérica real (incluindo 0.0 legítimo) conta como dia coberto.

    Uma data que não pode ser interpretada (`time` não é uma string
    'YYYY-MM-DD' válida) não permite saber a qual mês o registro
    pertenceria — poderia ser qualquer um dos meses da janela
    solicitada (`ano_ini, mes_ini` a `ano_fim, mes_fim`). Por isso,
    tratamento conservador: invalida TODOS os meses da janela, não só
    os que já têm dias válidos acumulados (o mesmo registro poderia
    pertencer a um mês ainda não visto).

    Retorna DataFrame [ano, mes, prec] (sem a coluna 'fonte').
    """
    por_mes = {}            # (ano,mes) -> {dia: prec_valido}
    meses_invalidados = set()
    descartados_sem_identificacao = 0

    for t_str, v in zip(tempos, valores):
        try:
            dt = datetime.strptime(str(t_str), '%Y-%m-%d').date()
        except (ValueError, TypeError):
            descartados_sem_identificacao += 1
            continue

        chave = (dt.year, dt.month)

        if v is None:
            meses_invalidados.add(chave)
            print(f"  ⚠ Open-Meteo: {dt.isoformat()} sem observação "
                  f"(precipitation_sum ausente/None) — mês invalidado, "
                  f"fallback será tentado")
            continue
        try:
            v_f = float(v)
        except (TypeError, ValueError):
            meses_invalidados.add(chave)
            print(f"  ⚠ Open-Meteo: {dt.isoformat()} valor não numérico "
                  f"({v!r}) — mês invalidado, fallback será tentado")
            continue
        if not math.isfinite(v_f):
            meses_invalidados.add(chave)
            print(f"  ⚠ Open-Meteo: {dt.isoformat()} valor não finito "
                  f"(NaN/±inf: {v_f}) — mês invalidado, fallback será tentado")
            continue
        if v_f < 0:
            meses_invalidados.add(chave)
            print(f"  ⚠ Open-Meteo: {dt.isoformat()} valor negativo "
                  f"(fisicamente inválido: {v_f}) — mês invalidado, "
                  f"fallback será tentado")
            continue

        dias_do_mes = por_mes.setdefault(chave, {})
        if dt.day in dias_do_mes:
            meses_invalidados.add(chave)
            print(f"  ⚠ Open-Meteo: {dt.isoformat()} duplicado — mês "
                  f"invalidado, fallback será tentado")
            continue
        dias_do_mes[dt.day] = v_f

    if descartados_sem_identificacao:
        janela = _meses_da_janela(ano_ini, mes_ini, ano_fim, mes_fim)
        meses_invalidados.update(janela)
        print(f"  ⚠ Open-Meteo: {descartados_sem_identificacao} data(s) sem identificação "
              f"confiável (time não interpretável) — não é possível descartá-la(s) com "
              f"segurança; TODOS os meses da janela solicitada ({mes_ini:02d}/{ano_ini} a "
              f"{mes_fim:02d}/{ano_fim}) ficam indisponíveis nesta fonte, fallback será tentado")

    linhas = []
    for (ano, mes), dias_validos in por_mes.items():
        if (ano, mes) in meses_invalidados:
            continue
        n_dias_mes = calendar.monthrange(ano, mes)[1]
        if len(dias_validos) != n_dias_mes:
            print(f"  ⚠ Open-Meteo: {mes:02d}/{ano} com cobertura incompleta "
                  f"({len(dias_validos)}/{n_dias_mes} dias) — mês não aceito, "
                  f"fallback será tentado")
            continue
        linhas.append({'ano': ano, 'mes': mes, 'prec': round(sum(dias_validos.values()), 1)})

    return pd.DataFrame(linhas, columns=['ano', 'mes', 'prec'])


def _grade_pontos_envelope(espacamento_inicial=0.1, minimo_pontos=1, max_tentativas=6):
    """
    Grade de pontos lat/lon dentro do envelope real das fazendas
    (data/fazendas.geojson) — o Open-Meteo não tem endpoint
    zonal/polígono, só aceita pontos, então a alternativa à média
    zonal (usada no CHIRPS, ver _chirps.py::buscar_prec_chirps) é uma
    grade de pontos dentro do polígono e a média entre eles.

    Espaçamento inicial 0.1° é compatível com a resolução nativa do
    ERA5-Land (~0.1°, ~11km no equador) — uma grade mais fina que a
    resolução da própria fonte não agregaria informação real, só
    pontos correlacionados/redundantes.

    Se esse espaçamento não colocar nenhum ponto dentro do polígono
    (geometria estreita ou grade desalinhada com o contorno), reduz
    progressivamente (÷2, até `max_tentativas` vezes) até achar pelo
    menos `minimo_pontos` — mesma lógica de retry adaptativo de
    `_farm_geometry._simplificar_ate_caber`. Com o envelope atual
    (85.020,5 ha, ver CLAUDE.md) isso cai dentro da primeira tentativa.

    Retorna lista de (lat, lon) — calculada em memória a partir do
    envelope já público; nenhuma coordenada é gravada em arquivo por
    esta função.
    """
    from _farm_geometry import poligono
    from shapely.geometry import Point

    poly = poligono()
    minx, miny, maxx, maxy = poly.bounds
    espacamento = espacamento_inicial

    for _ in range(max_tentativas):
        pontos = []
        x = minx
        while x <= maxx + 1e-9:
            y = miny
            while y <= maxy + 1e-9:
                if poly.contains(Point(x, y)):
                    pontos.append((round(y, 6), round(x, 6)))
                y += espacamento
            x += espacamento
        if len(pontos) >= minimo_pontos:
            return pontos
        espacamento /= 2

    # Envelope degenerado (não esperado com a geometria atual) — usa o
    # centroide do polígono só para não travar o pipeline.
    c = poly.centroid
    return [(round(c.y, 6), round(c.x, 6))]


def _requisitar_openmeteo(url, tentativas=3, espera_inicial_segundos=5):
    """
    Dispara `url` ao Open-Meteo, com retry simples em HTTP 429 (rate
    limit) — espera crescente (backoff linear: a API não documenta um
    limite agressivo, isto é só salvaguarda, não uma política
    oficial). Qualquer outro erro (rede, 5xx, timeout) propaga para o
    chamador, que trata como "Open-Meteo indisponível" sem inventar
    zero.
    """
    espera = espera_inicial_segundos
    for tentativa in range(1, tentativas + 1):
        req = urllib.request.Request(
            url, headers={"User-Agent": "sinobras-clima/1.0 (github-actions)"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 and tentativa < tentativas:
                print(f"  ⚠ Open-Meteo: HTTP 429 (rate limit) — nova tentativa em "
                      f"{espera}s ({tentativa}/{tentativas})")
                time.sleep(espera)
                espera *= 2
                continue
            raise


def buscar_prec_openmeteo(ano_ini, mes_ini, ano_fim, mes_fim):
    """
    Precipitação diária via Open-Meteo ERA5-Land → total mensal, média
    de uma grade de pontos dentro do envelope real das fazendas
    (data/fazendas.geojson) — CORRIGIDO em claude/fix-localizacao-envelope
    (ver docs/correcao-localizacao.md e CLAUDE.md armadilha 10). Até
    então usava um único ponto (FAZENDAS_LAT/FAZENDAS_LON), a ~230km
    do envelope real.

    O Open-Meteo aceita latitude/longitude como listas separadas por
    vírgula numa única chamada e devolve uma lista de respostas, uma
    por ponto — então a grade inteira (ver `_grade_pontos_envelope`)
    é pedida de uma vez, não uma chamada por ponto (que esbarraria no
    rate limit/HTTP 429 — ver `_requisitar_openmeteo`).

    Um mês só entra no resultado final quando TODOS os pontos da
    grade têm esse mês com cobertura diária completa (mesma validação
    de sempre por ponto, `_validar_e_agregar_dias_openmeteo`) — a
    média final é sobre a grade inteira, nunca sobre um subconjunto de
    pontos que "sobrou" porque os outros falharam.
    """
    pontos = _grade_pontos_envelope()
    lats = ",".join(f"{lat}" for lat, lon in pontos)
    lons = ",".join(f"{lon}" for lat, lon in pontos)

    ultimo_dia = calendar.monthrange(ano_fim, mes_fim)[1]
    url = (
        f"https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={lats}&longitude={lons}"
        f"&start_date={ano_ini}-{mes_ini:02d}-01"
        f"&end_date={ano_fim}-{mes_fim:02d}-{ultimo_dia:02d}"
        f"&daily=precipitation_sum&timezone=America%2FSao_Paulo"
    )
    vazio = pd.DataFrame(columns=["ano", "mes", "prec", "fonte"])
    try:
        data = _requisitar_openmeteo(url)
    except Exception as e:
        print(f"  ⚠ Open-Meteo indisponível: {e}")
        return vazio

    respostas = data if isinstance(data, list) else [data]
    if len(respostas) != len(pontos):
        print(f"  ⚠ Open-Meteo: resposta com {len(respostas)} ponto(s), "
              f"esperado {len(pontos)} (grade do envelope) — resposta rejeitada")
        return vazio

    mensais_por_ponto = []
    for i, resp in enumerate(respostas):
        try:
            tempos = resp["daily"]["time"]
            valores = resp["daily"]["precipitation_sum"]
        except (KeyError, TypeError) as e:
            print(f"  ⚠ Open-Meteo: resposta do ponto {i+1}/{len(pontos)} da grade "
                  f"sem 'daily' esperado ({e}) — resposta rejeitada")
            return vazio
        if len(tempos) != len(valores):
            print(f"  ⚠ Open-Meteo: ponto {i+1}/{len(pontos)} da grade — quantidade de "
                  f"datas ({len(tempos)}) difere da quantidade de valores "
                  f"({len(valores)}) — resposta rejeitada")
            return vazio

        mensal_ponto = _validar_e_agregar_dias_openmeteo(
            tempos, valores, ano_ini, mes_ini, ano_fim, mes_fim)
        mensais_por_ponto.append(mensal_ponto.rename(columns={"prec": f"prec_{i}"}))

    combinado = reduce(
        lambda a, b: pd.merge(a, b, on=["ano", "mes"], how="inner"),
        mensais_por_ponto)
    if combinado.empty:
        return vazio

    colunas_prec = [c for c in combinado.columns if c.startswith("prec_")]
    combinado["prec"] = combinado[colunas_prec].mean(axis=1).round(1)
    resultado = combinado[["ano", "mes", "prec"]].copy()
    resultado["fonte"] = "OpenMeteo-ERA5"
    return resultado
