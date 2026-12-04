from relogio_logico.engine import RuleEngine


def row(inst, phase, dig, month, ml, note, reading, reader="IA0"):
    return [inst, phase, dig, month, ml, note, reading, reader]


def test_regular_counter_rollover_is_liberar(make_frame):
    df = make_frame([
        row("1001", "MONOFASE", 4, "09", "01", "", 9990),
        row("1001", "MONOFASE", 4, "10", "01", "", 12),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "LIBERAR"
    assert audit.iloc[0]["Consumo Último"] == 22


def test_c161_dig5_reconstructs_subsequent_reading(make_frame):
    df = make_frame([
        row("2001", "MONOFASE", 5, "06", "01", "", 9350),
        row("2001", "MONOFASE", 5, "07", "01", "", 9600),
        row("2001", "MONOFASE", 5, "08", "01", "", 9849),
        row("2001", "MONOFASE", 5, "09", "01", "C161", 10098),
        row("2001", "MONOFASE", 5, "10", "01", "", 337),
    ])
    _, audit = RuleEngine().classify_all(df)
    result = audit.iloc[0]
    assert result["Caso"] == "C161"
    assert result["Leitura Estimada"] == 10337


def test_c161_dig4_is_manual(make_frame):
    df = make_frame([
        row("2002", "MONOFASE", 4, "09", "01", "C161", 100),
        row("2002", "MONOFASE", 4, "10", "01", "", 200),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "TRATAMENTO MANUAL"


def test_p111_once_and_repeated(make_frame):
    one = make_frame([
        row("3001", "MONOFASE", 5, "09", "01", "P111", 1000),
        row("3001", "MONOFASE", 5, "10", "01", "", 1200),
    ])
    _, audit_one = RuleEngine().classify_all(one)
    assert audit_one.iloc[0]["Caso"] == "ESTIMAR P111"

    repeated = make_frame([
        row("3002", "MONOFASE", 5, "08", "01", "P111", 800),
        row("3002", "MONOFASE", 5, "09", "01", "P111", 1000),
        row("3002", "MONOFASE", 5, "10", "01", "", 1200),
    ])
    _, audit_repeated = RuleEngine().classify_all(repeated)
    assert audit_repeated.iloc[0]["Caso"] == "TRATAMENTO MANUAL"


def test_ml03_without_later_ml06_is_manual(make_frame):
    df = make_frame([
        row("4001", "BIFASE", 5, "08", "01", "", 1000),
        row("4001", "BIFASE", 5, "09", "03", "", 1100),
        row("4001", "BIFASE", 5, "10", "01", "", 1200),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "TRATAMENTO MANUAL"
    assert audit.iloc[0]["Regra Aplicada"] == "ML03_SEM_ML06"


def test_estimated_month_between_true_readings_is_refat_1m(make_frame):
    df = make_frame([
        row("5001", "MONOFASE", 5, "08", "01", "", 1000),
        row("5001", "MONOFASE", 5, "09", "01", "P120", 1200),
        row("5001", "MONOFASE", 5, "10", "01", "", 1500),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "REFAT 1M"


def test_tl34_from_reliable_readings(make_frame):
    df = make_frame([
        row("6001", "MONOFASE", 5, "08", "01", "", 1000),
        row("6001", "MONOFASE", 5, "09", "01", "", 1010),
        row("6001", "MONOFASE", 5, "10", "01", "", 1040),
        row("6001", "MONOFASE", 5, "11", "01", "", 1070),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "TL34"


def test_unknown_case_falls_back_to_manual(make_frame):
    df = make_frame([
        row("7001", "TRIFASE", 6, "08", "01", "", 1000),
        row("7001", "TRIFASE", 6, "09", "01", "", 2000),
        row("7001", "TRIFASE", 6, "10", "01", "", 5000),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "TRATAMENTO MANUAL"
    assert audit.iloc[0]["Regra Aplicada"] == "CONSUMO_IMPLAUSÍVEL"


def test_ml22_has_precedence(make_frame):
    df = make_frame([
        row("8001", "BIFASE", 5, "08", "01", "", 1000),
        row("8001", "BIFASE", 5, "09", "22", "", 1200),
        row("8001", "BIFASE", 5, "10", "01", "", 1400),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "IGUALAR ML22"


def test_v100_uses_ml10_same_month_and_does_not_create_estimated_gap(make_frame):
    df = make_frame([
        row("9001", "MONOFASE", 5, "08", "01", "", 1000),
        row("9001", "MONOFASE", 5, "09", "01", "V100", 7777),
        row("9001", "MONOFASE", 5, "09", "10", "", 1200),
        row("9001", "MONOFASE", 5, "10", "01", "", 1400),
        row("9001", "MONOFASE", 5, "11", "01", "", 1600),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "LIBERAR"


def test_ml01_after_ml21_is_manual(make_frame):
    df = make_frame([
        row("9101", "MONOFASE", 5, "08", "21", "", 1000),
        row("9101", "MONOFASE", 5, "09", "01", "", 1200),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "TRATAMENTO MANUAL"
    assert audit.iloc[0]["Regra Aplicada"] == "ML01_APÓS_ML21"


def test_ml01_after_ml11_is_pos_ml11(make_frame):
    df = make_frame([
        row("9102", "MONOFASE", 5, "08", "11", "", 1000),
        row("9102", "MONOFASE", 5, "09", "01", "", 1200),
    ])
    _, audit = RuleEngine().classify_all(df)
    assert audit.iloc[0]["Caso"] == "PÓS ML11"
