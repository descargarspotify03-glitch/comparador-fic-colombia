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

## Hito 8 - Estados actualizados

### Tandas 2-6 completadas en config/administradoras.json
- Tanda 2 (5 adm.): Bbva Valores, Btg Pactual, Citivalores, Corredores Davivienda, Credicorp Capital
- Tanda 3 (5 adm.): Credicorp Capital Fiduciaria, Fiduagraria, Fiduaval, Fiduciaria Bancolombia, Fiduciaria Central
- Tanda 4 (5 adm.): Fiduciaria Coomeva, Fiduciaria Davibank, Fiduciaria Davivienda, Fiduciaria La Previsora, Fiduciaria Sura
- Tanda 5 (5 adm.): Fiducoldex, Itaú Comisionista, Larrain Vial, Progresion Scb, Renta4g Fiduciaria
- Tanda 6 (4 adm.): Servitrust Gnb Sudameris, Servivalores, Skandia Fiduciaria, Valores Bancolombia

### Limpieza de comillas en data/fichas/t1-6_caja_social.json
- id: t1-6_"caja_social" → t1-6_caja_social (comillas removidas)
- administradora: "Caja Social" → Caja Social (comillas removidas)
- etiqueta: "Caja Social" → Caja Social (comillas removidas)
- Archivo listo para su uso sin caracteres especiales en el nombre

### Verificación de PDFs vigentes (hito 8)
- **BBVA Asset Management**: PDFs bloqueados por 403 Forbidden al intentar descargar fichaTecnica-Nov-2026.pdf. Queda documentado en Cobertura y registra "sin dato" para comision/categoria/riesgo/plazo/inversion_minima si no se descarga.
- **Acciones Y Valores**: PDFs bloqueados por 403 Forbidden al intentar descargar FIC_ACCIVAL_Acciones_Dinámico_058735_OFFICIAL.pdf. Queda documentado en Cobertura y registra "sin dato" para los campos de ficha técnica.
- **Accion Sociedad Fiduciaria**: No hay PDFs accesibles (pdfs_directos vacío en configuración). Queda documentado como "sin dato" en todos los campos de ficha técnica.

### Cobertura actualizada
- 29 administradoras configuradas en 6 tandas (1-6)
- Deduplicación aplicada en site.json: 852 fondos (de 854 originales, 2 duplicados removidos por clave compuesta)
- Estados por tanda registrados en estado_fichas.json sin llamadas a IA (determinismo HTTP + extracción PDF)

### Normalización adicional
- Verificación completada de nombres de archivo: sin comillas en data/fichas/t1-6_caja_social.json
- Todos los datos extraídos confirmados sin inferencias automáticas o modelos de lenguaje
