# 📯 Chasqui

> **Llevamos la voz de las comunidades a la mesa del gerente en horas, no en semanas: el relacionista graba un audio en la asamblea, la IA lo transcribe y lo convierte en una petición con su solución, su costo real y su riesgo, y la ficha llega a quien tiene autoridad para decidir.**

**Demo:** https://josemigueldiaz1-garita-startupproject-chasquiapp-szh47l.streamlit.app/ · **Corre en local:** ver [Cómo correrlo](#cómo-correrlo)

Segundo proyecto de este repositorio, independiente de [Garita](../README.md) (la página de licitación de seguridad privada): vive solo en esta carpeta, con su propia app, datos, pruebas y dependencias. Los chasquis eran los mensajeros del Tahuantinsuyo, que llevaban la información de posta en posta a lo largo del Qhapaq Ñan; el ícono 📯 evoca el pututo con que anunciaban su llegada.

---

## 1. La idea en pocas líneas

**El tiempo no se pierde negociando: se pierde pasando la información de mano en mano** (cuaderno de campo → transcripción → informe → análisis → cotizaciones → comité → respuesta) y **costeando cada pedido desde cero**. Chasqui elimina esos pasos:

1. **El relacionista graba un audio en la asamblea** (o reenvía la nota de voz de WhatsApp del dirigente, o fotografía el memorial). Nadie transcribe: Whisper lo pasa a texto en el servidor.
2. **La IA lo convierte en una petición estructurada** (comunidad, qué piden, monto, plazo, amenaza, actores) y la liga a un **catálogo de soluciones cuyo costo sale de 8,282 obras reales contratadas por el Estado**: el costo de un coliseo o de un sistema de agua se conoce en segundos, no en semanas de cotizaciones.
3. **La ficha llega sola a quien tiene autoridad** según el monto, con un plazo según el riesgo (12 h si es crítico); si vence, sube de nivel. Lo pequeño se compromete en la misma visita con un fondo pre-aprobado, y lo grande se negocia con un **mandato** (abrir, objetivo y techo) para cerrar en la misma reunión.

**El riesgo de paro ordena la fila; el mérito y el costo real deciden qué se ofrece.** Si la recomendación dependiera de la amenaza, el sistema le enseñaría a las comunidades que hay que amenazar para ser atendidas.

**Por qué ahorra dinero.** La mina ya presupuesta días de paralización por conflictos. Con las peticiones del demo, responder en ~1.3 días en vez de 30 baja 91 % la probabilidad de que una petición escale; si la mitad de los 12 días de paro previstos nace de respuestas tardías, se evitan **5.4 días al año: US$ 10.2 millones**, unas 57 veces el costo anual supuesto de Chasqui (US$ 180 mil). Chasqui se paga evitando **2.3 horas** de paralización. Todos estos números son 📐 supuestos editables en la app.

## 2. Qué hace cada página

| Página | Qué hace |
|---|---|
| 🎙️ **Registro en terreno** | Grabar con el micrófono, subir la nota de voz de WhatsApp, fotografiar el memorial o escribir. Chasqui transcribe, entiende, costea y enruta en segundos; el relacionista revisa y envía. Si cabe en el fondo pre-aprobado, se compromete en el acto. |
| 📥 **Decidir hoy** | La bandeja del que decide, ordenada por lo que cuesta cada día de espera, con plazos que escalan solos, el tiempo de registro a decisión y los compromisos vencidos. |
| ⚖️ **Ficha de decisión** | Una página: la frase que resume todo, lo que dijo la comunidad (con el audio y la transcripción), la solución y su costo por componente, ¿cuánto es justo? (pedido vs. costo real vs. precedentes), por qué ese riesgo, cuánto cuesta esperar, opciones con valor neto, recomendación con su porqué, mandato, aprobar con un clic, avisar por WhatsApp y descargar la ficha y la carta en Word. |
| 🗺️ **Plan y mapa por mina** | Para cada unidad: mapa con la pobreza real de cada distrito y cada comunidad con su solución y costo; el plan (compromisos vencidos, peticiones abiertas y brechas de la línea base) contra el fondo social del año; descarga en Excel. |
| 📚 **Catálogo de soluciones** | 38 soluciones en 9 categorías (educación, salud, agua, infraestructura hasta una "nueva ciudad", deporte, conectividad, empleo, ambiente, tierras) con inversión, equipamiento y operación; la distribución de obras reales detrás de cada mediana; calculadora. |
| 👥 **Personal en terreno** | Por sector: ocupación del equipo, días que tarda en registrarse lo que pasa en la comunidad prioritaria y cuántos relacionistas faltan (teoría de colas, Erlang C). |
| 💡 **Soluciones sugeridas** | Lo que conviene hacer primero en las unidades de la empresa con sus números, y el caso de negocio con supuestos editables y la tabla de fuentes. |
| 🏢 **Mi empresa** | La empresa del cliente: sus unidades mineras en cualquiera de los 1,869 distritos del Perú, sectores y relacionistas, comunidades (con coordenadas opcionales), costo por día, fondo social y quién aprueba según el monto. Se edita en la página o con un Excel que se descarga y se vuelve a subir. |
| ⚙️ **Configuración** | Pesos del riesgo y datos de la bandeja (reiniciar los ejemplos o vaciarla). |

| Bandeja «Decidir hoy» | Ficha de decisión | ¿Cuánto es justo? |
|---|---|---|
| ![Decidir hoy](docs/capturas/1_decidir_hoy.png) | ![Ficha](docs/capturas/2_ficha.png) | ![Números](docs/capturas/3_ficha_numeros.png) |

| Registro desde una nota de voz | Plan y mapa por mina | Personal en terreno |
|---|---|---|
| ![Registro](docs/capturas/4_registro_audio.png) | ![Plan](docs/capturas/5_plan_mapa.png) | ![Personal](docs/capturas/6_personal.png) |

## 3. El audio: de la nota de voz a la ficha sin transcribir

- **Entradas:** micrófono del celular o la laptop (`st.audio_input`), o un archivo: `.opus`/`.ogg` de WhatsApp, `.m4a` del iPhone, `.mp3`, `.wav`, `.webm` y más (PyAV los lee sin instalar ffmpeg).
- **Modelo:** Whisper *small* (OpenAI, licencia MIT) con **faster-whisper** en CPU e int8. Corre **en el servidor de la app**: el audio de una asamblea no se manda a otro proveedor ni cuesta por minuto. Se descarga una vez de Hugging Face (~480 MB) y la app lo precalienta al arrancar.
- **Contra las alucinaciones:** detector de voz (VAD) para no mandarle silencio a Whisper, y un vocabulario con los nombres de comunidades, sectores y relacionistas para que los escriba bien.
- **Nombres quechuas mal transcritos:** Whisper escribe "Yacta Sumaq" cuando dijeron "Llaqta Sumaq". Chasqui compara los nombres con una escritura fonética simplificada (ll→y, q→k…) y rapidfuzz, y la comunidad se identifica igual, en cualquiera de las tres unidades.
- **Medido:** en las 4 notas de voz del demo, Whisper small tiene **3.0 % de error por palabra** (base: 4.6 %) y transcribe 192 s de audio en 28 s en una laptop.

## 4. Datos: qué es real, qué es supuesto y qué es ficticio

Cada cifra de la app lleva su tipo: ✅ fuente · 🔎 calculado de datos oficiales · 📐 supuesto · 🧪 sintético.

| Dato | Tipo | De dónde sale |
|---|---|---|
| Costo de obras (losa, coliseo, grass, parque, colegio, posta, agua, riego, camino, puente, local comunal, pistas, electrificación) | 🔎 calculado | Mediana de **8,282 obras** contratadas por el Estado entre nov. 2025 y oct. 2026, leídas de la [API OCDS del OECE](https://contratacionesabiertas.oece.gob.pe/api/v1/files) y clasificadas por tipo ([`pipeline/oece_costos.py`](pipeline/oece_costos.py)) |
| Tipo de cambio (S/ 3.440 por US$) | ✅ fuente | [BCRP, serie PD04640PD](https://estadisticas.bcrp.gob.pe/estadisticas/series/diarias/resultados/PD04640PD/html), promedio de 30 días al 19/11/2026 |
| Pobreza monetaria de los 1,869 distritos del país | ✅ fuente | INEI, mapa de pobreza distrital ([copia en Hugging Face](https://huggingface.co/datasets/aquiro1994/ds-python-up)) |
| Conflictos sociales por departamento | ✅ fuente | Defensoría del Pueblo, reporte N.° 269 (agosto 2026), ya leído por Garita en este repositorio |
| Límites distritales | ✅ fuente | Límites distritales simplificados del INEI (GeoJSON) |
| Pérdida de un día sin exportar (referencia) | ✅ fuente | Las Bambas, US$ 9.5 M por día ([El Comercio](https://elcomercio.pe/economia/perdidas-de-las-bambas-llegan-a-us-95-millones-diarios-noticia/)) |
| Incumplimiento de acuerdos | ✅ fuente | La Defensoría advirtió que cerca de la mitad de los acuerdos en conflictos sociales no se habían cumplido ([Informe Defensorial N.° 187](https://www.defensoria.gob.pe/wp-content/uploads/2022/06/INFORME-Defensorial-187-Conflictos-sociales-y-cumplimiento-de-acuerdos.pdf)) |
| Becas, ambulancia, antena, WiFi, paneles, viviendas, capacitación, servidumbre… | 📐 supuesto | Cada uno con su razonamiento en [`data/manual/catalogo.yaml`](data/manual/catalogo.yaml) (p. ej. beca técnica: pensión S/ 400 × 10 + manutención de una RMV × 12 + materiales) |
| Equipamiento y operación de las obras | 📐 supuesto | Porcentaje de la inversión según el tipo (1 % a 25 %) |
| Costo por día de cada unidad (US$ 1.1 a 3.1 M), fondo social, días de paro previstos, días de respuesta hoy, pesos del riesgo, visitas por semana | 📐 supuesto | Editables en la app; una mina los reemplaza con su historial |
| Empresa *Andes Minerales S.A.*, sus 3 unidades, 19 comunidades, relacionistas, peticiones, precedentes y compromisos | 🧪 sintético | Ficticios. Las comunidades están en **distritos reales** para usar sus datos reales, pero sus nombres, peticiones y amenazas son inventados: no representan a ninguna comunidad real |
| Notas de voz y memorial de ejemplo | 🧪 sintético | Textos escritos para el demo, leídos con voces sintéticas peruanas (edge-tts) y un memorial generado como imagen |

**Mediana de obras reales (OECE, 12 meses):**

| Obra | Obras | Mediana |
|---|---:|---:|
| Losa deportiva | 1,211 | S/ 819 mil (US$ 238 mil) |
| Coliseo o polideportivo | 102 | S/ 1.11 M (US$ 322 mil) |
| Grass sintético | 65 | S/ 562 mil (US$ 163 mil) |
| Sistema de agua potable | 1,343 | S/ 1.71 M (US$ 497 mil) |
| Puesto o centro de salud | 169 | S/ 6.03 M (US$ 1.75 M) |
| Colegio (aulas) | 751 | S/ 1.66 M (US$ 482 mil) |
| Camino vecinal | 434 | S/ 1.66 M (US$ 483 mil) |
| Puente | 1,145 | S/ 1.41 M (US$ 410 mil) |
| Local comunal | 203 | S/ 426 mil (US$ 124 mil) |

## 5. Cómo decide (y por qué no premia las amenazas)

- **Riesgo de paralización (0–100):** ocho factores ponderados (medida anunciada, tensión, cercanía del plazo, base del reclamo, paros previos, control de un activo crítico, actores externos y conflictos oficiales del departamento). De ahí sale la probabilidad de paro a 30 días, la pérdida si ocurre y **cuánto cuesta esperar un día más**. El riesgo **ordena la bandeja y fija el plazo**.
- **Qué se ofrece:** lo deciden el **costo real** (catálogo) y los **precedentes**. Si es un compromiso incumplido, se cumple. Si lo pedido es consistente con el costo real, se acepta. Si lo pide por debajo, se ofrece la solución completa (para que no quede a medias). Si pide de más, se entrega **la obra, no el dinero**, con su mantenimiento; y si además el riesgo es alto, se negocia con un **mandato**.
- **Quién decide:** el monto (hasta US$ 30 mil en terreno con fondo pre-aprobado; superintendente hasta US$ 50 mil; gerente hasta US$ 1 M; comité por encima o si supera el fondo social). El plazo depende del riesgo: 12 h crítico, 24 h alto, 48 h medio, 4 días bajo; si vence, **sube de nivel solo**.
- **Obras por Impuestos (Ley 29230):** la ficha avisa cuando una obra pública se puede ejecutar así, para recuperarla como crédito contra el impuesto a la renta.

## 6. Arquitectura

```mermaid
flowchart LR
    subgraph Terreno
        A[🎙️ Nota de voz<br/>micrófono o WhatsApp] --> W[Whisper small<br/>faster-whisper]
        F[📄 Foto o PDF<br/>del memorial] --> O[RapidOCR + PyMuPDF]
        T[⌨️ Texto]
    end
    W --> X[LLM DeepSeek JSON + Pydantic<br/>+ Python para fechas y amenazas]
    O --> X
    T --> X
    subgraph Pipeline offline · run_all.py
        OE[API OCDS del OECE<br/>8,282 obras] --> K[(Catálogo<br/>38 soluciones)]
        BC[API del BCRP<br/>tipo de cambio] --> K
        HF[Pobreza distrital INEI] --> G[(Territorio<br/>GeoJSON)]
        DF[Defensoría<br/>vía Garita] --> G
        TTS[edge-tts] --> DM[Audios de ejemplo]
    end
    X --> M[Motor: costo, riesgo,<br/>opciones, mandato, ruta]
    K --> M
    G --> M
    M --> DB[(SQLite del demo)]
    DB --> APP[App Streamlit<br/>bandeja, ficha, plan, catálogo, personal]
    DB --> MCP[MCP chasqui] --> SK[Skill preparar-negociacion]
```

| Componente | Para qué | Dónde |
|---|---|---|
| Whisper con faster-whisper | Voz → texto en el servidor, con detector de voz y vocabulario | [`motor/voz.py`](motor/voz.py) |
| LLM con salida estructurada | Texto → petición en JSON validado con Pydantic; Python recalcula fechas y revisa amenazas; tope de gasto | [`motor/esquemas.py`](motor/esquemas.py), [`motor/llm.py`](motor/llm.py), [`motor/extraccion.py`](motor/extraccion.py) |
| OCR | Triaje texto/imagen y lectura del memorial | [`motor/documentos.py`](motor/documentos.py) |
| Datos abiertos | Costo real de obras (OECE) y tipo de cambio (BCRP) | [`pipeline/oece_costos.py`](pipeline/oece_costos.py), [`pipeline/tipo_cambio.py`](pipeline/tipo_cambio.py) |
| Territorio y mapas | Referencia de todos los distritos del Perú (pobreza, límites, conflictos); el territorio de cualquier empresa se arma sin internet; mapas en Folium | [`pipeline/territorio.py`](pipeline/territorio.py), [`motor/territorio.py`](motor/territorio.py), [`paginas/plan.py`](paginas/plan.py) |
| App | 9 páginas con navegación por rol | [`app.py`](app.py), [`paginas/`](paginas/), [`ui.py`](ui.py) |
| Voces de ejemplo | Notas de voz sintéticas peruanas para probar el flujo | [`pipeline/demo_medios.py`](pipeline/demo_medios.py) |
| Chasqui para Claude | Servidor MCP con 7 herramientas de solo lectura y una skill para preparar negociaciones | [`mcp_chasqui/server.py`](mcp_chasqui/server.py), [`skills/preparar-negociacion/SKILL.md`](skills/preparar-negociacion/SKILL.md) |
| Calidad | 35 pruebas automáticas y evaluación de transcripción y extracción | [`tests/`](tests/), [`eval/evaluar.py`](eval/evaluar.py) |

## 7. Evaluación

`python eval/evaluar.py` mide dos cosas con datos cuya respuesta correcta conocemos:

| Qué | Resultado |
|---|---|
| Whisper small (4 notas de voz, 192 s) | **3.0 %** de error por palabra; 28 s de proceso en CPU |
| Whisper base | 4.6 % de error por palabra; 11 s |
| Extracción por reglas, 13 casos etiquetados (4 audios, 1 memorial escaneado, 8 textos) × 7 campos | **97 %** de aciertos: comunidad, monto, moneda, plazo y medida 100 %; base del reclamo 92 %; solución principal 85 % |
| Extracción con el LLM solo (DeepSeek), mismos 13 casos | **97 % a 98 %** según la corrida: comunidad, monto, moneda y **solución principal 100 %**; falla en fechas y en amenazas |
| **Extracción con el LLM + Python (lo que usa la app)** | **99 %**: seis de los siete campos al 100 %; base del reclamo 92 %. Costo de los 13 casos: US$ 0.004 |

Las reglas y el LLM fallan en cosas distintas:

- **Las reglas se equivocan en qué piden** (85 %): "la posta está lejos" lleva a sugerir una posta cuando piden una ambulancia; "el polvo afecta los pastos" lleva a un proyecto productivo en vez del control de polvo. El LLM acierta la solución en los 13 casos, y es el campo que más importa porque de él sale el costo.
- **El LLM se equivoca en cuentas y matices, y no siempre igual**: en una corrida convirtió "plazo: fin de mes" en 40 días en vez de 9; en las dos leyó como ultimátum un plazo de 20 días que no anunciaba ninguna medida.

Por eso la app combina ambos ([`motor/extraccion.py`](motor/extraccion.py), `reconciliar`): **el LLM entiende qué piden y Python calcula las fechas y revisa que una amenaza nombre una medida** (paro, bloqueo, marcha, toma…), igual que ya calcula los costos. Cada corrección se muestra en pantalla ("Python corrigió a la IA: …"). El único error que queda es discutible: si "el río baja mucho en época seca", sin culpar a la mina, es un reclamo ambiental o una expectativa. Aun así, el relacionista **revisa la ficha antes de enviarla**.

## 8. Cómo correrlo

Necesitas Python 3.12 (3.11 también sirve).

```powershell
cd Garita-StartupProject\chasqui
python -m venv .venv                      # en Windows conviene fuera de OneDrive
.venv\Scripts\activate
pip install -r requirements-dev.txt
python run_all.py                         # regenera todo y corre pruebas y evaluación
streamlit run app.py
```

La app abre en `http://localhost:8501` y funciona **sin clave** (la extracción usa reglas). Para la IA en vivo, crea `chasqui/.env` con `DEEPSEEK_API_KEY=` y tu clave (hay un ejemplo en [`.env.example`](.env.example)). La primera nota de voz descarga Whisper (~480 MB).

`run_all.py` es reanudable: lo ya descargado no se vuelve a bajar. `python run_all.py --rapido` evita volver a transcribir para la evaluación; `--pasos oece,territorio` corre solo esos pasos.

**Chasqui para Claude (MCP):** desde esta carpeta, `claude mcp add chasqui -- python mcp_chasqui/server.py` (o el [`.mcp.json`](.mcp.json) con uv). Luego: *"Prepárame la reunión de mañana con Hatun Ayllu: qué piden, cuánto cuesta de verdad y hasta dónde puedo llegar"*.

## Publicarlo en Streamlit Community Cloud

1. En [share.streamlit.io](https://share.streamlit.io) → **Create app** → repositorio `Garita-StartupProject`, rama `main`, archivo **`chasqui/app.py`**.
2. *Advanced settings*: Python 3.12; en **Secrets**:
   ```toml
   DEEPSEEK_API_KEY = "tu-clave"
   CHASQUI_TOPE_USD = "1.00"
   CHASQUI_CLAVE_ADMIN = "una-clave-tuya"   # opcional: la piden Mi empresa y Configuración antes de guardar
   ```
3. URL sugerida: `chasqui-comunidades`.

Streamlit Cloud usa el `requirements.txt` y el `.streamlit/config.toml` de esta carpeta (no los de Garita), y el `packages.txt` de la raíz (ya trae las librerías del sistema que necesita el OCR). La app de Garita no cambia. La base del demo vive mientras la app está encendida: lo que registre un celular aparece al instante en la bandeja de otra computadora; al reiniciarse, vuelve a los datos de demostración.

**La app se duerme.** En el plan gratuito, Streamlit Community Cloud pone a dormir las apps que pasan 12 horas sin visitas ([documentación](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)). Cualquiera que entre puede despertarla con el botón «Yes, get this app back up!»; tarda un par de minutos y vuelve con los datos de demostración. Antes de mostrarla, conviene abrirla unos minutos antes.

**Configurar la empresa de un cliente.** En 🏢 Mi empresa se reemplaza la empresa de demostración por la del cliente (o se sube su Excel). Al aplicar, Chasqui ubica cada comunidad, le pone la pobreza de su distrito y los conflictos de su departamento, calcula el tiempo de viaje desde la oficina y recorta el mapa; si las peticiones de ejemplo ya no tienen su comunidad, la bandeja empieza vacía. En la nube gratuita, al reiniciarse la app vuelve a la empresa de demostración: el Excel descargado la recupera en un clic. Para que la empresa de un cliente quede fija, su perfil reemplaza a [`data/manual/territorio.yaml`](data/manual/territorio.yaml) (mismo formato) y se corre `python pipeline/territorio.py`.

## Límites y hoja de ruta

- **Quechua y aimara:** Whisper no los transcribe bien; el flujo del demo es la nota de voz del relacionista en castellano. El modelo MMS de Meta sí los cubre, pero su licencia es no comercial.
- **WhatsApp directo:** hoy la ficha se avisa con un enlace de WhatsApp; un piloto conecta WhatsApp Business para que las notas de voz entren solas.
- **Quién habla:** la separación de hablantes (pyannote) no corre en Streamlit Cloud.
- **Base de datos:** SQLite para el demo; PostgreSQL para un piloto (y para que la empresa configurada sobreviva a los reinicios).
- **Calibración:** los pesos del riesgo, el costo por día y los días de paro deben venir del historial de la mina.
- **Datos personales:** Chasqui no guarda datos personales de comuneros; los audios de ejemplo son voces sintéticas.

## Licencia

MIT, como el resto del repositorio.
