"""Mi empresa: unidades mineras, sectores, relacionistas, comunidades y quien aprueba."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

import ui
from motor import db, territorio
from motor.texto import normalizar, usd

st.title("🏢 Mi empresa")

# El editor trabaja sobre una copia ("base"). Cada widget lleva la version de la base en su clave:
# al cargar un Excel, agregar o quitar una unidad, la version sube y los widgets se rehacen.
if "emp_base" not in st.session_state:
    st.session_state["emp_base"] = territorio.perfil_activo()
    st.session_state["emp_v"] = 0
base: dict = st.session_state["emp_base"]
v: int = st.session_state["emp_v"]


def rehacer(perfil: dict) -> None:
    st.session_state["emp_base"] = territorio.completar(perfil)
    st.session_state["emp_v"] = st.session_state.get("emp_v", 0) + 1
    st.rerun()


@st.cache_data(show_spinner=False, max_entries=8)
def _excel(firma: str) -> bytes:
    """El Excel se rehace solo si la empresa cambio (incluye la lista de 1,873 distritos)."""
    return territorio.a_excel(json.loads(firma))


def _i(opciones: list[str], valor) -> int:
    n = normalizar(valor)
    return next((i for i, o in enumerate(opciones) if normalizar(o) == n), 0)


activo = territorio.perfil_activo()
n_com = sum(len(m["comunidades"]) for m in activo["minas"])
n_rel = len({r for m in activo["minas"] for s in m["sectores"].values() for r in s["relacionistas"]})
st.markdown(f"En uso: **{activo['empresa']}** · {len(activo['minas'])} unidades · {n_com} comunidades · "
            f"{n_rel} relacionistas" + (" · 🧪 empresa de demostración" if ui.es_demo() else ""))
if msg := st.session_state.pop("emp_ok", None):
    st.success(msg, icon="✅")

with st.expander("📥 Cargar desde Excel", expanded=not territorio.es_propia()):
    st.caption("Descarga el Excel (abajo), reemplaza las filas con tus unidades, sectores y comunidades, y súbelo "
               "aquí. Revisa lo que se cargó y aplica.")
    archivo = st.file_uploader("Excel de la empresa", type=["xlsx"], key=f"e{v}_xlsx", label_visibility="collapsed")
    if archivo is not None:
        perfil, avisos = territorio.de_excel(archivo.getvalue())
        if perfil is None:
            st.error(avisos[0], icon="⚠️")
        else:
            st.session_state["emp_cargado"] = (archivo.name, len(avisos))
            rehacer(perfil)
if cargado := st.session_state.pop("emp_cargado", None):
    st.info(f"Se cargó **{cargado[0]}**. Revisa abajo y pulsa **Aplicar cambios**."
            + (f" Hay {cargado[1]} cosas por corregir." if cargado[1] else ""), icon="📥")

# --- Empresa y quien aprueba
st.subheader("Empresa")
e1, e2 = st.columns([2, 1])
nombre_emp = e1.text_input("Nombre de la empresa", base["empresa"], key=f"e{v}_empresa")
tope = e2.number_input("El relacionista compromete en terreno hasta (US$)", 0, 5_000_000,
                       int(base["aprobacion"]["tope_terreno_usd"]), 5_000, key=f"e{v}_tope",
                       help="Pedidos chicos de educación, salud, empleo o deporte que se resuelven en la misma "
                            "reunión con un fondo pre-aprobado, sin esperar a nadie.")
st.markdown("**Quién aprueba según el monto**")
niv = st.data_editor(
    pd.DataFrame(base["aprobacion"]["niveles"], columns=["rol", "max_usd"]).astype({"rol": "object", "max_usd": "float"}),
    key=f"e{v}_niveles", num_rows="dynamic", hide_index=True, width="stretch", placeholder="sin tope",
    column_config={"rol": st.column_config.TextColumn("Quién decide", width="large", required=True),
                   "max_usd": st.column_config.NumberColumn("Aprueba hasta (US$)", format="US$ %,d", min_value=0,
                                                            help="El último nivel va vacío: aprueba cualquier monto.")})
ui.nota("De menor a mayor. Si una petición no se decide a tiempo, sube sola al nivel siguiente.")

# --- Unidades
st.subheader("Unidades mineras")
deps = territorio.departamentos()
tipos = territorio.TIPOS_COMUNIDAD
controles = list(base["controles"])
accesos = list(base["acceso_horas_extra"])
unidades, quitar, sectores_cambiaron = [], None, False

for m in base["minas"]:
    k = f"e{v}_{m['id']}"
    etiqueta = st.session_state.get(f"{k}_nombre", m["nombre"]) or "Unidad sin nombre"
    with st.expander(f"⛏️ {etiqueta} · {len(m['comunidades'])} comunidades", expanded=len(base["minas"]) == 1):
        a1, a2 = st.columns(2)
        nombre = a1.text_input("Nombre", m["nombre"], key=f"{k}_nombre")
        mineral = a2.text_input("Mineral", m["mineral"], key=f"{k}_mineral", placeholder="Cobre, oro, zinc…")
        b1, b2, b3 = st.columns(3)
        dep = b1.selectbox("Departamento", deps, index=_i(deps, m["departamento"]), key=f"{k}_dep")
        provs = territorio.provincias(dep)
        kd = normalizar(dep)
        prov = b2.selectbox("Provincia", provs, index=_i(provs, m["provincia"]), key=f"{k}_prov_{kd}")
        dists = list(territorio.distritos(dep, prov)["distrito"])
        centro = b3.selectbox("Distrito de la operación", dists, index=_i(dists, m["centro_distrito"]),
                              key=f"{k}_centro_{kd}_{normalizar(prov)}")
        c1, c2 = st.columns(2)
        oprov = c1.selectbox("Provincia de la oficina de Relaciones Comunitarias", provs,
                             index=_i(provs, m["oficina_provincia"] or m["provincia"]), key=f"{k}_oprov_{kd}")
        odists = list(territorio.distritos(dep, oprov)["distrito"])
        oficina = c2.selectbox("Distrito de la oficina", odists, index=_i(odists, m["oficina_distrito"]),
                               key=f"{k}_ofi_{kd}_{normalizar(oprov)}")
        d1, d2, d3 = st.columns([1, 1, 2])
        costo = d1.number_input("Costo de un día de paralización (US$)", 0, 100_000_000, int(m["costo_dia_usd"]),
                                50_000, key=f"{k}_costo", help="Ventas que se dejan de hacer por cada día de "
                                                               "paralización total.")
        fondo = d2.number_input("Fondo social anual (US$)", 0, 1_000_000_000, int(m["fondo_social_anual_usd"]),
                                100_000, key=f"{k}_fondo")
        nota_costo = d3.text_input("¿De dónde sale el costo por día?", m["costo_dia_nota"], key=f"{k}_nota",
                                   placeholder="Ej.: 120 mil t de cobre al año × US$ 9,500 por t ÷ 365 días")
        d1.caption(f"{usd(costo)} por día")
        d2.caption(f"{usd(fondo)} al año")

        st.markdown("**Sectores y relacionistas**")
        sec_base = pd.DataFrame([{"clave": c, "nombre": s["nombre"], "relacionistas": ", ".join(s["relacionistas"])}
                                 for c, s in m["sectores"].items()], columns=["clave", "nombre", "relacionistas"],
                                dtype="object")
        sec = st.data_editor(sec_base, key=f"{k}_sec", num_rows="dynamic", hide_index=True, width="stretch",
                             column_order=["nombre", "relacionistas"],
                             column_config={"nombre": st.column_config.TextColumn("Sector", required=True),
                                            "relacionistas": st.column_config.TextColumn(
                                                "Relacionistas (separados por coma)", width="large")})
        sectores, usadas = {}, {c for c in sec["clave"] if isinstance(c, str) and c}
        for _, r in sec.iterrows():
            if not territorio._txt(r["nombre"]) and not territorio._txt(r["relacionistas"]):
                continue
            c = r["clave"] if isinstance(r["clave"], str) and r["clave"] else territorio._letra(usadas | set(sectores))
            sectores[c] = {"nombre": territorio._txt(r["nombre"]),
                           "relacionistas": territorio.separar_nombres(r["relacionistas"])}
        # La lista de sectores alimenta la columna "Sector" de las comunidades: si cambia, se rehace el editor
        if [(c, s["nombre"]) for c, s in sectores.items()] != [(c, s["nombre"]) for c, s in m["sectores"].items()]:
            sectores_cambiaron = True

        st.markdown("**Comunidades**")
        opciones_d = [f"{r.distrito} · {r.provincia}" for r in territorio.distritos(dep).itertuples()]
        nombres_s = [s["nombre"] for s in m["sectores"].values() if s["nombre"]]
        por_nombre = {s["nombre"]: c for c, s in m["sectores"].items()}
        com_base = pd.DataFrame([{
            "id": c["id"], "departamento": c.get("departamento"), "nombre": c["nombre"], "tipo": c["tipo"],
            "distrito": f"{c['distrito']} · {c['provincia']}", "familias": c["familias"], "control": c["control"],
            "paros_24m": c["paros_24m"], "sector": m["sectores"].get(c["sector"], {}).get("nombre"),
            "acceso": c["acceso"], "lat": c.get("lat"), "lon": c.get("lon"), "dx": c.get("dx", 0.0),
            "dy": c.get("dy", 0.0)} for c in m["comunidades"]],
            columns=["id", "departamento", "nombre", "tipo", "distrito", "familias", "control", "paros_24m", "sector",
                     "acceso", "lat", "lon", "dx", "dy"]).astype(
            {"id": "object", "departamento": "object", "nombre": "object", "tipo": "object", "distrito": "object",
             "familias": "float", "control": "object", "paros_24m": "float", "sector": "object", "acceso": "object",
             "lat": "float", "lon": "float", "dx": "float", "dy": "float"})
        com = st.data_editor(
            com_base, key=f"{k}_com_{kd}", num_rows="dynamic", hide_index=True, width="stretch",
            column_order=["nombre", "tipo", "distrito", "familias", "control", "paros_24m", "sector", "acceso", "lat",
                          "lon"],
            column_config={
                "nombre": st.column_config.TextColumn("Comunidad", required=True, width="medium"),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=tipos, default=tipos[0]),
                "distrito": st.column_config.SelectboxColumn("Distrito · provincia", options=opciones_d,
                                                             required=True, width="medium"),
                "familias": st.column_config.NumberColumn("Familias", min_value=1, step=1, format="%d", default=100),
                "control": st.column_config.SelectboxColumn("Qué controla", options=controles, default=controles[-1],
                                                            width="medium",
                                                            help="El activo de la operación que la comunidad puede "
                                                                 "bloquear: define qué parte de la mina se detiene."),
                "paros_24m": st.column_config.NumberColumn("Paros 24 m", min_value=0, step=1, format="%d", default=0,
                                                           help="Paralizaciones o bloqueos en los últimos 24 meses."),
                "sector": st.column_config.SelectboxColumn("Sector", options=nombres_s,
                                                           default=nombres_s[0] if nombres_s else None),
                "acceso": st.column_config.SelectboxColumn("Acceso", options=accesos, default="trocha"
                                                           if "trocha" in accesos else accesos[0]),
                "lat": st.column_config.NumberColumn("Latitud", format="%.5f", help="Opcional. Vacío = centro del "
                                                                                     "distrito."),
                "lon": st.column_config.NumberColumn("Longitud", format="%.5f", help="Opcional.")})
        comunidades = []
        for _, r in com.iterrows():
            if not territorio._txt(r["nombre"]) and not territorio._txt(r["distrito"]):
                continue
            dist, _, cprov = territorio._txt(r["distrito"]).partition(" · ")
            comunidades.append({
                "id": r["id"] if isinstance(r["id"], str) else None,
                "departamento": r["departamento"] if isinstance(r["departamento"], str) else None,
                "nombre": r["nombre"], "tipo": r["tipo"], "distrito": dist, "provincia": cprov or prov,
                "familias": r["familias"], "control": r["control"], "paros_24m": r["paros_24m"],
                "sector": por_nombre.get(r["sector"], next((c for c, s in sectores.items() if s["nombre"] == r["sector"]),
                                                           "")),
                "acceso": r["acceso"], "lat": r["lat"], "lon": r["lon"], "dx": r["dx"], "dy": r["dy"]})
        if st.button("🗑️ Quitar esta unidad", key=f"{k}_quitar"):
            quitar = m["id"]
    unidades.append({"id": m["id"], "nombre": nombre, "mineral": mineral, "departamento": dep, "provincia": prov,
                     "centro_distrito": centro, "oficina_provincia": oprov, "oficina_distrito": oficina,
                     "costo_dia_usd": costo, "costo_dia_nota": nota_costo, "fondo_social_anual_usd": fondo,
                     "sectores": sectores, "comunidades": comunidades})

with st.container(border=True):
    st.markdown("**➕ Agregar una unidad**")
    n1, n2, n3, n4 = st.columns([2, 2, 2, 1], vertical_alignment="bottom")
    nueva = n1.text_input("Nombre", key=f"e{v}_nueva", placeholder="Ej.: Unidad Santa Rosa")
    ndep = n2.selectbox("Departamento", deps, key=f"e{v}_nueva_dep")
    nprov = n3.selectbox("Provincia", territorio.provincias(ndep), key=f"e{v}_nueva_prov_{normalizar(ndep)}")
    agregar = n4.button("Agregar", disabled=not nueva.strip(), width="stretch")

actual = territorio.completar({
    "empresa": nombre_emp, "controles": base["controles"], "acceso_horas_extra": base["acceso_horas_extra"],
    "aprobacion": {"tope_terreno_usd": tope,
                   "niveles": [{"rol": r["rol"], "max_usd": None if pd.isna(r["max_usd"]) else r["max_usd"]}
                               for _, r in niv.iterrows()]},
    "minas": unidades})

# Cambios de estructura: se guardan en la base y se rehacen los editores (sin perder lo escrito)
if quitar:
    rehacer(actual | {"minas": [u for u in actual["minas"] if u["id"] != quitar]})
if agregar:
    rehacer(actual | {"minas": actual["minas"] + [
        territorio.unidad_nueva(nueva, ndep, nprov, {u["id"] for u in actual["minas"]})]})
if sectores_cambiaron:
    rehacer(actual)

# --- Vista previa, validacion y aplicar
st.subheader("Revisar y aplicar")
pts = territorio.puntos(actual)
if not pts.empty:
    colores = {"Operación": "#b5532a", "Oficina": "#52514e", "Comunidad": "#2a78d6"}
    st.map(pts.assign(color=pts["tipo"].map(colores), tam=pts["tipo"].map({"Operación": 6000, "Oficina": 4000,
                                                                          "Comunidad": 2500})),
           latitude="lat", longitude="lon", color="color", size="tam", height=320)
    ui.nota("🟠 operación · ⚫ oficina · 🔵 comunidades. Sin coordenadas, cada comunidad va al centro de su distrito.")

errores = territorio.validar(actual)
hay_cambios = territorio.firma(actual) != territorio.firma(activo)
if errores:
    st.error("**Falta corregir antes de aplicar:**\n" + "\n".join(f"- {x}" for x in errores[:12])
             + (f"\n- … y {len(errores) - 12} más" if len(errores) > 12 else ""), icon="✏️")
huerf = territorio.huerfanas(actual) if not errores else {"peticiones": 0, "compromisos": 0}
confirmado = True
if hay_cambios and (huerf["peticiones"] or huerf["compromisos"]):
    st.warning(f"Al aplicar, la bandeja empieza vacía: {huerf['peticiones']} peticiones y {huerf['compromisos']} "
               "compromisos son de comunidades o unidades que ya no están.", icon="🗑️")
    confirmado = st.checkbox("Entendido: empezar con la bandeja vacía", key=f"e{v}_confirmar")
ok = ui.autorizado("emp_clave")
b1, b2, b3, b4 = st.columns(4)
if b1.button("✅ Aplicar cambios", type="primary", width="stretch",
             disabled=bool(errores) or not hay_cambios or not confirmado or not ok):
    with st.spinner("Ubicando comunidades y armando el mapa…"):
        res = territorio.aplicar(actual)
    st.cache_data.clear()
    for clave in ("ficha", "borrador", "registrada", "plan_mina", "reg_mina", "reg_relac", "reg_com"):
        st.session_state.pop(clave, None)
    st.session_state["emp_ok"] = (f"Listo: {res['empresa']} con {res['minas']} unidades y {res['comunidades']} "
                                  "comunidades ya está en uso en toda la app."
                                  + (" La bandeja empezó vacía." if res["vaciada"] else ""))
    rehacer(territorio.perfil_activo())
b2.download_button("⬇️ Descargar en Excel", _excel(territorio.firma(actual)),
                   f"chasqui_{normalizar(actual['empresa']).replace(' ', '_') or 'empresa'}.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
                   help="Tus unidades, sectores, relacionistas y comunidades, más la lista de los distritos del Perú. "
                        "Sirve de respaldo y para volver a cargarlos.")
if b3.button("↩️ Descartar cambios", width="stretch", disabled=not hay_cambios):
    rehacer(activo)
if territorio.es_propia():
    with b4.popover("Volver al demo", width="stretch"):
        st.caption("Borra tu empresa de este servidor y vuelve a la empresa de demostración con sus peticiones de "
                   "ejemplo. Descarga antes tu Excel.")
        if st.button("Sí, volver al demo", disabled=not ok, key=f"e{v}_demo"):
            territorio.volver_al_demo()
            st.cache_data.clear()
            st.session_state["emp_ok"] = "Volviste a la empresa de demostración."
            rehacer(territorio.perfil_activo())
if hay_cambios and not errores:
    st.caption("Hay cambios sin aplicar.")
ui.nota("En la nube gratuita, la app vuelve a la empresa de demostración cada vez que se reinicia: guarda el Excel "
        "para cargar tu empresa de nuevo en un clic. Costos de cada unidad: " +
        " · ".join(f"{u['nombre']} {usd(u['costo_dia_usd'])}/día" for u in actual["minas"] if u["nombre"]) + ".")
