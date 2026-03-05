import streamlit as st
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from pyproj import Transformer
import re
import io
import base64

# --- CONFIGURAÇÃO E ESTILO (Mantendo seu layout) ---
st.set_page_config(page_title="Conversor Geo-Especializado", layout="wide")

def get_base64(bin_file):
    with open(bin_file, 'rb') as f:
        return base64.b64encode(f.read()).decode()

try:
    bin_str = get_base64('fundo.png')
    st.markdown(f'''
    <style>
    .stApp {{
        background-image: url("data:image/png;base64,{bin_str}");
        background-size: cover;
        background-position: center;
    }}
    .main .block-container {{ max-width: 900px; padding-top: 2rem; }}
    div.stButton > button {{ background-color: #1a5276; color: white; width: 100%; font-weight: bold; height: 3em; }}
    </style>
    ''', unsafe_allow_html=True)
except:
    st.info("Layout visual padrão ativado.")

# --- MOTORES DE CONVERSÃO ---
# Transformadores de coordenadas
# EPSG 4674 (SIRGAS 2000) para EPSG 31982 (UTM 22S)
to_utm = Transformer.from_crs("EPSG:4674", "EPSG:31982", always_xy=True)
from_utm = Transformer.from_crs("EPSG:31982", "EPSG:4674", always_xy=True)

def parse_gms(gms_str):
    partes = re.findall(r"(\d+\.?\d*|[NSEW])", gms_str)
    if len(partes) < 4: return 0.0
    d, m, s, dir = float(partes[0]), float(partes[1]), float(partes[2]), partes[3]
    dec = d + (m / 60) + (s / 3600)
    return dec * -1 if dir in ['S', 'W', 'O'] else dec

# --- CARREGAMENTO DO GEOJSON ---
@st.cache_data
def load_geojson():
    # Carrega os dados espaciais (Municípios e Conexões)
    gdf = gpd.read_file("poligonos_mun_conex.geojson")
    if gdf.crs != "EPSG:4674":
        gdf = gdf.to_crs("EPSG:4674")
    return gdf

# --- INTERFACE ---
st.markdown('<h1 style="text-align: center; background-color: #f4e7d7; border-radius: 10px;">Conversor Multi-Coordenadas</h1>', unsafe_allow_html=True)

# 1. Seleção do Tipo de Entrada
tipo_entrada = st.selectbox(
    "Selecione o formato de entrada no arquivo:",
    ["GMS (Graus, Minutos, Segundos - SIRGAS 2000)", 
     "Decimal (Graus Decimais - SIRGAS 2000)", 
     "UTM 22S (SAD69/SIRGAS - EPSG:31982)"]
)

uploaded_file = st.file_uploader("Upload do arquivo .txt ou .csv", type=["txt", "csv"])

if uploaded_file:
    df_input = pd.read_csv(uploaded_file)
    gdf_base = load_geojson()
    
    if st.button("PROCESSAR E CRUZAR DADOS"):
        resultados = []
        
        for _, row in df_input.iterrows():
            try:
                # Lógica de extração de Lat/Lon baseada na escolha
                if "GMS" in tipo_entrada:
                    parts = row['coordenada'].split(" ")
                    lat, lon = parse_gms(parts[0]), parse_gms(parts[1])
                elif "Decimal" in tipo_entrada:
                    parts = row['coordenada'].split(" ")
                    lat, lon = float(parts[0]), float(parts[1])
                else: # UTM 22S
                    parts = row['coordenada'].split(" ")
                    east, north = float(parts[0]), float(parts[1])
                    lon, lat = from_utm.transform(east, north)

                # 1. Cálculo UTM (para o campo KM se necessário ou apenas conversão)
                east_22s, north_22s = to_utm.transform(lon, lat)
                
                # 2. Cruzamento Espacial (Spatial Join)
                ponto = Point(lon, lat)
                match = gdf_base[gdf_base.contains(ponto)]
                
                municipio = match['municipio'].values[0] if not match.empty else "Não Encontrado"
                conexoes = match['nº de conexões'].values[0] if not match.empty else 0
                km = row.get('km', 0) # Mantém o KM original se existir no arquivo

                resultados.append({
                    "Id": row['Id'],
                    "Lat_GD": lat, "Lon_GD": lon,
                    "UTM_E": east_22s, "UTM_N": north_22s,
                    "Município": municipio,
                    "Nº Conexões": conexoes,
                    "KM": km
                })
            except Exception as e:
                st.error(f"Erro no ponto {row['Id']}: {e}")

        df_final = pd.DataFrame(resultados)
        st.success("Processamento concluído com sucesso!")
        st.dataframe(df_final)

        # Download
        csv = df_final.to_csv(index=False).encode('utf-8')
        st.download_button("📥 Baixar Planilha Geográfica", csv, "conversao_espacial.csv", "text/csv")
