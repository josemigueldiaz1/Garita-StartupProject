---
name: preparar-negociacion
description: Prepara la respuesta de una minera a una petición de una comunidad vecina (becas, agua, coliseo, antena, servidumbre, reasentamiento) con los datos de Chasqui. Úsala cuando alguien pida preparar una mesa de diálogo o una asamblea, saber cuánto ofrecer a una comunidad, priorizar peticiones abiertas, costear una solución (coliseo, losa, agua potable, posta, becas, antena), revisar el plan social de una unidad minera o saber dónde faltan relacionistas.
---

# Preparar una negociación con Chasqui

Chasqui pone los datos con su servidor MCP (`chasqui`) y esta skill pone el método. **Las cuentas las hace Chasqui, nunca de memoria**: costos, riesgo, opciones y mandato salen de las herramientas.

## 1. Ubicar la petición

1. `peticiones_abiertas(mina, nivel_riesgo)` para ver qué hay abierto, ordenado por lo que cuesta cada día de espera.
2. Si el usuario nombra una comunidad, busca su código en esa lista. Si no hay petición abierta, ve al paso 4.

## 2. Leer la ficha

`ficha_peticion(codigo)` y presenta, en este orden:

- **En una línea**: qué pide, cuánto cuesta de verdad, cuánto cuesta esperar, qué se recomienda y quién decide.
- **Lo que dijo la comunidad**: el resumen y las citas textuales.
- **Tres números**: pedido, costo real del catálogo (con su tipo de dato) y lo acordado antes en casos parecidos.
- **La recomendación y por qué** (campo `recomendada.por_que`). Si es la opción C, el **mandato**: abrir, objetivo y techo.
- **Notas**: Obras por Impuestos, fondo social, diferencias con precedentes.

## 3. Si piden otra cantidad o una alternativa

Usa `costo_solucion(solucion_id, cantidad, anios)`. Ejemplo: si en vez de 25 becas técnicas se ofrecen 15, recalcula con `EDU-BECA-TEC`, 15. Para ver alternativas de la misma necesidad, `catalogo_soluciones(categoria)`.

## 4. Plan de la zona y personal

- `plan_mina(mina)` para llegar a la mesa con una propuesta, no solo con una respuesta: compromisos vencidos primero, luego peticiones de riesgo alto y brechas.
- `personal_terreno(mina)` si preguntan por qué la información llega tarde o dónde reforzar el equipo.
- `caso_negocio(...)` si piden justificar la inversión en responder más rápido.

## Reglas

- **El riesgo ordena la fila; el mérito y el costo real deciden qué se ofrece.** Nunca recomiendes pagar más porque una comunidad amenaza: recomienda decidir más rápido.
- **Cumplir lo firmado va primero.** Si hay un compromiso vencido con la comunidad, dilo antes de hablar de lo nuevo.
- **Entregar la obra, no el dinero**, cuando lo pedido supera el costo real: el efectivo se vuelve el precio de referencia para las demás comunidades.
- **Cita el tipo de cada cifra**: `fuente`, `calculado` (mediana de obras reales del OECE), `supuesto` o `sintetico`.
- La empresa, las comunidades y las peticiones del demo son **ficticias**. No inventes nombres de personas ni atribuyas las peticiones a comunidades reales.
- Si una herramienta devuelve un error, dilo y no rellenes con estimaciones propias.
