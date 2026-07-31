import io
import re
import unicodedata
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(
    page_title="Dashboard de Tickets",
    page_icon="🎫",
    layout="wide",
    initial_sidebar_state="expanded",
)


# -----------------------------
# Configuración visual
# -----------------------------
st.markdown(
    """
    <style>
        .block-container {padding-top: 1.2rem; padding-bottom: 2rem;}
        [data-testid="stMetricValue"] {font-size: 1.65rem;}
        [data-testid="stMetricLabel"] {font-weight: 600;}
        .small-note {font-size: 0.88rem; color: #666;}
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------
# Alias de columnas
# -----------------------------
COLUMN_ALIASES: Dict[str, List[str]] = {
    "ticket": [
        "n ticket", "n° ticket", "no ticket", "numero ticket", "número ticket",
        "ticket", "id ticket", "ticket id", "identificador ticket"
    ],
    "tipo": [
        "incidencia requerimiento", "incidencia/requerimiento",
        "tipo solicitud", "clasificacion", "clasificación", "categoria solicitud",
        "categoría solicitud"
    ],
    "correo": [
        "correo electronico", "correo electrónico", "email", "e-mail", "correo"
    ],
    "usuario": [
        "usuario", "nombre usuario", "solicitante", "nombre solicitante", "nombre"
    ],
    "modalidad": [
        "modalidad", "tipo modalidad"
    ],
    "descripcion": [
        "descripcion", "descripción", "detalle", "detalle solicitud",
        "detalle del problema", "problema", "requerimiento"
    ],
    "area": [
        "carrera departamento", "carrera / departamento", "carrera/departamento",
        "departamento", "carrera", "area", "área", "unidad"
    ],
    "linea": [
        "linea de contacto", "línea de contacto", "canal", "canal contacto",
        "medio contacto", "fuente"
    ],
    "fecha": [
        "hora de inicio", "hora inicio", "fecha registro", "fecha de registro",
        "timestamp", "fecha", "fecha solicitud", "fecha envio", "fecha de envío",
        "hora de finalizacion", "hora de finalización", "fecha creacion", "fecha creación"
    ],
}


def normalize_text(value: object) -> str:
    """Normaliza texto para comparar cabeceras sin tildes ni caracteres especiales."""
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_columns(columns: Iterable[str]) -> Dict[str, Optional[str]]:
    """Detecta columnas del archivo comparando contra alias conocidos."""
    normalized = {col: normalize_text(col) for col in columns}
    detected: Dict[str, Optional[str]] = {}

    for semantic_name, aliases in COLUMN_ALIASES.items():
        alias_norm = [normalize_text(a) for a in aliases]
        exact_match = next(
            (col for col, norm in normalized.items() if norm in alias_norm),
            None,
        )
        if exact_match:
            detected[semantic_name] = exact_match
            continue

        partial_match = next(
            (
                col
                for col, norm in normalized.items()
                if any(alias in norm or norm in alias for alias in alias_norm if len(alias) >= 5)
            ),
            None,
        )
        detected[semantic_name] = partial_match

    return detected


@st.cache_data(show_spinner=False)
def read_uploaded_file(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Lee archivos CSV o Excel subidos por el usuario."""
    extension = filename.lower().rsplit(".", 1)[-1]
    buffer = io.BytesIO(file_bytes)

    if extension == "csv":
        # Intenta varias codificaciones y separadores frecuentes.
        last_error = None
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                buffer.seek(0)
                return pd.read_csv(buffer, sep=None, engine="python", encoding=encoding)
            except Exception as exc:  # pragma: no cover - fallback intencional
                last_error = exc
        raise ValueError(f"No fue posible leer el CSV: {last_error}")

    if extension in {"xlsx", "xlsm", "xls"}:
        return pd.read_excel(buffer, engine="openpyxl")

    raise ValueError("Formato no compatible. Utilice CSV, XLSX, XLSM o XLS.")


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Limpia cabeceras, filas vacías y valores de texto."""
    cleaned = df.copy()
    cleaned.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in cleaned.columns]
    cleaned = cleaned.dropna(how="all").reset_index(drop=True)

    for col in cleaned.select_dtypes(include="object").columns:
        cleaned[col] = cleaned[col].astype("string").str.strip()
        cleaned[col] = cleaned[col].replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})

    return cleaned


def mask_email(value: object) -> str:
    if pd.isna(value):
        return ""
    value = str(value)
    if "@" not in value:
        return "***"
    local, domain = value.split("@", 1)
    local_masked = (local[:1] + "***") if local else "***"
    return f"{local_masked}@{domain}"


def mask_name(value: object) -> str:
    if pd.isna(value):
        return ""
    parts = str(value).split()
    return " ".join((p[:1] + "***") if p else "" for p in parts)


def dataframe_to_excel(df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Tickets filtrados")
    output.seek(0)
    return output.getvalue()


def classify_incident_requirement(series: pd.Series) -> Tuple[int, int, float, float]:
    normalized = series.fillna("").astype(str).map(normalize_text)
    incidents = normalized.str.contains("incid", na=False).sum()
    requirements = normalized.str.contains("requer", na=False).sum()
    total_classified = incidents + requirements
    if total_classified == 0:
        return incidents, requirements, 0.0, 0.0
    return (
        incidents,
        requirements,
        incidents / total_classified * 100,
        requirements / total_classified * 100,
    )


def safe_mode(series: pd.Series) -> str:
    values = series.dropna().astype(str)
    if values.empty:
        return "Sin datos"
    counts = values.value_counts()
    return f"{counts.index[0]} ({counts.iloc[0]})"


def filter_multiselect(df: pd.DataFrame, column: Optional[str], selected: List[str]) -> pd.DataFrame:
    if not column or not selected:
        return df
    return df[df[column].astype(str).isin(selected)]


def render_empty_state(message: str = "No existen datos para los filtros seleccionados.") -> None:
    st.info(message, icon="ℹ️")


# -----------------------------
# Encabezado y carga
# -----------------------------
st.title("🎫 Dashboard de atención de tickets")
st.caption(
    "Centraliza solicitudes de Microsoft Forms, analiza tendencias y filtra la información en tiempo real."
)

with st.sidebar:
    st.header("Carga y filtros")
    uploaded_file = st.file_uploader(
        "Subir archivo de Microsoft Forms",
        type=["csv", "xlsx", "xlsm", "xls"],
        help="Puede cargar directamente el archivo CSV o Excel descargado desde Microsoft Forms.",
    )

if uploaded_file is None:
    st.info(
        "Suba un archivo CSV o Excel para iniciar el análisis. La aplicación detectará automáticamente las columnas principales.",
        icon="📂",
    )
    st.stop()

try:
    raw_df = read_uploaded_file(uploaded_file.getvalue(), uploaded_file.name)
    df = clean_dataframe(raw_df)
except Exception as exc:
    st.error(f"No se pudo procesar el archivo: {exc}")
    st.stop()

if df.empty:
    st.warning("El archivo no contiene registros utilizables.")
    st.stop()

columns_map = detect_columns(df.columns)

with st.sidebar:
    st.subheader("Mapeo de columnas")
    st.caption("Revise el mapeo automático y corríjalo cuando sea necesario.")

    available_columns = ["— No disponible —"] + list(df.columns)

    for key, label in [
        ("fecha", "Fecha"),
        ("ticket", "N.° ticket"),
        ("tipo", "Incidencia/Requerimiento"),
        ("usuario", "Usuario"),
        ("correo", "Correo electrónico"),
        ("modalidad", "Modalidad"),
        ("descripcion", "Descripción"),
        ("area", "Carrera / Departamento"),
        ("linea", "Línea de contacto"),
    ]:
        detected = columns_map.get(key)
        default_index = available_columns.index(detected) if detected in available_columns else 0
        selected = st.selectbox(label, available_columns, index=default_index, key=f"map_{key}")
        columns_map[key] = None if selected == "— No disponible —" else selected

if not columns_map["fecha"]:
    st.error("Debe seleccionar una columna de fecha para utilizar el dashboard.")
    st.stop()

# Conversión robusta de fecha.
date_col = columns_map["fecha"]
df["__fecha__"] = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
invalid_dates = int(df["__fecha__"].isna().sum())
df = df[df["__fecha__"].notna()].copy()

if df.empty:
    st.error("No se encontraron fechas válidas en la columna seleccionada.")
    st.stop()

# Variables temporales auxiliares.
df["__anio__"] = df["__fecha__"].dt.year.astype(int)
df["__mes_num__"] = df["__fecha__"].dt.month.astype(int)
df["__mes__"] = df["__fecha__"].dt.strftime("%Y-%m")
df["__semana__"] = df["__fecha__"].dt.isocalendar().week.astype(int)
df["__anio_semana__"] = (
    df["__fecha__"].dt.isocalendar().year.astype(str)
    + "-S"
    + df["__semana__"].astype(str).str.zfill(2)
)

with st.sidebar:
    if invalid_dates:
        st.warning(f"Se excluyeron {invalid_dates} filas con fechas inválidas o vacías.")

    min_date = df["__fecha__"].min().date()
    max_date = df["__fecha__"].max().date()

    date_range = st.date_input(
        "Rango de fechas",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )

    years = sorted(df["__anio__"].unique().tolist())
    selected_years = st.multiselect("Año", years, default=years)

    months = sorted(df["__mes__"].unique().tolist())
    selected_months = st.multiselect("Mes", months, default=months)

    weeks = sorted(df["__semana__"].unique().tolist())
    selected_weeks = st.multiselect("Semana del año", weeks, default=weeks)

    dynamic_filters = {}
    for key, label in [
        ("modalidad", "Modalidad"),
        ("area", "Carrera / Departamento"),
        ("tipo", "Incidencia/Requerimiento"),
        ("linea", "Línea de contacto"),
    ]:
        col = columns_map.get(key)
        if col:
            values = sorted(df[col].dropna().astype(str).unique().tolist())
            dynamic_filters[key] = st.multiselect(label, values, default=values)

    anonymize = st.toggle("Anonimizar usuario y correo", value=False)

# -----------------------------
# Aplicación de filtros
# -----------------------------
filtered = df.copy()

if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date = end_date = date_range

filtered = filtered[
    (filtered["__fecha__"].dt.date >= start_date)
    & (filtered["__fecha__"].dt.date <= end_date)
]

if selected_years:
    filtered = filtered[filtered["__anio__"].isin(selected_years)]
if selected_months:
    filtered = filtered[filtered["__mes__"].isin(selected_months)]
if selected_weeks:
    filtered = filtered[filtered["__semana__"].isin(selected_weeks)]

for key, selected in dynamic_filters.items():
    filtered = filter_multiselect(filtered, columns_map.get(key), selected)

# -----------------------------
# KPIs
# -----------------------------
if filtered.empty:
    render_empty_state()
    st.stop()

st.subheader("Resumen ejecutivo")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total de tickets", f"{len(filtered):,}")

if columns_map["tipo"]:
    inc_count, req_count, inc_pct, req_pct = classify_incident_requirement(filtered[columns_map["tipo"]])
    col2.metric(
        "Incidencias vs. requerimientos",
        f"{inc_pct:.1f}% / {req_pct:.1f}%",
        help=f"Incidencias: {inc_count} | Requerimientos: {req_count}",
    )
else:
    col2.metric("Incidencias vs. requerimientos", "Sin columna")

col3.metric(
    "Área con mayor volumen",
    safe_mode(filtered[columns_map["area"]]) if columns_map["area"] else "Sin columna",
)
col4.metric(
    "Línea de contacto principal",
    safe_mode(filtered[columns_map["linea"]]) if columns_map["linea"] else "Sin columna",
)

# -----------------------------
# Pestañas
# -----------------------------
tab_overview, tab_patterns, tab_data = st.tabs(
    ["📈 Evolución", "🔎 Patrones", "📋 Detalle y exportación"]
)

with tab_overview:
    left, right = st.columns([2, 1])

    with left:
        st.markdown("#### Evolución temporal")
        granularity = st.radio(
            "Agrupación",
            ["Semanal", "Mensual"],
            horizontal=True,
            label_visibility="collapsed",
        )

        if granularity == "Semanal":
            timeline = (
                filtered.groupby("__anio_semana__", as_index=False)
                .size()
                .rename(columns={"size": "Tickets", "__anio_semana__": "Período"})
            )
        else:
            timeline = (
                filtered.groupby("__mes__", as_index=False)
                .size()
                .rename(columns={"size": "Tickets", "__mes__": "Período"})
            )

        fig_timeline = px.line(
            timeline,
            x="Período",
            y="Tickets",
            markers=True,
            title=f"Tickets por período ({granularity.lower()})",
        )
        fig_timeline.update_layout(hovermode="x unified", margin=dict(l=10, r=10, t=55, b=10))
        st.plotly_chart(fig_timeline, use_container_width=True)

    with right:
        st.markdown("#### Distribución por modalidad")
        if columns_map["modalidad"]:
            modality = (
                filtered[columns_map["modalidad"]]
                .fillna("Sin dato")
                .astype(str)
                .value_counts()
                .reset_index()
            )
            modality.columns = ["Modalidad", "Tickets"]
            fig_modality = px.pie(
                modality,
                names="Modalidad",
                values="Tickets",
                hole=0.55,
            )
            fig_modality.update_layout(margin=dict(l=10, r=10, t=15, b=10), legend_title_text="")
            st.plotly_chart(fig_modality, use_container_width=True)
        else:
            render_empty_state("No se ha configurado una columna de modalidad.")

    st.markdown("#### Tickets por Carrera / Departamento")
    if columns_map["area"]:
        area_counts = (
            filtered[columns_map["area"]]
            .fillna("Sin dato")
            .astype(str)
            .value_counts()
            .head(20)
            .sort_values()
            .reset_index()
        )
        area_counts.columns = ["Carrera / Departamento", "Tickets"]
        fig_area = px.bar(
            area_counts,
            x="Tickets",
            y="Carrera / Departamento",
            orientation="h",
            text="Tickets",
        )
        fig_area.update_layout(margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_area, use_container_width=True)
    else:
        render_empty_state("No se ha configurado una columna de Carrera / Departamento.")

with tab_patterns:
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown("#### Incidencias y requerimientos")
        if columns_map["tipo"]:
            type_counts = (
                filtered[columns_map["tipo"]]
                .fillna("Sin dato")
                .astype(str)
                .value_counts()
                .reset_index()
            )
            type_counts.columns = ["Tipo", "Tickets"]
            fig_type = px.pie(type_counts, names="Tipo", values="Tickets", hole=0.55)
            fig_type.update_layout(margin=dict(l=10, r=10, t=15, b=10), legend_title_text="")
            st.plotly_chart(fig_type, use_container_width=True)
        else:
            render_empty_state("No se ha configurado una columna de tipo de solicitud.")

    with col_b:
        st.markdown("#### Línea de contacto")
        if columns_map["linea"]:
            line_counts = (
                filtered[columns_map["linea"]]
                .fillna("Sin dato")
                .astype(str)
                .value_counts()
                .sort_values()
                .reset_index()
            )
            line_counts.columns = ["Línea de contacto", "Tickets"]
            fig_line = px.bar(
                line_counts,
                x="Tickets",
                y="Línea de contacto",
                orientation="h",
                text="Tickets",
            )
            fig_line.update_layout(margin=dict(l=10, r=10, t=15, b=10))
            st.plotly_chart(fig_line, use_container_width=True)
        else:
            render_empty_state("No se ha configurado una columna de línea de contacto.")

    st.markdown("#### Cruce de patrones")
    if columns_map["area"] and columns_map["tipo"]:
        cross = (
            filtered.groupby([columns_map["area"], columns_map["tipo"]], dropna=False)
            .size()
            .reset_index(name="Tickets")
        )
        cross[columns_map["area"]] = cross[columns_map["area"]].fillna("Sin dato")
        cross[columns_map["tipo"]] = cross[columns_map["tipo"]].fillna("Sin dato")
        top_areas = (
            cross.groupby(columns_map["area"])["Tickets"]
            .sum()
            .nlargest(15)
            .index
        )
        cross = cross[cross[columns_map["area"]].isin(top_areas)]
        fig_cross = px.bar(
            cross,
            x=columns_map["area"],
            y="Tickets",
            color=columns_map["tipo"],
            barmode="stack",
        )
        fig_cross.update_layout(
            xaxis_title="Carrera / Departamento",
            legend_title_text="Tipo de solicitud",
            margin=dict(l=10, r=10, t=20, b=10),
        )
        st.plotly_chart(fig_cross, use_container_width=True)
    else:
        render_empty_state("Se requieren las columnas de área y tipo de solicitud para este análisis.")

with tab_data:
    st.markdown("#### Buscador y tabla de tickets")
    query = st.text_input(
        "Buscar",
        placeholder="N.° ticket, usuario o palabra clave en la descripción",
    )

    display_df = filtered.copy()
    searchable_columns = [
        columns_map.get("ticket"),
        columns_map.get("usuario"),
        columns_map.get("descripcion"),
    ]
    searchable_columns = [c for c in searchable_columns if c]

    if query.strip() and searchable_columns:
        mask = pd.Series(False, index=display_df.index)
        for col in searchable_columns:
            mask = mask | display_df[col].fillna("").astype(str).str.contains(
                query.strip(), case=False, regex=False
            )
        display_df = display_df[mask]

    export_df = display_df.drop(
        columns=[c for c in display_df.columns if c.startswith("__")], errors="ignore"
    ).copy()

    if anonymize:
        if columns_map["correo"] and columns_map["correo"] in export_df.columns:
            export_df[columns_map["correo"]] = export_df[columns_map["correo"]].map(mask_email)
        if columns_map["usuario"] and columns_map["usuario"] in export_df.columns:
            export_df[columns_map["usuario"]] = export_df[columns_map["usuario"]].map(mask_name)

    if export_df.empty:
        render_empty_state("No existen registros que coincidan con la búsqueda.")
    else:
        st.dataframe(export_df, use_container_width=True, hide_index=True, height=460)

        csv_bytes = export_df.to_csv(index=False).encode("utf-8-sig")
        excel_bytes = dataframe_to_excel(export_df)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")

        b1, b2 = st.columns(2)
        b1.download_button(
            "⬇️ Descargar CSV filtrado",
            data=csv_bytes,
            file_name=f"tickets_filtrados_{timestamp}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        b2.download_button(
            "⬇️ Descargar Excel filtrado",
            data=excel_bytes,
            file_name=f"tickets_filtrados_{timestamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

st.markdown(
    '<p class="small-note">Los datos se procesan durante la sesión activa de Streamlit. Para información sensible, aplique controles de acceso y evite publicar archivos personales en repositorios públicos.</p>',
    unsafe_allow_html=True,
)
