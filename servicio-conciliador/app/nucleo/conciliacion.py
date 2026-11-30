# -*- coding: utf-8 -*-
"""app/nucleo/conciliacion.py

Motor de conciliacion (funciones puras, sin base de datos).

Cruza los movimientos de la empresa con los del banco en tres niveles:

  Nivel 1: la referencia (comprobante) coincide en ambos lados (cruce 1:1 o
           cruce agrupado N:1 cuando varias ventas comparten una misma boleta
           de deposito cuya suma coincide exactamente con el deposito bancario).
  Nivel 2: mismo monto y fechas a no mas de 3 dias.
  Nivel 3: la descripcion comparte palabras y el monto difiere menos del 5 %.

Lo que no cruza no se fuerza: se clasifica por tipo de diferencia, que es
lo que el informe del auditor muestra:

  en_empresa_no_banco: la empresa vendio y el banco no acredito.
  en_banco_no_empresa: el banco registro algo que la empresa no tiene.
  monto_distinto:      existe contrapartida parecida pero el monto difiere.
  fuera_de_ventana:    mismo monto con fechas demasiado lejanas.
  referencia_distinta: misma referencia con datos que no cuadran.

Cada movimiento se cruza como maximo una vez, con el primer candidato y en
el mejor nivel posible: el sistema nunca inventa coincidencias.
"""
from datetime import date


PALABRAS_NO_SIGNIFICATIVAS = {
    "A", "AL", "CON", "DE", "DEL", "EL", "EN", "LA", "LAS", "LOS",
    "PARA", "POR", "UN", "UNA", "Y",
}

NIVELES = {1: "Referencia exacta", 2: "Monto y fecha cercana",
           3: "Descripcion y monto aproximado"}

TIPOS_DIFERENCIA = {
    "en_empresa_no_banco": "En la empresa, no en el banco",
    "en_banco_no_empresa": "En el banco, no en la empresa",
    "monto_distinto": "Monto distinto",
    "fuera_de_ventana": "Fuera de la ventana de fechas",
    "referencia_distinta": "Referencia con datos que no cuadran",
}


def _dias(a, b):
    return abs((date(*[int(x) for x in a.split("-")]) -
                date(*[int(x) for x in b.split("-")])).days)


def _tokens(texto):
    return {palabra for palabra in (texto or "").upper().split()
            if len(palabra) > 2 and palabra not in PALABRAS_NO_SIGNIFICATIVAS}


def _nivel3(empresa, banco):
    # Si ambas partes declaran la misma referencia pero los datos no son
    # idénticos, se trata de una diferencia documental (por ejemplo, una
    # comisión POS) y nunca debe ocultarse como coincidencia aproximada.
    if not _referencias_aproximables(empresa, banco):
        return False
    if not empresa["descripcion"] or not banco["descripcion"]:
        return False
    if not (_tokens(empresa["descripcion"]) & _tokens(banco["descripcion"])):
        return False
    return (_dias(empresa["fecha"], banco["fecha"]) <= 3 and
            abs(empresa["monto"] - banco["monto"]) <= abs(empresa["monto"]) * 0.05)


def _referencia_normalizada(movimiento):
    return (movimiento.get("referencia") or "").strip().upper()


def _referencia_igual(empresa, banco):
    referencia = _referencia_normalizada(empresa)
    return referencia and referencia == _referencia_normalizada(banco)


def _referencias_aproximables(empresa, banco):
    """Los cruces aproximados cubren datos sin referencia, no comprobantes
    distintos. Si ambos lados informan códigos diferentes, deben quedar como
    diferencia documental para revisión humana.
    """
    referencia_empresa = (empresa.get("referencia") or "").strip()
    referencia_banco = (banco.get("referencia") or "").strip()
    return not referencia_empresa or not referencia_banco


def _agregar_pares(empresa, banco, usados, con_par, pares, nivel, coincide):
    """Agrega un nivel completo antes de pasar al siguiente criterio.

    Aplicar todos los cruces por referencia antes de los cruces aproximados
    evita que el orden de las filas cambie el resultado.
    """
    for i, movimiento_empresa in enumerate(empresa):
        if con_par[i]:
            continue
        for j, movimiento_banco in enumerate(banco):
            if j not in usados and coincide(movimiento_empresa, movimiento_banco):
                pares.append((movimiento_empresa, movimiento_banco, nivel))
                usados.add(j)
                con_par[i] = True
                break


def _agregar_pares_agrupados_n1(empresa, banco, usados, con_par, pares):
    """Cruce agrupado N:1 por referencia exacta (Nivel 1).

    Cuando N >= 2 movimientos pendientes de la empresa comparten la misma
    referencia no vacia (por ejemplo, 5 ventas en efectivo depositadas con
    una misma boleta) y la suma exacta de sus montos iguala a un movimiento
    bancario pendiente con esa misma referencia, se concilian en bloque.
    Si la suma no coincide exactamente, no se fuerza el cruce y quedan como
    pendientes para revision del auditor.
    """
    por_referencia = {}
    for i, movimiento_empresa in enumerate(empresa):
        if con_par[i]:
            continue
        referencia = _referencia_normalizada(movimiento_empresa)
        if referencia:
            por_referencia.setdefault(referencia, []).append(i)

    for j, movimiento_banco in enumerate(banco):
        if j in usados:
            continue
        referencia = _referencia_normalizada(movimiento_banco)
        if not referencia:
            continue
        indices = por_referencia.get(referencia)
        if not indices or len(indices) < 2:
            continue
        if any(con_par[i] for i in indices):
            continue
        if sum(empresa[i]["monto"] for i in indices) == movimiento_banco["monto"]:
            for i in indices:
                pares.append((empresa[i], movimiento_banco, 1))
                con_par[i] = True
            usados.add(j)


def conciliar(empresa, banco):
    """Devuelve (pares, pendientes_empresa, pendientes_banco)."""
    usados = set()
    pares = []
    con_par = [False] * len(empresa)
    _agregar_pares(empresa, banco, usados, con_par, pares, 1,
                   lambda e, b: _referencia_igual(e, b) and e["monto"] == b["monto"])
    _agregar_pares_agrupados_n1(empresa, banco, usados, con_par, pares)
    _agregar_pares(empresa, banco, usados, con_par, pares, 2,
                   lambda e, b: _referencias_aproximables(e, b) and
                   e["monto"] == b["monto"] and
                   _dias(e["fecha"], b["fecha"]) <= 3)
    _agregar_pares(empresa, banco, usados, con_par, pares, 3, _nivel3)
    pendientes_empresa = [m for i, m in enumerate(empresa) if not con_par[i]]
    pendientes_banco = [m for j, m in enumerate(banco) if j not in usados]
    return pares, pendientes_empresa, pendientes_banco


def formatear_monto(monto):
    return "{:,}".format(monto).replace(",", ".")


def clasificar_pendiente(movimiento, otros):
    """Devuelve (tipo_diferencia, motivo) para un movimiento sin contrapartida.

    Recorre las contrapartidas posibles y describe el caso mas cercano a un
    cruce; si no hay nada parecido, la diferencia es de existencia (esta en
    un lado y no en el otro).
    """
    if not otros:
        return None, "no se recibieron movimientos del otro lado"

    mismo_monto_lejano = None
    mismo_dia = None
    descripcion_cercana = None
    for otro in otros:
        if _referencia_igual(movimiento, otro):
            return ("referencia_distinta",
                    "la referencia %s coincide, pero el monto o la fecha no cuadran"
                    % movimiento["referencia"])
        igual = movimiento["monto"] == otro["monto"]
        dias = _dias(movimiento["fecha"], otro["fecha"])
        diferencia = abs(movimiento["monto"] - otro["monto"])
        comunes = _tokens(movimiento["descripcion"]) & _tokens(otro["descripcion"])
        dentro_pct = diferencia <= abs(movimiento["monto"]) * 0.05
        if igual and dias <= 3:
            return ("referencia_distinta",
                    "hay una contrapartida con el mismo monto y fecha cercana "
                    "(%s el %s) pero no se cruzo" % (formatear_monto(otro["monto"]),
                                                     otro["fecha"]))
        if igual and (mismo_monto_lejano is None or dias < mismo_monto_lejano[0]):
            mismo_monto_lejano = (dias, otro)
            continue
        if dias == 0 and (mismo_dia is None or diferencia < mismo_dia[0]):
            mismo_dia = (diferencia, otro)
            continue
        if comunes and not dentro_pct and (
                descripcion_cercana is None or diferencia < descripcion_cercana[0]):
            descripcion_cercana = (diferencia, otro)

    if mismo_monto_lejano:
        dias, otro = mismo_monto_lejano
        return ("fuera_de_ventana",
                "existe una operacion con el mismo monto (%s) pero su fecha esta "
                "a %d dias (maximo permitido: 3)"
                % (formatear_monto(movimiento["monto"]), dias))
    if descripcion_cercana or mismo_dia:
        _, otro = descripcion_cercana or mismo_dia
        return ("monto_distinto",
                "existe una operacion parecida pero el monto difiere (%s vs %s)"
                % (formatear_monto(movimiento["monto"]), formatear_monto(otro["monto"])))
    return (None, "no se encontro contrapartida parecida en el otro lado")
