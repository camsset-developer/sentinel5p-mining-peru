import os
import numpy as np
import folium
from folium.plugins import HeatMap
import xarray as xr
from dotenv import load_dotenv

load_dotenv()

ZONAS = {
    "Cerro_de_Pasco": (-76.5, -11.0, -76.0, -10.4),
    "Toquepala":      (-70.8, -17.5, -70.3, -17.0),
    "Las_Bambas":     (-72.5, -14.4, -71.9, -13.8),
}

# Colores por zona para los marcadores
COLORES = {
    "Cerro_de_Pasco": "blue",
    "Toquepala":      "red",
    "Las_Bambas":     "green",
}

# Centros aproximados de cada zona
CENTROS = {
    "Cerro_de_Pasco": (-10.7, -76.25),
    "Toquepala":      (-17.25, -70.55),
    "Las_Bambas":     (-14.1,  -72.2),
}

def extraer_datos_mapa(ruta_nc, bbox, gas):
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

        valores = np.where(qa > 0.5, valores, np.nan)
        mask = (lats >= lat_min) & (lats <= lat_max) & \
               (lons >= lon_min) & (lons <= lon_max)

        return lons[mask], lats[mask], valores[mask]
    except:
        return None, None, None

def construir_mapa():
    # Mapa centrado en Perú
    m = folium.Map(
        location=[-12.0, -74.0],
        zoom_start=6,
        tiles="CartoDB dark_matter"
    )

    # Título
    titulo = """
    <div style="position: fixed; top: 10px; left: 50%; transform: translateX(-50%);
                z-index: 1000; background: rgba(0,0,0,0.7); color: white;
                padding: 10px 20px; border-radius: 8px; font-family: Arial;
                font-size: 14px; text-align: center;">
        <b>🛰️ Sentinel-5P — SO₂ y NO₂ sobre zonas mineras del Perú</b><br>
        <span style="font-size:11px">Junio 2024 · Datos ESA Copernicus · Elaborado por Camila Saenz</span>
    </div>
    """
    m.get_root().html.add_child(folium.Element(titulo))

    # Grupos de capas para cada gas
    grupo_so2 = folium.FeatureGroup(name="🟠 SO₂ (dióxido de azufre)", show=True)
    grupo_no2 = folium.FeatureGroup(name="🔵 NO₂ (dióxido de nitrógeno)", show=False)

    for zona, bbox in ZONAS.items():
        lon_min, lat_min, lon_max, lat_max = bbox
        zona_label = zona.replace("_", " ")

        for gas in ["SO2", "NO2"]:
            # Recopilar todos los archivos de esta zona+gas
            archivos = [
                f for f in os.listdir("data")
                if f"L2__{gas}____" in f and f.endswith(".nc")
            ]

            all_lats, all_lons, all_vals = [], [], []

            for archivo in archivos:
                ruta = f"data/{archivo}"
                lons, lats, vals = extraer_datos_mapa(ruta, bbox, gas)
                if lons is not None and len(lons) > 0:
                    mask_valid = ~np.isnan(vals) & (vals >= 0)
                    if mask_valid.sum() > 0:
                        all_lats.extend(lats[mask_valid].tolist())
                        all_lons.extend(lons[mask_valid].tolist())
                        all_vals.extend(vals[mask_valid].tolist())

            if not all_vals:
                continue

            all_vals = np.array(all_vals)
            p95 = np.percentile(all_vals, 95)
            unidad = "mmol/m²" if gas == "SO2" else "µmol/m²"

            # HeatMap
            heat_data = [
                [lat, lon, min(val / p95, 1.0)]
                for lat, lon, val in zip(all_lats, all_lons, all_vals)
            ]

            heatmap = HeatMap(
                heat_data,
                min_opacity=0.3,
                radius=18,
                blur=12,
                gradient={
                    "0.2": "blue" if gas == "NO2" else "yellow",
                    "0.5": "cyan" if gas == "NO2" else "orange",
                    "0.8": "lime" if gas == "NO2" else "red",
                    "1.0": "white"
                },
                name=f"{gas} {zona_label}"
            )

            if gas == "SO2":
                grupo_so2.add_child(heatmap)
            else:
                grupo_no2.add_child(heatmap)

        # Marcador con estadísticas por zona
        promedio_so2 = np.mean([
            v for f in os.listdir("data")
            if "L2__SO2____" in f
            for lons, lats, vals in [extraer_datos_mapa(f"data/{f}", bbox, "SO2")]
            if lons is not None
            for v in vals[~np.isnan(vals) & (vals >= 0)]
        ]) if any("L2__SO2____" in f for f in os.listdir("data")) else 0

        popup_html = f"""
        <div style="font-family: Arial; min-width: 200px;">
            <h4 style="margin:0; color:#333;">📍 {zona_label}</h4>
            <hr style="margin: 5px 0;">
            <b>SO₂:</b> ver capa naranja<br>
            <b>NO₂:</b> ver capa azul<br>
            <hr style="margin: 5px 0;">
            <small>Fuente: ESA Sentinel-5P TROPOMI<br>
            Período: Junio 2024 (10 días acumulados)</small>
        </div>
        """

        folium.Marker(
            location=CENTROS[zona],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=zona_label,
            icon=folium.Icon(color=COLORES[zona], icon="industry", prefix="fa")
        ).add_to(m)

        # Rectángulo del bbox
        folium.Rectangle(
            bounds=[[lat_min, lon_min], [lat_max, lon_max]],
            color=COLORES[zona],
            weight=2,
            fill=False,
            tooltip=zona_label
        ).add_to(m)

    # Agregar grupos al mapa
    grupo_so2.add_to(m)
    grupo_no2.add_to(m)

    # Control de capas
    folium.LayerControl(collapsed=False).add_to(m)

    # Guardar
    os.makedirs("outputs", exist_ok=True)
    ruta_html = "outputs/mapa_interactivo.html"
    m.save(ruta_html)
    print(f"✅ Mapa guardado: {ruta_html}")
    print(f"   Ábrelo en tu navegador para verlo interactivo.")

if __name__ == "__main__":
    construir_mapa()