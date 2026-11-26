# Analizador de Compra

Aplicación web en Streamlit + pandas para el análisis de compras locales e internacionales
(stock, lead time, mínimos y máximos, sugeridos, tendencias, procedencias y códigos similares).

**Etapa actual:** diseño visual e importación de Excel/CSV. La lógica de análisis se agrega en la siguiente etapa.

## Ejecutar

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# Coloca tu clave en .env: GEMINI_API_KEY=tu_clave
streamlit run app.py
```

Ejecuta el comando desde esta carpeta (ahí vive `.streamlit/config.toml` con el tema).

## Probar con datos

1. Abre la pestaña **Datos lineal**.
2. Sube `datos_ejemplo.xlsx` (o pulsa **Cargar datos de ejemplo**, que genera los mismos datos al instante).
3. Vuelve a **Dashboard** para ver los indicadores, gráficos y tablas.

El archivo de ejemplo tiene dos hojas (`Datos` y `Léeme`) para probar también el selector de hoja y la
fila de encabezados. Se regenera con `python -m core.demo`.

## Pestañas

| Pestaña | Contenido |
|---|---|
| **Dashboard** | Filtros (procedencia, grupo, proveedor), 6 indicadores, gráficos y tablas «Productos que requieren atención» y «Familias de códigos similares». |
| **Datos lineal** | Importación de `.xlsx`, `.xlsm` y `.csv`, selector de hoja, fila de encabezados, búsqueda global, columnas visibles, descarga CSV/Excel y perfil de columnas. Espacio reservado para la conexión a base de datos. |
| **Tablas relacionadas** | Relaciones entre tablas de las bases conectadas: ver de qué depende cada tabla y qué la referencia, crear relaciones manuales, navegar fila a fila, unir tablas y cargar el resultado al análisis, y ver un mapa de relaciones. |
| **Configuraciones** | Empresa y moneda, parámetros de análisis, mapeo de columnas y conexiones a bases de datos. |
| **En vivo** | Monitor comercial independiente: conecta una tabla/vista SQL o carga Excel/CSV, asigna fecha/artículo/cantidad, analiza tendencias, baja rotación, picos y zona de compra. Las fuentes SQL se actualizan cada 30 segundos mientras la vista está activa; Arex genera alertas internas al detectar nuevas señales. |

## Cómo se reconocen las columnas

Al cargar datos, cada columna se asigna automáticamente a una función (código, stock, mínimo, máximo,
lead time, costo, procedencia, grupo, código similar, tendencia, sugerido…) según su nombre. Si tus
encabezados son distintos, corrígelo en **Configuraciones → Mapeo de columnas**; los gráficos que
no tengan su columna asignada muestran un aviso en lugar de fallar.

Las ventas mensuales se leen de columnas llamadas `Venta M-6` … `Venta M-1`.

## Estructura

```
app.py                  Punto de entrada: encabezado y las 3 pestañas
core/
  carga.py              Lectura de Excel/CSV, limpieza, detección de columnas (sin Streamlit)
  medicion_lectura.py   Métricas de tiempo, tamaño del DataFrame y RAM del proceso
  estado.py             Estado de sesión y callbacks de carga
  metricas.py           Agregaciones mínimas del dashboard
  demo.py               Datos de ejemplo y generador del Excel
ui/
  estilos.py            CSS y componentes (encabezado, KPIs, tarjetas)
  lectura_cache.py      Caché de 30 s para vistas/metadatos SQL con invalidación manual
  graficos.py           Gráficos Altair con estilo unificado
  dashboard.py · datos_lineal.py · configuraciones.py
.streamlit/config.toml  Tema y límite de carga (200 MB)
```

## Siguiente etapa

- Nuevos módulos en `core/` (lead time, mínimos/máximos, sugeridos, predicción, rotura) que consuman el
  DataFrame y el mapeo de columnas ya existentes.
- Una fuente de base de datos que devuelva un DataFrame y pase por `core.carga.limpiar` y `detectar_mapeo`,
  igual que el Excel.


## Agente IA Arex (Google Gemini)

Arex es un chatbot flotante (esquina inferior derecha, con pulso suave y saludo al iniciar) disponible en Dashboard, Datos lineal y Configuraciones.
Selecciona el contexto que deseas analizar y consulta sobre compras, inventario, proveedores
y estadísticas. Arex recibe un resumen del DataFrame, el mapeo de columnas, filtros del
Dashboard, alertas calculadas y una muestra limitada de registros. No envía el Excel completo.

### Configurar la API Key

Edita el archivo `.env` incluido en esta carpeta y pega tu clave de Google AI Studio:

```env
GEMINI_API_KEY=tu_clave_de_google
```

El modelo configurado por defecto es `gemini-3.5-flash-lite`. En despliegues de Streamlit Cloud,
configura `GEMINI_API_KEY` en **App settings → Secrets**. También puedes introducir la clave
desde Configuraciones para validarla durante la sesión actual. No subas `.env` a GitHub; está incluido en `.gitignore`.

La clave se mantiene en el servidor y no se muestra en la interfaz. Las preguntas y el
contexto analítico se envían a la API de Gemini para generar respuestas.


## Conexión a bases de datos

La aplicación incluye una primera capa de conectividad con SQLAlchemy para PostgreSQL,
Microsoft SQL Server, MySQL y Oracle. Configura servidor, puerto, base de datos, usuario
y contraseña desde **Configuraciones → Conexión a base de datos**.

En **Datos lineal** puedes explorar esquemas, tablas y vistas, revisar columnas y tipos,
consultar el total de registros, buscar, ordenar, paginar y enviar una página al núcleo
analítico. El editor SQL acepta únicamente una consulta SELECT/WITH SELECT y limita los
resultados a 5,000 filas por ejecución.

Las vistas y metadatos SQL se reutilizan durante 30 segundos y se pueden invalidar con
**Actualizar metadatos y datos desde la base**; la consulta SQL del editor se ejecuta solo
cuando se solicita. El cargador registra duración de lectura/transformación, tamaño del
DataFrame y memoria residente del proceso (requiere `psutil`). Los Engines permanecen aislados
por sesión y reutilizan el pool de conexiones SQLAlchemy.

Para medir la lectura CSV en distintos tamaños, ejecuta desde esta carpeta:

```bash
python tests/benchmark_lectura.py
```

Medición de referencia ejecutada en Windows con Python 3.14; mediana de tres ejecuciones
por tamaño, lector previo (`engine="python"`) frente al lector actual (`engine="c"`):

| Filas | Antes (s) | Después (s) | Mejora | DataFrame (MiB) | RAM proceso (MiB) |
|---:|---:|---:|---:|---:|---:|
| 20.000 | 0,0277 | 0,0047 | 5,91× | 0,86 | 97,39 |
| 50.000 | 0,0696 | 0,0091 | 7,67× | 2,16 | 104,00 |
| 100.000 | 0,1460 | 0,0160 | 9,12× | 4,33 | 117,22 |
| 250.000 | 0,4093 | 0,0399 | 10,27× | 10,99 | 144,32 |

Son CSV sintéticos estrechos (3 columnas); la RAM indicada es la del proceso completo y
no una medición aislada del lector. No se midieron motores PostgreSQL/MySQL reales porque
esta validación no dispone de sus conexiones; la capa SQL se comprobó con SQLite y pruebas.

Dependencias de conexión:
- PostgreSQL: `psycopg`
- SQL Server: `pyodbc` y un Microsoft ODBC Driver instalado en el sistema anfitrión
- MySQL: `pymysql`
- Oracle: `oracledb` (modo Thin)

**Seguridad:** utiliza credenciales de base de datos de solo lectura. Las claves no se
deben incluir en el repositorio ni en archivos compartidos. La conexión activa se conserva
en memoria durante la sesión de Streamlit.


## Persistencia local

La aplicación conserva el DataFrame activo, su origen, el mapeo de columnas y los parámetros no sensibles de configuración en `data/estado_analizador.pkl`. Esto permite recuperar el trabajo al actualizar el navegador o reiniciar el proceso mientras el directorio `data/` permanezca disponible.

Las contraseñas SQL y la API Key de Gemini no se escriben en ese archivo. Por seguridad, las contraseñas SQL deben volver a introducirse al crear una nueva sesión/conexión. En servicios de hosting con disco efímero (por ejemplo, despliegues que recrean el contenedor), se necesita montar un volumen persistente o trasladar el almacenamiento a una base de datos para conservar los datos después de reinicios o nuevos despliegues.


## Tablas relacionadas

Disponible cuando hay una base de datos conectada (Configuraciones). Elige la conexión y el esquema; hay cuatro vistas:

- **Relaciones**: lista lo que cada tabla referencia (`articulos → proveedores`) y lo que la referencia
  (`articulos ← movimientos`). Las relaciones se leen de las llaves foráneas declaradas. Si la base no las declara
  (ERP, bases antiguas) puedes **crear relaciones manuales** (`ventas.cod_art = articulos.cod`) o aceptar
  **sugerencias** basadas en nombres de columna. Las manuales se guardan en `data/relaciones_manuales.json`, por conexión.
  El explorador de tablas de Datos lineal muestra el mismo panel «Tablas relacionadas» al elegir una tabla.
- **Navegar**: elige una tabla, selecciona una fila y abre sus tablas relacionadas ya filtradas por el valor de la llave
  (artículo → ventas → …). Las migas de pan permiten volver a cualquier nivel.
- **Unir tablas**: elige la tabla base y sus columnas, marca las tablas relacionadas y las columnas que quieres traer.
  La app arma un único `SELECT … JOIN …` con SQLAlchemy Core (nunca concatena texto SQL), muestra una vista previa y el
  SQL generado, y con un clic carga el resultado (hasta 50,000 filas) en Datos lineal → su motor, de donde lo usan el
  Dashboard y Arex. En relaciones de uno a muchos (artículo × ventas) se avisa de que la unión repite filas y se ofrece
  **agregar antes de unir** (suma, promedio, mínimo, máximo o conteo), para tener una fila por artículo.
- **Mapa**: diagrama de las relaciones alrededor de una tabla (directas, hasta 2 saltos o todo el esquema).

Límites actuales: las uniones parten de una tabla base y alcanzan sus relaciones directas (un nivel); las relaciones
manuales se crean entre tablas del mismo esquema.


## Novedades

### Alerta de rotura (junto a las pestañas)
En la misma línea de las pestañas hay un icono de advertencia con el número de artículos en **rotura / sin stock**
(stock ≤ 0 o vacío, la misma regla del indicador «En rotura»). Se actualiza solo al cargar o cambiar datos.
Al pulsarlo se abre una ventana con **código, stock actual, mínimo, máximo y sugerido de compra** (más la
descripción si está asignada), con búsqueda y descarga CSV. Si no hay datos o falta asignar la columna de stock,
el botón lo indica.

### Arex con más capacidades (Gemini, function calling)
* **Agrandar gráficos:** «resalta el gráfico de ventas», «agranda el lead time»… abre una vista ampliada
  (con sus datos) y deja la tarjeta resaltada en el Dashboard hasta la siguiente pregunta.
* **Lectura de toda la aplicación:** el selector de Arex tiene «Todo (visión general)» y «Tablas relacionadas».
  Arex recibe perfil de todas las columnas, indicadores, roturas, datos de cada gráfico, parámetros,
  fuentes cargadas, conexiones y relaciones. Para cifras del conjunto completo ejecuta análisis de solo lectura
  sobre **todos** los registros (`analizar_datos`).
* **Cambios a petición:** puede añadir columnas (p. ej. proyecciones), cambiar parámetros de Configuraciones
  (lead times, factor de seguridad, nivel de servicio, meses de histórico, moneda) y reasignar columnas del
  mapeo. Cada cambio de datos deja un respaldo; el botón ↩️ del chat deshace hasta los últimos 5 cambios.
  Arex solo cambia algo si se lo pides explícitamente.

El código que escribe el modelo corre en un entorno restringido (sin imports, archivos, red ni atributos
privados; sin `while`). Es una protección razonable para uso local, no un aislamiento de seguridad completo.

Archivos nuevos: `ui/alertas.py`, `ui/catalogo_graficos.py` (los gráficos del Dashboard ahora se definen aquí y
se reutilizan en la vista ampliada), `core/arex_herramientas.py`.


## Monitor comercial En vivo

La pestaña **En vivo** es un módulo adicional y no sustituye el Dashboard ni el motor de compras.
Permite seleccionar una conexión SQL activa (PostgreSQL, SQL Server, MySQL u Oracle) y una tabla/vista,
o cargar un archivo Excel/CSV de ventas. El usuario asigna las columnas de fecha, artículo/código y
cantidad vendida. La consulta SQL se limita a 5,000 filas por actualización y se ejecuta en modo lectura.

El análisis incluye:
- **Tendencias:** comparación del periodo reciente frente al periodo inmediatamente anterior.
- **Baja rotación:** artículos con menor frecuencia de movimientos dentro del conjunto observado.
- **Picos:** anomalías diarias comparadas con la media y desviación estándar del artículo.
- **Zona de compra:** demanda objetivo por días de cobertura. El cálculo de cantidad sugerida requiere
  vincular una fuente de inventario; sin ella, no se afirma que exista una necesidad real de compra.

La vista SQL se refresca cada 30 segundos mientras está activa. Arex interpreta una nueva firma de
picos y crea una alerta dentro de la aplicación; si Gemini no está configurado, se conserva una alerta
determinística. No se envían correos, no se ejecutan compras y no se modifican registros externos.
La detección estadística requiere histórico suficiente: los resultados dependen de la calidad, granularidad
y rango temporal de la fuente seleccionada.


## Dashboard reorganizado

El Dashboard se organiza en las categorías Resumen, Ventas, Inventario, Compras, Proveedores y Finanzas. Cada categoría incluye una acción para solicitar a Arex una explicación de los indicadores y gráficos. Se incorporó un análisis de baja rotación basado en las columnas de ventas históricas disponibles (Venta M-n). La detección de picos en tiempo real permanece en En vivo y requiere registros transaccionales fechados para un análisis estadístico fiable.

## Pestaña Proyectado · motor de sugeridos

La pestaña **Proyectado**, ubicada inmediatamente a la derecha de **En vivo**, permite calcular sugeridos a partir de los datos activos, un Excel/CSV independiente o una tabla de una conexión SQL configurada.

### Parámetros disponibles

En **Configuraciones → Parámetros de análisis** se pueden activar la agrupación por código, efectividad de ventas, pendiente de despacho y clasificación ABC; además se establecen mínimo y múltiplo global de compra, meses históricos y nivel de servicio. En Proyectado también se pueden asignar columnas de mínimo y múltiplo específicos por proveedor cuando estén presentes en la fuente.

### Reglas del cálculo

- La agrupación suma stock, tránsito, compras, pendiente y ventas mensuales por código. Los atributos descriptivos y comerciales se conservan desde el primer registro del grupo.
- La efectividad equivale a meses con venta / meses históricos disponibles. Una efectividad inferior al umbral marca el artículo para revisión; no elimina silenciosamente el sugerido.
- La cantidad pendiente de despacho, si está mapeada y activada, se utiliza como saldo de orden abierta en lugar de sumar también Compras abiertas, para evitar contar dos veces el mismo compromiso.
- La demanda durante el lead time incorpora factor de seguridad y una reserva estadística basada en desviación estándar y nivel de servicio.
- Los múltiplos se redondean al más cercano y luego se aplica el mínimo de pedido, sin crear órdenes cuando la necesidad calculada es cero.
- La clasificación ABC se calcula por unidades vendidas o rentabilidad estimada (margen unitario × unidades). Para utilizar la ABC del sistema se debe asignar su columna.
- El resultado incluye estado y comentario explicativo, y puede exportarse a Excel o CSV.

### Fuentes SQL y actualización

La consulta de Proyectado admite límites de 10.000, 50.000, 100.000 o 250.000 filas por ejecución. Si se activa la actualización automática, la fuente se vuelve a consultar cada 60 segundos. Para universos mayores, se recomienda preparar una vista SQL filtrada o agregada para que el cálculo no cargue filas innecesarias en memoria.

### Integración multitabla y relaciones encadenadas

En **Tablas relacionadas → Unir tablas → Unión encadenada automática** puedes seleccionar una tabla principal y una o varias tablas relacionadas, aunque no tengan una relación directa. El sistema busca la ruta más corta mediante las relaciones declaradas, manuales o sugeridas, incorpora las tablas intermedias, permite seleccionar las columnas de cada tabla y genera el `JOIN` con SQLAlchemy.

La vista previa muestra el resultado y el SQL generado. Al cargarlo, el conjunto pasa por el flujo central `aplicar_dataframe`: queda disponible para Dashboard, Arex y Proyectado (opción «Datos cargados»). En En vivo se añade la fuente «Datos cargados / integración» para analizarlo como fuente de movimientos/ventas, siempre que sus columnas correspondan al mapeo de ese análisis. La funcionalidad se ofrece por cada conexión soportada: PostgreSQL, SQL Server, MySQL y Oracle.

**Alcance técnico:** cada consulta encadenada se ejecuta dentro de una misma conexión/base de datos seleccionada. La unión federada entre motores distintos (por ejemplo, unir directamente una tabla MySQL con otra Oracle en una sola consulta) requiere una capa adicional de federación o staging y no se activa con esta ampliación. Las relaciones múltiples y encadenadas dentro de cada conexión sí quedan soportadas.
