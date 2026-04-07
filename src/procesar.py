import os
import requests
import xarray as xr
import numpy as np
import matplotlib.pyplot as plt
from dotenv import load_dotenv

load_dotenv()

USER = os.getenv("COPERNICUS_USER")
PASSWORD = os.getenv("COPERNICUS_PASSWORD")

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
    r = requests.post(url, data=data)
    r.raise_for_status()
    return r.json()["access_token"]

def buscar_productos(zona_bbox, fecha_inicio, fecha_fin, gas, top=10):
    lon_min, lat_min, lon_max, lat_max = zona_bbox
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
        "$top": top,
    }
    r = requests.get(url, params=params)
    r.raise_for_status()
    return r.json().get("value", [])




def descargar_archivo(product_id, nombre_archivo, token_func):
    os.makedirs("data", exist_ok=True)
    ruta = f"data/{nombre_archivo}"
    if os.path.exists(ruta):
        return ruta
    
    # Renovar token justo antes de cada descarga
    token = token_func()
    url = f"https://download.dataspace.copernicus.eu/odata/v1/Products({product_id})/$value"
    headers = {"Authorization": f"Bearer {token}"}
    
    print(f"   ⬇️  {nombre_archivo[:60]}...")
    with requests.get(url, headers=headers, stream=True) as r:
        r.raise_for_status()
        with open(ruta, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
    return ruta



def extraer_datos(ruta_nc, bbox, gas):
    lon_min, lat_min, lon_max, lat_max = bbox
    try:
        ds = xr.open_dataset(ruta_nc, group="PRODUCT")
        if gas == "SO2":
            var = ds["sulfurdioxide_total_vertical_column"]
            factor = 1e3
        else:
            var = ds["nitrogendioxide_tropospheric_column"]
            factor = 1e6

        lats = ds["latitude"].values[0]
        lons = ds["longitude"].values[0]
        valores = var.values[0] * factor
        qa = ds["qa_value"].values[0]

        # Filtrar calidad
        valores = np.where(qa > 0.5, valores, np.nan)

        # Filtrar bbox
        mask = (lats >= lat_min) & (lats <= lat_max) & \
               (lons >= lon_min) & (lons <= lon_max)

        return lons[mask], lats[mask], valores[mask]
    except Exception as e:
        print(f"   ⚠️  Error procesando archivo: {e}")
        return None, None, None

def graficar_acumulado(zona_nombre, bbox, gas, lista_lons, lista_lats, lista_vals):
    lon_min, lat_min, lon_max, lat_max = bbox

    # Unir todos los datos
    all_lons = np.concatenate(lista_lons)
    all_lats = np.concatenate(lista_lats)
    all_vals = np.concatenate(lista_vals)

    # Eliminar NaN y negativos
    mask = ~np.isnan(all_vals) & (all_vals >= 0)
    all_lons = all_lons[mask]
    all_lats = all_lats[mask]
    all_vals = all_vals[mask]

    if len(all_vals) == 0:
        print(f"   ⚠️  Sin datos válidos para {zona_nombre} — {gas}")
        return

    unidad = "mmol/m²" if gas == "SO2" else "µmol/m²"
    print(f"   Píxeles totales válidos : {len(all_vals)}")
    print(f"   Promedio {gas}           : {np.mean(all_vals):.4f} {unidad}")
    print(f"   Máximo  {gas}            : {np.max(all_vals):.4f} {unidad}")

    os.makedirs("outputs", exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 7))
    sc = ax.scatter(
        all_lons, all_lats,
        c=all_vals, cmap="YlOrRd", s=8,
        vmin=0, vmax=np.nanpercentile(all_vals, 95),
        alpha=0.7
    )
    plt.colorbar(sc, ax=ax, label=f"{gas} ({unidad})")
    ax.set_xlim(lon_min, lon_max)
    ax.set_ylim(lat_min, lat_max)
    ax.set_title(f"Sentinel-5P — {gas} sobre {zona_nombre.replace('_',' ')}\nJunio 2024 (acumulado 10 días)", fontsize=13)
    ax.set_xlabel("Longitud")
    ax.set_ylabel("Latitud")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    ruta = f"outputs/{zona_nombre}_{gas}_acumulado.png"
    plt.savefig(ruta, dpi=150)
    plt.close()
    print(f"   📈 Guardado: {ruta}")

# ── MAIN ──
if __name__ == "__main__":
    print("🔐 Obteniendo token...")
    token = get_token()
    print("✅ Conectado\n")

    for zona, bbox in ZONAS.items():
        for gas in ["SO2", "NO2"]:
            print(f"\n{'='*55}")
            print(f"📍 {zona} — {gas}")
            print(f"{'='*55}")

            productos = buscar_productos(bbox, "2024-06-01", "2024-06-30", gas, top=10)
            print(f"   Productos encontrados: {len(productos)}")

            lista_lons, lista_lats, lista_vals = [], [], []

            for p in productos:
                ruta = descargar_archivo(p["Id"], p["Name"], get_token)
                lons, lats, vals = extraer_datos(ruta, bbox, gas)
                if lons is not None and len(lons) > 0:
                    lista_lons.append(lons)
                    lista_lats.append(lats)
                    lista_vals.append(vals)

            if lista_lons:
                graficar_acumulado(zona, bbox, gas, lista_lons, lista_lats, lista_vals)
            else:
                print(f"   ❌ Sin datos suficientes")

    print("\n✅ Todo listo. Revisa outputs/")