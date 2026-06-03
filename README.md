# Visor automatico de XML CFDI

Aplicacion local para subir archivos XML CFDI 4.0 o un ZIP con varios XML y verlos en una tabla legible para usuarios administrativos.

## Funcionalidades

- Carga de uno o varios `.xml`.
- Carga de un `.zip` con varios XML.
- Lectura de CFDI 4.0 con namespaces `cfdi`, `tfd` y complemento `aerolineas`.
- Extraccion de emisor, receptor, folio, fecha, UUID, subtotal, IVA, total, moneda, forma y metodo de pago.
- Tabla tipo Excel con busqueda, filtros por emisor, receptor y fecha.
- Vista de detalle con conceptos, impuestos, totales y datos de aerolinea si existen.
- Descarga de resumen CSV.
- Descarga PDF por factura y opcion de imprimir desde navegador.
- Manejo de archivos con error sin detener el procesamiento completo.
- Validacion de extensiones y limites de tamano para XML y ZIP.

## Requisitos

- Python 3.11 o superior.

## Instalacion

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si el alias `python` de Windows no funciona, use la ruta real de Python o el lanzador disponible en su equipo.

## Ejecutar localmente

```powershell
uvicorn app.main:app --reload
```

Abra:

```text
http://127.0.0.1:8000
```

## Pruebas

Las pruebas basicas usan `unittest`, por lo que no requieren instalar `pytest`:

```powershell
python -m unittest discover -s tests
```

## Datos de ejemplo

Incluye un XML CFDI de ejemplo en:

```text
data/examples/cfdi_aerolinea_ejemplo.xml
```

Tambien puede subir los XML o ZIP reales ubicados en la carpeta del proyecto.

## Notas de seguridad

- Solo se aceptan archivos `.xml` y `.zip`.
- No se extraen archivos ZIP al disco; se leen en memoria.
- Se rechazan XML con `DOCTYPE`.
- Se aplican limites de tamano por archivo y por ZIP.
- Los datos se guardan temporalmente en memoria. Al reiniciar el servidor, se pierden.

