#!/usr/bin/env python3
"""qc_inmet_real.py -- Fase CHIRPS-REPR, dados diarios reais do BDMEP.

Parseia os 5 CSVs diarios reais (data/pesquisa/chirps_repr/raw_externo/
inmet_<codigo>.csv, formato BDMEP: 9 linhas de cabecalho, linha vazia,
'Data Medicao;PRECIPITACAO TOTAL, DIARIO(mm);', linhas 'YYYY-MM-DD;valor;'
com 'null' literal para ausencia), aplica controle de qualidade e agrega
a mensal.

Disciplina de QC (documentada, nao arbitraria):
- 'null' (string) -> ausente, nunca 0.0.
- Negativo -> fisicamente impossivel, descartado (log).
- Extremo: >200mm em um unico dia e o limiar (compativel com o maior
  diario plausivel de chuva convectiva tropical na regiao -- a propria
  estacao 82659 tem Data Final 2026-11-30 e dezenas de anos de serie;
  valores >200mm/dia sao raros mas NAO sao automaticamente descartados
  aqui -- sao so REGISTRADOS como suspeitos para inspecao, porque um
  aguaceiro real de >200mm em 24h e fisicamente possivel nesta regiao;
  so e descartado se vier seguido do padrao de acumulado (abaixo).
- Acumulado suspeito: um valor alto (>=30mm) seguido imediatamente por
  >=3 dias de 0.0 ou 'null' sem nenhuma chuva real registrada nesse
  intervalo e um padrao classico de pluviometro que falhou e foi lido
  tarde (o valor alto e a SOMA do periodo, nao de 1 dia) -- o DIA do
  valor alto e marcado como suspeito e EXCLUIDO (nunca redistribuido/
  corrigido), o que invalida o mes inteiro (ver abaixo).
- Sequencia repetida suspeita: >=5 dias seguidos com o MESMO valor
  no-zero (sensor travado) -- toda a sequencia e marcada suspeita e
  excluida, invalidando o(s) mes(es) tocado(s).
- Mes so e aceito na agregacao mensal se TODOS os dias do calendario
  tiverem um valor valido (nao ausente, nao negativo, nao marcado
  suspeito) -- mesma disciplina conservadora de
  _chirps.py::_validar_e_agregar_dias / _openmeteo.py (CLAUDE.md
  armadilhas 4 e 6): nunca aceita mes com dia faltante ou invalidado,
  nunca converte ausencia em zero.
"""
import csv
import json
import sys
from calendar import monthrange
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'

ESTACOES = ['82659', 'A021', 'A044', 'A224', 'A225']
LIMIAR_EXTREMO_MM = 200.0
LIMIAR_ACUMULADO_MM = 30.0
MIN_DIAS_ZERO_APOS_ACUMULADO = 3
MIN_DIAS_SEQUENCIA_REPETIDA = 5


def ler_cabecalho_e_diarios(caminho):
    with open(caminho, encoding='utf-8') as f:
        linhas = f.readlines()
    cabecalho = {}
    i = 0
    for i, linha in enumerate(linhas):
        linha = linha.strip()
        if not linha:
            i += 1
            break
        if ':' in linha:
            chave, _, valor = linha.partition(':')
            cabecalho[chave.strip()] = valor.strip()
    # i agora aponta pra linha em branco OU primeira linha de dados; a
    # linha seguinte deve ser o cabecalho da tabela 'Data Medicao;...'
    corpo = linhas[i:]
    # acha a linha 'Data Medicao;...' explicitamente, nao assume posicao fixa
    idx_tabela = None
    for j, linha in enumerate(corpo):
        if linha.strip().startswith('Data Medicao'):
            idx_tabela = j
            break
    if idx_tabela is None:
        raise ValueError(f'{caminho}: cabecalho da tabela "Data Medicao;..." nao encontrado')
    reader = csv.reader(corpo[idx_tabela + 1:], delimiter=';')
    diarios = []
    for linha in reader:
        if not linha or not linha[0].strip():
            continue
        data_str = linha[0].strip()
        valor_str = linha[1].strip() if len(linha) > 1 else ''
        diarios.append((data_str, valor_str))
    return cabecalho, diarios


def qc_diario(diarios):
    """Retorna dict {data_str: valor_float_ou_None} + relatorio de QC."""
    valores = {}
    motivos = defaultdict(list)
    brutos = []
    for data_str, valor_str in diarios:
        if valor_str == '' or valor_str.lower() == 'null':
            valores[data_str] = None
            motivos['ausente'].append(data_str)
            brutos.append((data_str, None))
            continue
        try:
            v = float(valor_str)
        except ValueError:
            valores[data_str] = None
            motivos['nao_numerico'].append(data_str)
            brutos.append((data_str, None))
            continue
        if v < 0:
            valores[data_str] = None
            motivos['negativo'].append(data_str)
            brutos.append((data_str, None))
            continue
        valores[data_str] = v
        brutos.append((data_str, v))
        if v > LIMIAR_EXTREMO_MM:
            motivos['extremo_registrado_nao_descartado'].append((data_str, v))

    # sequencia repetida suspeita (sensor travado): >=N dias seguidos com
    # o MESMO valor nao-zero
    datas_ordenadas = [d for d, _ in brutos]
    i = 0
    while i < len(brutos):
        d0, v0 = brutos[i]
        if v0 is None or v0 == 0.0:
            i += 1
            continue
        j = i
        while j + 1 < len(brutos) and brutos[j + 1][1] == v0:
            j += 1
        tamanho = j - i + 1
        if tamanho >= MIN_DIAS_SEQUENCIA_REPETIDA:
            for k in range(i, j + 1):
                dk, _ = brutos[k]
                valores[dk] = None
                motivos['sequencia_repetida_suspeita'].append(dk)
        i = j + 1

    # acumulado suspeito: valor alto seguido por >=N dias de 0/ausente
    for idx in range(len(brutos)):
        dh, vh = brutos[idx]
        if vh is None or vh < LIMIAR_ACUMULADO_MM:
            continue
        seguintes = brutos[idx + 1: idx + 1 + MIN_DIAS_ZERO_APOS_ACUMULADO]
        if len(seguintes) < MIN_DIAS_ZERO_APOS_ACUMULADO:
            continue
        if all((v is None) or (v == 0.0) for _, v in seguintes):
            # mas só é "suspeito" se o padrão também tiver dia(s) ausente(s)
            # ou zero(s) estranhos; um dia de chuva real seguido de
            # estiagem real não é, por si só, prova de acumulado -- exige
            # pelo menos 1 dos 3 seguintes ser 'null' bruto para contar
            # como falha de leitura, não estiagem real.
            tinha_ausente_bruto = any(
                vs is None and ds in motivos['ausente'] for ds, vs in seguintes
            )
            if tinha_ausente_bruto:
                valores[dh] = None
                motivos['acumulado_suspeito_apos_falha'].append((dh, vh))

    return valores, {k: v for k, v in motivos.items()}


def agregar_mensal(valores_por_dia, ano_min=1981, ano_max=2026):
    """Mes so entra se TODOS os dias do calendario tiverem valor valido
    (nao None). Retorna lista de dicts {ano, mes, prec}."""
    por_mes = defaultdict(dict)
    for data_str, v in valores_por_dia.items():
        try:
            ano, mes, dia = (int(x) for x in data_str.split('-'))
        except ValueError:
            continue
        if not (ano_min <= ano <= ano_max):
            continue
        por_mes[(ano, mes)][dia] = v

    linhas = []
    for (ano, mes), dias in sorted(por_mes.items()):
        n_dias_mes = monthrange(ano, mes)[1]
        if len(dias) != n_dias_mes:
            continue
        if any(v is None for v in dias.values()):
            continue
        linhas.append({'ano': ano, 'mes': mes, 'prec': round(sum(dias.values()), 1)})
    return linhas


def processar_estacao(codigo):
    caminho = RAW / f'inmet_{codigo}.csv'
    cabecalho, diarios = ler_cabecalho_e_diarios(caminho)
    n_dias_brutos = len(diarios)
    valores, motivos = qc_diario(diarios)

    n_ausente_bruto = sum(1 for _, v in diarios if v.strip() == '' or v.strip().lower() == 'null')
    n_invalidado_qc = sum(1 for d, v in valores.items() if v is None) - n_ausente_bruto

    mensal = agregar_mensal(valores)

    return {
        'codigo': codigo,
        'nome': cabecalho.get('Nome'),
        'situacao': cabecalho.get('Situacao'),
        'data_inicial_cabecalho': cabecalho.get('Data Inicial'),
        'data_final_cabecalho': cabecalho.get('Data Final'),
        'lat': float(cabecalho['Latitude']),
        'lon': float(cabecalho['Longitude']),
        'n_dias_brutos': n_dias_brutos,
        'n_dias_ausente_bruto_null': n_ausente_bruto,
        'pct_ausente_bruto': round(100 * n_ausente_bruto / n_dias_brutos, 2) if n_dias_brutos else None,
        'n_dias_invalidado_adicional_por_qc': n_invalidado_qc,
        'motivos_qc': {k: (len(v) if isinstance(v, list) else v) for k, v in motivos.items()},
        'n_meses_mensal_valido': len(mensal),
        'primeiro_mes_valido': f'{mensal[0]["ano"]}-{mensal[0]["mes"]:02d}' if mensal else None,
        'ultimo_mes_valido': f'{mensal[-1]["ano"]}-{mensal[-1]["mes"]:02d}' if mensal else None,
    }, mensal


def main():
    resumo = {}
    for codigo in ESTACOES:
        info, mensal = processar_estacao(codigo)
        resumo[codigo] = info
        out_csv = RAW / f'inmet_{codigo}_mensal.csv'
        with open(out_csv, 'w', encoding='utf-8') as f:
            f.write('ano,mes,prec\n')
            for linha in mensal:
                f.write(f"{linha['ano']},{linha['mes']},{linha['prec']}\n")
        print(f"{codigo}: {info['n_meses_mensal_valido']} meses validos, "
              f"{info['pct_ausente_bruto']}% dias ausentes (bruto), "
              f"motivos QC extra: {info['motivos_qc']}")

    out_json = RAW / 'qc_resumo_inmet_real.json'
    out_json.write_text(json.dumps(resumo, indent=2, ensure_ascii=False))
    print(f'\nresumo salvo em {out_json}')


if __name__ == '__main__':
    main()
