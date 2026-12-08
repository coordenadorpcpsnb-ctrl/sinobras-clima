#!/usr/bin/env python3
"""
buscar_chirps_tocantinopolis.py — Fase CHIRPS-REPR.

Busca CHIRPS (mesma funcao nucleo de producao, _buscar_prec_chirps_geom,
sem modificacao) nos dois pontos publicos de Tocantinopolis-TO
fornecidos pelo responsavel do projeto: sede municipal e centroide do
municipio (coordenadas de MUNICIPIO, nunca de fazenda -- permitido pela
politica de privacidade do CLAUDE.md). Mesmo padrao de
buscar_chirps_municipio.py (Araguaina/Colinas), reaproveitado aqui para
um terceiro ponto com teste de sensibilidade (dois pontos em vez de um).
"""
import json
import sys
import time
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from _chirps import _geometria_ponto, _buscar_prec_chirps_geom  # noqa: E402

ROOT = Path(__file__).parent.parent.parent.parent
OUT_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'

# Coordenadas publicas do municipio de Tocantinopolis-TO, fornecidas
# pelo responsavel do projeto (fonte: geografos.com.br, IBGE 1721208).
PONTOS = {
    'tocantinopolis_sede': (-6.3294, -47.4164),
    'tocantinopolis_centroide': (-6.2625, -47.5577),
}

PERIODOS = [
    (1981, 1, 1990, 12),
    (1991, 1, 2000, 12),
    (2001, 1, 2010, 12),
    (2011, 1, 2020, 12),
    (2021, 1, 2025, 12),
]


def buscar_ponto(lat, lon, periodos=PERIODOS, pausa_s=3):
    blocos = []
    for y_ini, m_ini, y_fim, m_fim in periodos:
        ultimo_dia_mes = pd.Period(f'{y_fim}-{m_fim:02d}').days_in_month
        ini = f'{m_ini:02d}/01/{y_ini}'
        fim = f'{m_fim:02d}/{ultimo_dia_mes:02d}/{y_fim}'
        geom = _geometria_ponto(lat, lon)
        mensal = _buscar_prec_chirps_geom(ini, fim, geom, y_ini, m_ini, y_fim, m_fim,
                                           rotulo=f'tocantinopolis {lat:.4f},{lon:.4f}')
        if not mensal.empty:
            blocos.append(mensal[['ano', 'mes', 'prec']])
        time.sleep(pausa_s)
    if not blocos:
        return pd.DataFrame(columns=['ano', 'mes', 'prec'])
    return pd.concat(blocos, ignore_index=True).sort_values(['ano', 'mes']).reset_index(drop=True)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifesto_path = OUT_DIR / 'manifesto_proveniencia.json'
    manifesto = json.loads(manifesto_path.read_text()) if manifesto_path.exists() else {}

    for nome, (lat, lon) in PONTOS.items():
        print(f'\n=== Buscando CHIRPS em {nome} ({lat},{lon}) ===')
        df = buscar_ponto(lat, lon)
        if df.empty:
            print(f'  FALHOU inteiramente para {nome} -- NAO VERIFICAVEL')
            continue
        out = OUT_DIR / f'chirps_municipio_{nome}.csv'
        df.to_csv(out, index=False)
        h = sha256(out.read_bytes()).hexdigest()
        manifesto[out.name] = {
            'fonte': f'CHIRPS (UCSB) via ClimateSERV, ponto publico de {nome.replace("_", " ")} '
                     f'(coordenada de municipio, fornecida pelo responsavel do projeto; fonte: '
                     f'geografos.com.br, IBGE 1721208; nao e coordenada de fazenda) -- mesma '
                     f'funcao nucleo de producao (_chirps.py::_buscar_prec_chirps_geom)',
            'coordenadas_publicas_municipio': f'{lat},{lon}',
            'data_acesso_utc': datetime.now(timezone.utc).isoformat(),
            'sha256': h,
            'n_meses': int(len(df)),
            'cobertura': f"{df['ano'].min()}-{df.loc[df['ano']==df['ano'].min(),'mes'].min():02d} a "
                          f"{df['ano'].max()}-{df.loc[df['ano']==df['ano'].max(),'mes'].max():02d}",
        }
        print(f'  OK: {len(df)} meses salvos em {out}')

    manifesto_path.write_text(json.dumps(manifesto, indent=2, ensure_ascii=False))
    print(f'\nmanifesto atualizado: {manifesto_path}')


if __name__ == '__main__':
    main()
