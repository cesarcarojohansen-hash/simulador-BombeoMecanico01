import math
from dataclasses import dataclass
from typing import Dict, List
import matplotlib.pyplot as plt
import numpy as np
import streamlit as st


st.set_page_config(
    page_title="Simulador SRP — Diseño de Bombeo Mecánico",
    page_icon="🛢️",
    layout="wide",
)


@dataclass
class DatosPozo:
    tipo_unidad: str
    profundidad_bomba_ft: float
    nivel_dinamico_ft: float
    gravedad_especifica_liq: float
    diametro_varilla_in: float
    resistencia_traccion_psi: float
    factor_servicio: float
    diametro_bomba_in: float
    carrera_superficie_in: float
    spm: float
    eficiencia_volumetrica: float


# Catálogo orientativo de unidades (Nombre, Carga máx vástago [lb], Torque máx [in-lb], Carrera máx [in], factor torque)
UNIDADES_CATALOGO = [
    ("C-160D-173-86 (Convencional)", 17300, 160000, 86, 0.48),
    ("C-228D-213-100 (Convencional)", 21300, 228000, 100, 0.48),
    ("M-228D-256-120 (Mark II)", 25600, 228000, 120, 0.36),
    ("C-320D-256-120 (Convencional)", 25600, 320000, 120, 0.48),
    ("M-320D-305-144 (Mark II)", 30500, 320000, 144, 0.36),
    ("A-456D-305-144 (Air Balanced)", 30500, 456000, 144, 0.42),
    ("C-456D-305-144 (Convencional)", 30500, 456000, 144, 0.48),
    ("M-640D-365-168 (Mark II)", 36500, 640000, 168, 0.36),
    ("C-640D-365-168 (Convencional)", 36500, 640000, 168, 0.48),
]


def factor_por_tipo_unidad(tipo: str) -> float:
    """Factor efectivo orientativo según geometría de unidad."""
    if "Mark II" in tipo:
        return 0.36
    if "Air Balanced" in tipo or "Neumática" in tipo:
        return 0.42
    return 0.48


def calcular_bombeo_mecanico(d: DatosPozo) -> Dict:
    # 1. Bomba de profundidad
    f_fluid_lb = 0.34 * d.nivel_dinamico_ft * (d.diametro_bomba_in ** 2) * d.gravedad_especifica_liq
    peso_varilla_aire_lb = 0.342 * (d.diametro_varilla_in ** 2) * d.profundidad_bomba_ft
    factor_flotacion = max(0.5, 1.0 - 0.128 * d.gravedad_especifica_liq)
    peso_varilla_flotado_lb = peso_varilla_aire_lb * factor_flotacion

    frecuencia_natural_spm = 245000.0 / max(d.profundidad_bomba_ft, 1.0)
    relacion_vel = d.spm / frecuencia_natural_spm
    factor_dinamico = 1.0 + 0.45 * (relacion_vel ** 2)

    # 2. Cargas en superficie (PPRL y MPRL)
    pprl_lb = peso_varilla_flotado_lb * factor_dinamico + f_fluid_lb
    mprl_lb = max(0.0, peso_varilla_flotado_lb * (2.0 - factor_dinamico))

    # 3. Torque en caja reductora
    rango_carga_lb = max(pprl_lb - mprl_lb, 0.0)
    factor_torque = factor_por_tipo_unidad(d.tipo_unidad)
    torque_pico_in_lb = rango_carga_lb * (d.carrera_superficie_in / 2.0) * factor_torque
    torque_pico_lb_ft = torque_pico_in_lb / 12.0

    # Filtramos catálogo si el usuario eligió un tipo específico o evaluamos todas
    candidatas = [
        u for u in UNIDADES_CATALOGO
        if (d.tipo_unidad == "Cualquiera (Automática)" or d.tipo_unidad in u[0])
        and u[1] >= pprl_lb
        and u[2] >= torque_pico_in_lb
        and u[3] >= d.carrera_superficie_in
    ]
    unidad_sugerida = candidatas[0][0] if candidatas else "Fuera de rango estándar (revisar diseño)"

    # 4. Sarta de varillas y Goodman modificado
    area_varilla_in2 = math.pi * ((d.diametro_varilla_in / 2.0) ** 2)
    s_max_psi = pprl_lb / area_varilla_in2
    s_min_psi = mprl_lb / area_varilla_in2

    s_adm_psi = ((d.resistencia_traccion_psi / 4.0) + 0.5625 * s_min_psi) * d.factor_servicio
    denominador = max(s_adm_psi - s_min_psi, 1.0)
    porcentaje_goodman = ((s_max_psi - s_min_psi) / denominador) * 100.0
    goodman_ok = porcentaje_goodman <= 100.0

    # 5. Caudal
    desplazamiento_teorico_bpd = 0.1166 * (d.diametro_bomba_in ** 2) * d.carrera_superficie_in * d.spm
    caudal_estimado_bpd = desplazamiento_teorico_bpd * d.eficiencia_volumetrica
    caudal_estimado_m3d = caudal_estimado_bpd * 0.158987

    # 6. Carta dinamométrica simulada
    carta_pos_in: List[float] = []
    carta_carga_lb: List[float] = []
    n_puntos = 120
    for i in range(n_puntos + 1):
        ang = (2.0 * math.pi * i) / n_puntos
        pos = (d.carrera_superficie_in / 2.0) * (1.0 - math.cos(ang))
        if math.sin(ang) >= 0:
            carga = pprl_lb - 0.12 * rango_carga_lb * (1.0 - math.sin(ang))
        else:
            carga = mprl_lb + 0.12 * rango_carga_lb * (1.0 + math.sin(ang))
        carta_pos_in.append(pos)
        carta_carga_lb.append(carga)

    return {
        "pprl_lb": pprl_lb,
        "mprl_lb": mprl_lb,
        "torque_pico_in_lb": torque_pico_in_lb,
        "torque_pico_lb_ft": torque_pico_lb_ft,
        "unidad_sugerida": unidad_sugerida,
        "s_max_psi": s_max_psi,
        "s_min_psi": s_min_psi,
        "s_adm_psi": s_adm_psi,
        "porcentaje_goodman": porcentaje_goodman,
        "goodman_ok": goodman_ok,
        "carga_fluido_fo_lb": f_fluid_lb,
        "peso_varilla_flotado_lb": peso_varilla_flotado_lb,
        "caudal_teorico_bpd": desplazamiento_teorico_bpd,
        "caudal_estimado_bpd": caudal_estimado_bpd,
        "caudal_estimado_m3d": caudal_estimado_m3d,
        "pos_in": np.array(carta_pos_in),
        "carga_lb": np.array(carta_carga_lb),
    }


def armar_figuras(d: DatosPozo, res: Dict):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    # Carta dinamométrica
    ax1.plot(res["pos_in"], res["carga_lb"], color="#1f77b4", lw=2.2, label="Carta en superficie")
    ax1.axhline(res["pprl_lb"], color="#d62728", ls="--", lw=1.2, label=f"PPRL ({res['pprl_lb']:,.0f} lb)")
    ax1.axhline(res["mprl_lb"], color="#2ca02c", ls="--", lw=1.2, label=f"MPRL ({res['mprl_lb']:,.0f} lb)")
    ax1.set_title("Carta Dinamométrica")
    ax1.set_xlabel("Posición vástago pulido [in]")
    ax1.set_ylabel("Carga [lb]")
    ax1.grid(True, ls=":", alpha=0.6)
    ax1.legend(fontsize=8)

    # Goodman modificado
    s_min = res["s_min_psi"]
    s_max = res["s_max_psi"]
    s_adm = res["s_adm_psi"]
    max_x = max(s_min * 1.4, d.resistencia_traccion_psi * 0.35, 10000.0)
    x_vals = np.linspace(0.0, max_x, 200)
    y_adm = ((d.resistencia_traccion_psi / 4.0) + 0.5625 * x_vals) * d.factor_servicio

    ax2.plot(x_vals, y_adm, color="#d62728", lw=2.2, label=f"Límite Goodman (SF={d.factor_servicio})")
    ax2.plot(x_vals, x_vals, color="#7f7f7f", ls="-.", lw=1.2, label="S_max = S_min")
    ax2.scatter([s_min], [s_max], color="#2ca02c" if res["goodman_ok"] else "#d62728", s=80, zorder=5,
                label=f"Pozo ({res['porcentaje_goodman']:.1f}%)")
    ax2.scatter([s_min], [s_adm], color="#ff7f0e", marker="x", s=70, zorder=5,
                label=f"S_adm = {s_adm:,.0f} psi")
    ax2.set_xlim(0, max_x)
    ax2.set_ylim(0, max(y_adm.max(), s_max * 1.2) * 1.05)
    ax2.set_title("Diagrama de Goodman Modificado")
    ax2.set_xlabel("Tensión mínima S_min [psi]")
    ax2.set_ylabel("Tensión máxima S_max [psi]")
    ax2.grid(True, ls=":", alpha=0.6)
    ax2.legend(fontsize=8)

    plt.tight_layout()
    return fig


st.title("🛢️ Diseño de Bombeo Mecánico (SRP) — Herramienta Abierta")
st.caption("Ingresá los parámetros del pozo y del aparejo para estimar unidad, torque, Goodman, caudal y cartas.")

# CUADRITO DE INICIO (Formulario de entrada)
with st.form("form_pozo"):
    st.subheader("1. Datos de entrada del pozo y equipo")
    c1, c2, c3 = st.columns(3)

    with c1:
        tipo_unidad = st.selectbox(
            "Geometría / tipo de unidad",
            ["Cualquiera (Automática)", "Convencional", "Mark II", "Air Balanced"],
        )
        prof_bomba = st.number_input("Profundidad de bomba [ft]", min_value=200.0, max_value=20000.0, value=4500.0, step=100.0)
        nivel_din = st.number_input("Nivel dinámico de fluido [ft]", min_value=50.0, max_value=20000.0, value=3200.0, step=100.0)
        sg_liq = st.number_input("Gravedad específica líquido (SG)", min_value=0.50, max_value=1.50, value=0.92, step=0.01)

    with c2:
        d_varilla = st.number_input("Diámetro de varilla [in]", min_value=0.50, max_value=1.50, value=0.875, step=0.125)
        uts_psi = st.number_input("Resistencia a tracción varilla UTS [psi]", min_value=50000.0, max_value=180000.0, value=115000.0, step=5000.0)
        sf = st.number_input("Factor de servicio (SF)", min_value=0.50, max_value=1.10, value=0.90, step=0.05)

    with c3:
        d_bomba = st.number_input("Diámetro de bomba [in]", min_value=1.00, max_value=5.00, value=1.75, step=0.25)
        carrera_in = st.number_input("Carrera en superficie [in]", min_value=12.0, max_value=240.0, value=100.0, step=4.0)
        spm = st.number_input("Golpes por minuto (SPM)", min_value=1.0, max_value=30.0, value=10.0, step=0.5)
        ef_vol = st.number_input("Eficiencia volumétrica (0 a 1)", min_value=0.10, max_value=1.00, value=0.78, step=0.02)

    calcular = st.form_submit_button("Calcular diseño de bombeo")

datos = DatosPozo(
    tipo_unidad=tipo_unidad,
    profundidad_bomba_ft=prof_bomba,
    nivel_dinamico_ft=nivel_din,
    gravedad_especifica_liq=sg_liq,
    diametro_varilla_in=d_varilla,
    resistencia_traccion_psi=uts_psi,
    factor_servicio=sf,
    diametro_bomba_in=d_bomba,
    carrera_superficie_in=carrera_in,
    spm=spm,
    eficiencia_volumetrica=ef_vol,
)

res = calcular_bombeo_mecanico(datos)

st.divider()
st.subheader("2. Resultados del sistema")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Unidad sugerida", res["unidad_sugerida"])
m2.metric("Torque pico caja", f"{res['torque_pico_lb_ft']:,.0f} lb-ft", f"{res['torque_pico_in_lb']:,.0f} in-lb")
m3.metric(
    "Goodman sarta",
    f"{res['porcentaje_goodman']:.1f}%",
    "DENTRO DE LÍMITE (<= 100%)" if res["goodman_ok"] else "EXCEDIDO (> 100%)",
)
m4.metric("Caudal estimado", f"{res['caudal_estimado_bpd']:.1f} bbl/d", f"{res['caudal_estimado_m3d']:.1f} m³/d")

d1, d2 = st.columns(2)
with d1:
    st.markdown("**Superficie y bomba de subsuelo**")
    st.write(f"- **PPRL:** {res['pprl_lb']:,.0f} lb | **MPRL:** {res['mprl_lb']:,.0f} lb")
    st.write(f"- **Carga de fluido (Fo):** {res['carga_fluido_fo_lb']:,.0f} lb")
    st.write(f"- **Peso flotado de varillas:** {res['peso_varilla_flotado_lb']:,.0f} lb")
    st.write(f"- **Caudal teórico (100% EV):** {res['caudal_teorico_bpd']:.1f} bbl/d")

with d2:
    st.markdown("**Detalle de tensiones (Goodman)**")
    st.write(f"- **Tensión máxima (S_max):** {res['s_max_psi']:,.0f} psi")
    st.write(f"- **Tensión mínima (S_min):** {res['s_min_psi']:,.0f} psi")
    st.write(f"- **Tensión admisible (S_adm):** {res['s_adm_psi']:,.0f} psi")
    if res["goodman_ok"]:
        st.success("La sarta trabaja dentro del límite de Goodman modificado.")
    else:
        st.error("La sarta supera el 100% de Goodman: considerá subir diámetro de varilla o bajar carga.")

st.divider()
st.subheader("3. Carta dinamométrica y diagrama de Goodman")
fig = armar_figuras(datos, res)
st.pyplot(fig)
