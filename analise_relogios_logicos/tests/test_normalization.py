from relogio_logico.normalization import normalize_month, normalize_installation


def test_normalize_month_numeric_float():
    assert normalize_month(9.0)[1] == 9


def test_installation_keeps_numeric_identifier_as_string():
    assert normalize_installation(123456) == "123456"
