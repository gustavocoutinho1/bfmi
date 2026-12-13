from src.agente.limite import COOLDOWN, MAX_TENTATIVAS, PUNICAO, Limitador


def test_cooldown_e_punicao():
    t = [0.0]
    lim = Limitador(relogio=lambda: t[0])
    assert lim.tentar("a") == 0
    assert COOLDOWN[0] - 1 <= lim.tentar("a") <= COOLDOWN[1]
    assert lim.tentar("b") == 0  # cada visitante tem o próprio limite
    for _ in range(MAX_TENTATIVAS - 2):
        lim.tentar("a")
    assert lim.tentar("a") == PUNICAO  # 10ª tentativa no cooldown
    t[0] = PUNICAO - 1
    assert lim.tentar("a") > 0
    t[0] = PUNICAO
    assert lim.tentar("a") == 0
