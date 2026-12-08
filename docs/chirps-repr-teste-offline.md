# Teste offline com os polígonos reais das fazendas (CHIRPS-REPR)

Este teste **não roda no ambiente do repositório** — ele precisa do arquivo
com os perímetros reais das fazendas, que nunca deve ser versionado aqui
(dado sensível/corporativo). Rode isto localmente, na sua máquina, com o
Python já instalado.

## O que o script faz

`scripts/pesquisa/chirps_repr/teste_poligonos_offline.py` baixa CHIRPS (v3
e, se disponível, v2 "clássico") mês a mês desde 1996, calcula a
precipitação regional de 3 formas sobre os polígonos reais das suas
fazendas (média simples entre fazendas, média ponderada pela área, média de
todos os pixels dentro dos polígonos) e compara cada uma com
`data/serie_subst.csv` (viés por mês, % de meses idênticos a ±0,5mm,
correlação).

**O script nunca grava coordenada, nome de fazenda ou série por fazenda em
nenhum arquivo de saída** — só a série regional já agregada e as métricas
de comparação, em `data/pesquisa/chirps_repr/offline/`.

## Passo a passo no Windows

### 1. Pré-requisitos

- Python 3.11+ instalado (https://www.python.org/downloads/windows/, marque
  "Add python.exe to PATH" no instalador).
- Este repositório clonado/baixado na sua máquina.

### 2. Instalar as dependências

Abra o PowerShell (ou Prompt de Comando) na pasta do repositório e rode:

```powershell
pip install numpy pandas rasterio rasterstats shapely pyproj
```

Se `rasterio` falhar ao instalar via `pip` no Windows (é comum, por causa
das dependências nativas GDAL), use o Conda em vez disso:

```powershell
conda install -c conda-forge rasterio rasterstats shapely pyproj numpy pandas
```

### 3. Preparar o arquivo de polígonos

Você precisa de um arquivo **GeoJSON** (`FeatureCollection`, uma `Feature`
por fazenda, geometria `Polygon` ou `MultiPolygon`, coordenadas em
WGS84/EPSG:4326 — o padrão "latitude/longitude" comum). Se você só tem um
Shapefile ou KML, converta primeiro (ex.: abrindo no QGIS e exportando como
GeoJSON, ou com `ogr2ogr origem.geojson origem.shp`).

Qualquer coluna de nome/id de fazenda no arquivo é ignorada pelo script —
não precisa remover antes, mas evite deixar esse arquivo em pastas
sincronizadas/compartilhadas desnecessariamente, já que ele tem o dado
sensível que o script existe justamente para não versionar.

### 4. Definir a variável de ambiente e rodar

No PowerShell, na mesma sessão onde você vai rodar o script:

```powershell
$env:SINOBRAS_FAZENDAS_PATH = "C:\caminho\completo\para\fazendas_reais.geojson"
python scripts\pesquisa\chirps_repr\teste_poligonos_offline.py
```

No Prompt de Comando (cmd), a sintaxe da variável é diferente:

```cmd
set SINOBRAS_FAZENDAS_PATH=C:\caminho\completo\para\fazendas_reais.geojson
python scripts\pesquisa\chirps_repr\teste_poligonos_offline.py
```

Se a variável não estiver definida, ou o arquivo não existir no caminho
informado, o script encerra com uma mensagem clara explicando o que fazer —
não trava nem gera erro confuso.

### 5. O que esperar

O script baixa um raster por mês desde 1996 (pode levar vários minutos,
dependendo da sua conexão — são ~29 anos × 12 meses × até 2 fontes). Ao
final, você terá em `data/pesquisa/chirps_repr/offline/`:

- `serie_regional_chirps_v3.csv` e `serie_regional_chirps_v2.csv` — a série
  mensal regional agregada (3 colunas de variante), sem nenhuma informação
  por fazenda.
- `metricas_comparacao.json` — viés por mês, % de meses idênticos e
  correlação, para cada combinação de fonte × variante.

### 6. Devolver o resultado

Depois de rodar, me envie só os 3 arquivos de `data/pesquisa/chirps_repr/offline/`
— eles não contêm nenhuma coordenada ou identificação de fazenda, então
podem ser compartilhados/versionados normalmente se você quiser.
