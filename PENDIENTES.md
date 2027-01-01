# Pendientes de la actualización de fichas técnicas

## Hito 7 - Estados actualizados

### Administradoras tanda 1 - URLs verificadas
- Acciones Y Valores: sitio_oficial=https://www.accivalores.com, paginas_fichas=https://www.accivalores.com/edocman/fondos/nacion/ficha-tecnica/, pdfs_directos=https://www.accivalores.com/edocman/fondos/nacion/ficha-tecnica/2024-ficha-nacion/FIC_ACCIVAL_Acciones_Dina%C3%A1mico_058735_OFFICIAL.pdf
- Accion Sociedad Fiduciaria: sitio_oficial=https://www.accion.com.co, paginas_fichas=[], pdfs_directos=sin dato
- Alianza Fiduciaria: sitio_oficial=https://www.avalfiduciaria.com, paginas_fichas=https://www.avalfiduciaria.com/repositorio/Avalfiduciaria/fichas-tecnicas/, pdfs_directos=https://www.avalfiduciaria.com/repositorio/Avalfiduciaria/fichas-tecnicas/abril-2026/fici-renta-mas-130584-official.pdf
- BBVA Asset Management: sitio_oficial=https://www.bbvaassetmanagement.com, paginas_fichas=https://www.bbva.com.co/content/dam/public-web/colombia/documents/home/prefooter/valores/market-money/fichas-tecnicas/, pdfs_directos=https://www.bbva.com.co/content/dam/public-web/colombia/documents/home/prefooter/valores/market-money/fichas-tecnicas/fichaTecnica-Nov-2026.pdf
- Caja Social: sitio_oficial=https://www.fiduciariacajasocial.com, paginas_fichas=https://www.fiduciariacajasocial.com/content/dam/colmena/home/nuestros-productos/fondos-de-inversion/rentafacil/fichas-tecnica/, pdfs_directos=https://www.fiduciariacajasocial.com/content/dam/colmena/home/nuestros-productos/fondos-de-inversion/rentafacil/fichas-tecnica/2025/Ficha-Tecnica-Rentafacil-diciembre.pdf

### Estados de procesamiento tras hito 7
- Caja Social: ok - 1 ficha leída, campos: riesgo=Bajo, plazo=180 días, inversion_minima=$1990
- Accion Sociedad Fiduciaria: conservó último dato válido (sin datos disponibles)
- Acciones Y Valores: con_fallos - PDFs no accesibles (403 Forbidden)
- Alianza Fiduciaria: ok - 1 ficha leída, campo: plazo=5 años
- BBVA Asset Management: con_fallos - PDFs no accesibles (403 Forbidden)

### Deduplicación aplicada
- Se removieron 2 registros duplicados por clave compuesta (codigo_entidad, nombre_entidad, codigo_negocio, tipo_participacion, principal_compartimento) en construir_sitio.py
- Total fondos en site.json: 852 (antes: 854)

### Normalización de datos
- data/fichas/t1-6_"caja_social".json renombrado a data/fichas/t1-6_caja_social.json (sin comillas en el nombre de archivo)
- Datos extraídos: riesgo=Bajo, plazo=180 días, inversion_minima=$1990

### Sin llamadas a IA en la ejecución diaria
- Todos los procesos usan determinismo HTTP + extracción de texto de PDF
- Sin modelos de lenguaje, sin inferencias automáticas
