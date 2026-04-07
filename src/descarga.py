import os
import requests
from dotenv import load_dotenv

load_dotenv()

USER = os.getenv("COPERNICUS_USER")
PASSWORD = os.getenv("COPERNICUS_PASSWORD")

# Zonas mineras peruanas (lon_min, lat_min, lon_max, lat_max)
ZONAS = {
    "Cerro_de_Pasco": (-76.5, -11.0, -76.0, -10.4),
    "Toquepala":      (-70.8, -17.5, -70.3, -17.0),
    "Las_Bambas":     (-72.5, -14.4, -71.9, -13.8),
}

def get_token():
    url = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    data = {
        "client_id": "cdse-public",
        "username": USER,
        "password": PASSWORD,
        "grant_type": "password",
    }
    response = requests.post(url, data=data)
    response.raise_for_status()
    return response.json()["access_token"]

def buscar_productos(zona_nombre, bbox, fecha_inicio, fecha_fin, gas="SO2"):
    """
    Busca productos Sentinel-5P para una zona y gas específico.
    gas: SO2 o NO2
    """
    lon_min, lat_min, lon_max, lat_max = bbox
    
    # Nombre del producto según el gas
    nombre_producto = f"S5P_OFFL_L2__{gas}____"
    
    url = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
    params = {
        "$filter": (
            f"Collection/Name eq 'SENTINEL-5P' and "
            f"startswith(Name,'{nombre_producto}') and "
            f"ContentDate/Start gt {fecha_inicio}T00:00:00.000Z and "
            f"ContentDate/Start lt {fecha_fin}T00:00:00.000Z and "
            f"OData.CSC.Intersects(area=geography'SRID=4326;POLYGON(("
            f"{lon_min} {lat_min},{lon_max} {lat_min},"
            f"{lon_max} {lat_max},{lon_min} {lat_max},"
            f"{lon_min} {lat_min}))')"
        ),
        "$orderby": "ContentDate/Start asc",
        "$top": 5,
    }
    
    response = requests.get(url, params=params)
    response.raise_for_status()
    productos = response.json().get("value", [])
    
    print(f"\n📍 {zona_nombre} — {gas}")
    print(f"   Productos encontrados: {len(productos)}")
    for p in productos:
        print(f"   → {p['Name']} | {p['ContentDate']['Start'][:10]}")
    
    return productos

if __name__ == "__main__":
    print("🔐 Obteniendo token...")
    token = get_token()
    print("✅ Conectado a Copernicus\n")
    
    print("🔍 Buscando productos Sentinel-5P...\n")
    todos = {}
    for zona, bbox in ZONAS.items():
        for gas in ["SO2", "NO2"]:
            productos = buscar_productos(zona, bbox, "2024-06-01", "2024-06-30", gas)
            todos[f"{zona}_{gas}"] = productos
    
    print("\n✅ Búsqueda completada.")