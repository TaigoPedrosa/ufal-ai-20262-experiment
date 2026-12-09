from tutor_ai.utils.numbers import extrair_numeros


def test_extrair_numeros_por_extenso_compostos_retorna_valor():
    assert [n.valor for n in extrair_numeros("cento e oitenta páginas")] == [180.0]


def test_extrair_numeros_marca_numero_negado():
    numeros = extrair_numeros("o aumento não é 12, né? acho que é 15")
    assert [(n.valor, n.negado) for n in numeros] == [(12.0, True), (15.0, False)]


def test_extrair_numeros_separador_brasileiro_retorna_milhar_e_decimal():
    assert [n.valor for n in extrair_numeros("1.000 e 2,5")] == [1000.0, 2.5]
