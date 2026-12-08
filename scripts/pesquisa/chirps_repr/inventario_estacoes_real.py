#!/usr/bin/env python3
"""
inventario_estacoes_real.py — Fase CHIRPS-REPR.

Roda o catálogo INMET real (data/pesquisa/chirps_repr/raw_externo/catalogo_inmet_{M,T}.json,
obtido manualmente pelo responsável do projeto em 08/12/2026, commit d7d7ee9;
movido de scripts/pesquisa/chirps_repr/ para data/.../raw_externo/ no commit
que introduziu esta nota, por organização — mesmo conteúdo/hash)
contra as funções já prontas de inmet_estacoes.py (distância até a borda do
envelope real das fazendas, cobertura temporal da quebra 1985-2005,
classificação de prioridade) e filtra para TO/MA/PA.

Nunca grava o bbox/centroide do envelope — só a distância resultante por
estação, que é o que estava autorizado desde o início desta sub-fase.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CATALOGO_DIR = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'raw_externo'
sys.path.insert(0, str(Path(__file__).parent))

import inmet_estacoes as ie  # noqa: E402

UFS_INTERESSE = ('TO', 'MA', 'PA')


def main():
    m = json.load(open(CATALOGO_DIR / 'catalogo_inmet_M.json', encoding='utf-8'))
    t = json.load(open(CATALOGO_DIR / 'catalogo_inmet_T.json', encoding='utf-8'))
    catalogo = ie.carregar_catalogo(m) + ie.carregar_catalogo(t)

    filtrado = [e for e in catalogo if e['uf'] in UFS_INTERESSE]

    linhas = []
    sem_coordenada = []
    for e in filtrado:
        if e['lat'] is None or e['lon'] is None:
            sem_coordenada.append(e)
            continue
        dist_km = ie.distancia_borda_envelope_km(e['lat'], e['lon'])
        dentro = dist_km <= 0.0
        faixa = ie.faixa_distancia_envelope(dist_km, dentro=dentro)
        cobertura = ie.periodo_cobre_quebra(e['inicio_operacao'], e['fim_operacao'])
        prioridade = ie.classificar_prioridade(e, dist_km, dentro=dentro)
        linhas.append({
            'codigo': e['codigo'],
            'nome': e['nome'],
            'uf': e['uf'],
            'tipo': e['tipo'],
            'situacao': e['situacao'],
            'inicio_operacao': e['inicio_operacao'],
            'fim_operacao': e['fim_operacao'],
            'cobertura_quebra_1985_2005': cobertura,
            'distancia_km': round(dist_km, 1),
            'faixa_distancia': faixa,
            'prioridade': prioridade,
        })

    ordem_prioridade = {'ALTA': 0, 'MEDIA': 1, 'BAIXA': 2}
    linhas.sort(key=lambda r: (ordem_prioridade[r['prioridade']], r['distancia_km']))

    out = {
        'n_catalogo_total': len(catalogo),
        'n_filtrado_TO_MA_PA': len(filtrado),
        'n_sem_coordenada_valida': len(sem_coordenada),
        'n_com_resultado': len(linhas),
        'n_por_prioridade': {
            p: sum(1 for r in linhas if r['prioridade'] == p)
            for p in ('ALTA', 'MEDIA', 'BAIXA')
        },
        'estacoes': linhas,
    }

    out_path = ROOT / 'data' / 'pesquisa' / 'chirps_repr' / 'inventario_estacoes_to_ma_pa.json'
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"catálogo total: {len(catalogo)}  |  TO/MA/PA: {len(filtrado)}  |  "
          f"sem coordenada válida: {len(sem_coordenada)}  |  com resultado: {len(linhas)}")
    print("por prioridade:", out['n_por_prioridade'])
    print(f"gravado em {out_path}")
    return out


if __name__ == '__main__':
    main()
