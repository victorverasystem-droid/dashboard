# Dashboard de atención de tickets

Aplicación en Streamlit para analizar archivos Excel o CSV descargados desde Microsoft Forms.

## Archivos

- `app.py`: aplicación principal.
- `requirements.txt`: dependencias de Python.

## Ejecución local

1. Instale Python 3.10 o superior.
2. Abra una terminal en esta carpeta.
3. Cree un entorno virtual:

```bash
python -m venv .venv
```

4. Active el entorno virtual:

**Windows**

```bash
.venv\Scripts\activate
```

**macOS/Linux**

```bash
source .venv/bin/activate
```

5. Instale las dependencias:

```bash
pip install -r requirements.txt
```

6. Ejecute la aplicación:

```bash
streamlit run app.py
```

7. Abra la dirección que aparezca en la terminal, normalmente `http://localhost:8501`.

## Despliegue en Streamlit Community Cloud

1. Cree un repositorio en GitHub.
2. Suba `app.py` y `requirements.txt` a la raíz del repositorio.
3. Ingrese a Streamlit Community Cloud.
4. Seleccione **Create app**.
5. Elija el repositorio, la rama y `app.py` como archivo principal.
6. Despliegue la aplicación.

## Uso

1. Descargue las respuestas de Microsoft Forms como Excel o CSV.
2. Suba el archivo desde el panel lateral.
3. Revise el mapeo automático de columnas.
4. Aplique filtros de fecha, año, mes, semana, modalidad, área, tipo y línea de contacto.
5. Explore los KPIs, gráficos y patrones.
6. Exporte los resultados filtrados en CSV o Excel.

## Seguridad

- Active la anonimización antes de visualizar o exportar información personal.
- No almacene archivos con datos sensibles en repositorios públicos.
- Para uso institucional, despliegue la aplicación detrás de autenticación o en infraestructura privada.
- La versión incluida utiliza carga manual. Una integración con SharePoint o Microsoft Graph requiere autenticación de Azure y gestión segura de secretos.
