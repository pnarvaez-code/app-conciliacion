# -*- coding: utf-8 -*-
"""tests/test_conciliacion.py

Pruebas del motor de conciliacion (funciones puras): niveles de cruce y
clasificacion de diferencias. Se ejecuta con:
    python -m tests.test_conciliacion
"""
from app.nucleo import conciliacion
from app import carga
from app.nucleo import sellos


def _movimiento(fecha, monto, referencia="", descripcion=""):
    return {"fecha": fecha, "monto": monto, "referencia": referencia,
            "descripcion": descripcion}


def main():
    # Nivel 1: referencia exacta.
    empresa = [_movimiento("2026-09-01", 151000, "FV-4001", "VENTA TARJETA")]
    banco = [_movimiento("2026-09-01", 151000, "FV-4001", "COBRO TARJETA")]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa, banco)
    assert len(pares) == 1 and pares[0][2] == 1 and not pend_e and not pend_b
    print("Nivel 1 (referencia exacta): correcto")

    # Nivel 1 agrupado N:1: 5 ventas en efectivo de Gs. 100.000 con misma
    # boleta de deposito (DEP-EF-001) contra 1 deposito bancario de Gs. 500.000.
    empresa_n1 = [
        _movimiento("2026-11-30", 100000, "DEP-EF-001", "VENTA EFECTIVO MOSTRADOR 01"),
        _movimiento("2026-11-30", 100000, "DEP-EF-001", "VENTA EFECTIVO MOSTRADOR 02"),
        _movimiento("2026-11-30", 100000, "DEP-EF-001", "VENTA EFECTIVO MOSTRADOR 03"),
        _movimiento("2026-11-30", 100000, "DEP-EF-001", "VENTA EFECTIVO MOSTRADOR 04"),
        _movimiento("2026-11-30", 100000, "DEP-EF-001", "VENTA EFECTIVO MOSTRADOR 05"),
    ]
    banco_n1 = [
        _movimiento("2026-11-30", 500000, "DEP-EF-001", "DEPOSITO EFECTIVO CONSOLIDADO"),
    ]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa_n1, banco_n1)
    assert len(pares) == 5 and all(p[2] == 1 for p in pares)
    assert not pend_e and not pend_b
    print("Nivel 1 agrupado N:1 (5 x 100.000 = 500.000): correcto")

    # Nivel 1 agrupado N:1 con suma distinta: NO debe forzarse el cruce
    # (ej. se depositaron Gs. 400.000 en lugar de Gs. 500.000).
    banco_n1_incompleto = [
        _movimiento("2026-11-30", 400000, "DEP-EF-001", "DEPOSITO EFECTIVO INCOMPLETO"),
    ]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa_n1, banco_n1_incompleto)
    assert not pares and len(pend_e) == 5 and len(pend_b) == 1
    tipo, _ = conciliacion.clasificar_pendiente(pend_e[0], banco_n1_incompleto)
    assert tipo == "referencia_distinta"
    print("Nivel 1 agrupado N:1 con diferencia de suma: rechazado y marcado como pendiente")

    # Nivel 2: mismo monto, fechas a un dia.
    empresa = [_movimiento("2026-09-01", 745000, "", "VENTA EFECTIVO")]
    banco = [_movimiento("2026-09-02", 745000, "", "DEPOSITO EFECTIVO")]
    pares, _, _ = conciliacion.conciliar(empresa, banco)
    assert len(pares) == 1 and pares[0][2] == 2
    print("Nivel 2 (monto y fecha cercana): correcto")

    # Nivel 3: descripcion parecida y comision del 2 %.
    empresa = [_movimiento("2026-09-01", 1350000, "", "VENTA POR TRANSFERENCIA BANCARIA")]
    banco = [_movimiento("2026-09-03", 1323000, "", "ABONO POR TRANSFERENCIA")]
    pares, _, _ = conciliacion.conciliar(empresa, banco)
    assert len(pares) == 1 and pares[0][2] == 3
    print("Nivel 3 (descripcion y monto aproximado): correcto")

    # Los niveles se priorizan globalmente: una coincidencia aproximada no
    # puede consumir un comprobante que otra fila identifica exactamente.
    empresa = [_movimiento("2026-09-01", 100, "", "VENTA"),
               _movimiento("2026-09-01", 100, "R-1", "VENTA")]
    banco = [_movimiento("2026-09-01", 100, "R-1", "COBRO")]
    pares, pend_e, _ = conciliacion.conciliar(empresa, banco)
    assert len(pares) == 1 and pares[0][2] == 1 and pend_e[0]["referencia"] == ""
    print("Prioridad global de referencia: correcto")

    # Una referencia igual con datos distintos no es una conciliacion exitosa.
    empresa = [_movimiento("2026-09-01", 100000, "R-2", "VENTA POS")]
    banco = [_movimiento("2026-09-01", 98000, "R-2", "ABONO POS")]
    pares, pend_e, _ = conciliacion.conciliar(empresa, banco)
    tipo, _ = conciliacion.clasificar_pendiente(pend_e[0], banco)
    assert not pares and tipo == "referencia_distinta"
    print("Referencia con datos distintos: detectada")

    # Referencias no vacías y distintas nunca deben ocultarse mediante los
    # niveles aproximados, aunque monto, fecha o descripción se parezcan.
    empresa = [_movimiento("2026-09-01", 100000, "FV-10", "VENTA POS")]
    banco = [_movimiento("2026-09-01", 100000, "OP-99", "VENTA POS")]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa, banco)
    assert not pares and pend_e and pend_b
    print("Referencias distintas: excluidas de cruces aproximados")

    # El nivel 3 requiere fecha cercana y palabras significativas.
    empresa = [_movimiento("2026-09-01", 100, "", "PAGO DE VENTA")]
    banco = [_movimiento("2025-01-01", 99, "", "COMISION DE CUENTA")]
    assert not conciliacion.conciliar(empresa, banco)[0]
    print("Nivel 3: evita coincidencias lejanas o genericas")

    # Diferencia: en la empresa y no en el banco.
    empresa = [_movimiento("2026-09-01", 812345, "", "VENTA LOCAL")]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa, [])
    tipo, motivo = conciliacion.clasificar_pendiente(pend_e[0], [])
    assert tipo is None
    tipo = tipo or "en_empresa_no_banco"
    assert tipo == "en_empresa_no_banco"
    assert pend_e and not pares
    print("Diferencia por existencia: correcto")

    # Diferencia por monto distinto el mismo dia.
    empresa = [_movimiento("2026-09-01", 500000, "", "VENTA LOCAL")]
    banco = [_movimiento("2026-09-01", 430000, "", "DEPOSITO EFECTIVO")]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa, banco)
    tipo, motivo = conciliacion.clasificar_pendiente(pend_e[0], banco)
    assert tipo == "monto_distinto", (tipo, motivo)
    assert "430.000" in motivo and "500.000" in motivo
    print("Diferencia por monto distinto: correcto")

    # Diferencia por fecha fuera de la ventana: mismo monto, fechas lejanas y
    # descripciones sin palabras en comun (si compartieran palabras, el nivel 3
    # los cruzaria por aproximacion, que es su regla).
    empresa = [_movimiento("2026-09-01", 745000, "", "VENTA EFECTIVO")]
    banco = [_movimiento("2026-09-15", 745000, "", "CREDITO VARIOS")]
    pares, pend_e, pend_b = conciliacion.conciliar(empresa, banco)
    assert not pares, pares
    tipo, motivo = conciliacion.clasificar_pendiente(pend_e[0], banco)
    assert tipo == "fuera_de_ventana", (tipo, motivo)
    assert "14 dias" in motivo
    print("Diferencia por ventana de fechas: correcto")

    ventas = """fecha;monto;referencia;descripcion
2026-09-01;151000;FV-4001;VENTA TARJETA
2026-09-01;222000;;VENTA EFECTIVO
2026-09-01;293000;;VENTA TRANSFERENCIA BANCARIA
"""
    extracto = """fecha;monto;referencia;descripcion
2026-09-01;151000;FV-4001;COBRO TARJETA
2026-09-02;222000;;DEPOSITO EFECTIVO
2026-09-03;287140;;ABONO TRANSFERENCIA
"""
    movimientos_empresa, _ = carga.leer("ventas.csv", ventas)
    movimientos_banco, _ = carga.leer("banco.csv", extracto)
    pares, _, _ = conciliacion.conciliar(movimientos_empresa, movimientos_banco)
    assert [nivel for _, _, nivel in pares] == [1, 2, 3]
    print("Escenario exitoso: niveles 1, 2 y 3 correctos")

    # Los archivos de los emisores pueden traer fecha DD/MM/AAAA y referencias
    # vacías: se normalizan a ISO y se cruzan por monto y fecha (nivel 2).
    pyme_sin_referencia = "01/09/2026;250000;;VENTA EFECTIVO\n"
    banco_sin_referencia = "02/09/2026;250000;;DEPOSITO EFECTIVO\n"
    caso2_empresa, _ = carga.leer("caso2_pyme_sin_referencia.csv",
                                  pyme_sin_referencia)
    caso2_banco, _ = carga.leer("caso2_banco_sin_referencia.csv",
                                banco_sin_referencia)
    pares, _, _ = conciliacion.conciliar(caso2_empresa, caso2_banco)
    assert caso2_empresa[0]["fecha"] == "2026-09-01"
    assert caso2_banco[0]["fecha"] == "2026-09-02"
    assert len(pares) == 1 and pares[0][2] == 2
    print("Caso sin referencia: fecha normalizada y cruce nivel 2 correcto")

    # Los emisores usan CSV estándar: separadores y saltos dentro de un campo
    # viajan entre comillas y deben conservarse al recibir el archivo.
    csv_citado = ('fecha;monto;referencia;descripcion\n'
                  '2026-09-01;100;"R;1";"VENTA; LOCAL"\n'
                  '2026-09-02;200;;"DEPOSITO EN\nEFECTIVO"\n')
    citados, _ = carga.leer("campos_citados.csv", csv_citado)
    assert citados[0]["referencia"] == "R;1"
    assert citados[0]["descripcion"] == "VENTA; LOCAL"
    assert citados[1]["descripcion"] == "DEPOSITO EN\nEFECTIVO"
    print("CSV citado: separadores y saltos preservados")

    bloque = sellos.construir_bloque(
        1, "BANCO", "E-2026-09-01-01", "banco-2026-09-01.csv",
        movimientos_banco, sellos.huella_archivo(extracto),
        "0" * 64, 1, "2026-09-01T00:00:00+00:00")
    adulterado = list(movimientos_banco)
    adulterado[2] = dict(adulterado[2], monto=999999)
    problemas = sellos.verificar_movimientos(bloque, adulterado)
    assert any("movimiento #3" in problema for problema in problemas)
    print("Escenario adulterado: movimiento #3 identificado")

    excel = "fecha;monto;referencia;descripcion\n45236;151.000;FV-4001;COBRO\n"
    try:
        carga.leer("extracto_tocado_por_excel.csv", excel)
    except ValueError as error:
        assert "linea 2" in str(error)
        print("Escenario Excel: formato corrupto detectado en linea 2")
    else:
        raise AssertionError("el formato corrupto de Excel debio rechazarse")

    try:
        carga.leer("extracto_comas.csv",
                   "fecha,monto,referencia,descripcion\n"
                   "2026-09-01,151000,FV-4001,COBRO\n")
    except ValueError as error:
        assert "separador CSV invalido" in str(error)
        print("Escenario CSV separado por comas: rechazado")
    else:
        raise AssertionError("el CSV separado por comas debio rechazarse")

    try:
        carga.leer("archivo.txt", "fecha;monto;referencia;descripcion\n"
                   "2026-09-01;100;R-1;COBRO\n")
    except ValueError as error:
        assert "formato no soportado" in str(error)
    else:
        raise AssertionError("una extension no permitida debio rechazarse")

    for fecha in ("20260901", "2026-W36-2"):
        try:
            carga.leer("fecha_invalida.csv", "fecha;monto;referencia;descripcion\n"
                       "%s;100;;COBRO\n" % fecha)
        except ValueError:
            pass
        else:
            raise AssertionError("la fecha invalida debio rechazarse: %s" % fecha)
    print("Fechas inválidas: rechazadas")

    print("Pruebas del motor de conciliacion: todas correctas.")


if __name__ == "__main__":
    main()
