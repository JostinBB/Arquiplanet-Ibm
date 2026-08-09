# Avisos de referencias externas

## OpenConstructionERP

- Repositorio consultado: <https://github.com/datadrivenconstruction/OpenConstructionERP>
- Rama revisada: `main`
- Commit de referencia: <https://github.com/datadrivenconstruction/OpenConstructionERP/tree/20de3d9346ca5a832f8d3b577419b870b1afbf66>
- Fecha de revisión: 2026-08-08
- Licencias publicadas por el proyecto en ese commit: [AGPL-3.0](https://github.com/datadrivenconstruction/OpenConstructionERP/blob/20de3d9346ca5a832f8d3b577419b870b1afbf66/LICENSE) y [licencia comercial](https://github.com/datadrivenconstruction/OpenConstructionERP/blob/20de3d9346ca5a832f8d3b577419b870b1afbf66/COMMERCIAL-LICENSE.md).

OpenConstructionERP se consultó como referencia funcional para entender flujos habituales de planificación y control de construcción. La implementación de Arquiplanet Costos incluida en este repositorio es propia: conserva su modelo normalizado, contratos de API, cálculos exactos y experiencia adaptada a Cuenca y Azuay.

Este aviso no incorpora ni sustituye la licencia de OpenConstructionERP. Si una entrega futura reutiliza código literal o un recurso de ese proyecto, deberá identificar el archivo, la versión y las condiciones aplicables antes de distribuirlo.

## Catálogo territorial oficial de Ecuador

- Fuente de códigos y parroquias urbanas: INEC, *Clasificador Geográfico Estadístico 2026*, actualizado al 31 de diciembre de 2025: <https://aplicaciones2.ecuadorencifras.gob.ec/SIN/descargas/cge2026.pdf>.
- SHA-256 del PDF consultado: `d77a2216ad976d84dfa1a9ce0d42abbaea47f9d11ef3897f40eea05b80f3dfe5`.
- Fuente de provincias, cantones, cabeceras cantonales y parroquias rurales: Ministerio de Gobierno, Dirección de Límites Territoriales Internos, *Organización Territorial del Estado 2026*: <https://www.datosabiertos.gob.ec/dataset/4e522a7d-62ba-4e56-b17b-42475fd3c445/resource/05039e91-4787-4f41-9f0a-8c21468ae3fc>.
- SHA-256 del XLSX consultado: `4be891339beb3cc0c0727420485016cd4d1b93369a4ce9c305534404c7bed836`.
- Fecha de descarga y transformación: 2026-08-09.
- Licencia informada por el portal Datos Abiertos Ecuador: Creative Commons Attribution.

`backend/app/locations/data/dpa_2026.csv` es una transformación propia, local y verificable: conserva los códigos como texto, normaliza mayúsculas para presentación, incorpora las parroquias urbanas activas del INEC y excluye las jurisdicciones históricas marcadas con asterisco. Contiene 25 provincias o zonas oficiales, 223 cantones o zonas cantonales y 1.318 parroquias/cabeceras. Su SHA-256 es `866a5e984cae01c2c2ba2ebd7aa9dc1548821a8e4056b137b13c49922808e570`.

La atribución no implica respaldo del INEC, del Ministerio de Gobierno ni del Gobierno del Ecuador a Arquiplanet Costos.
