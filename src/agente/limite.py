"""Limite de requisições de IA por visitante: cooldown após cada chamada e punição para spam."""
import math
import random
import threading
import time

COOLDOWN = (30, 45)    # segundos de espera após cada requisição liberada
MAX_TENTATIVAS = 10    # tentativas durante o cooldown que disparam a punição
PUNICAO = 180          # 3 minutos
MAX_VISITANTES = 10_000


class Limitador:
    def __init__(self, relogio=time.monotonic):
        self._estado = {}  # visitante -> (instante em que libera, tentativas no cooldown)
        self._lock = threading.Lock()  # sessões do Streamlit rodam em threads diferentes
        self._relogio = relogio

    def tentar(self, visitante: str) -> int:
        """0 = liberado (e inicia o cooldown); >0 = segundos que ainda faltam."""
        with self._lock:
            agora = self._relogio()
            if len(self._estado) > MAX_VISITANTES:  # evita crescer sem limite com IPs novos
                self._estado = {k: v for k, v in self._estado.items() if v[0] > agora}
            libera, tentativas = self._estado.get(visitante, (0.0, 0))
            if agora >= libera:
                self._estado[visitante] = (agora + random.uniform(*COOLDOWN), 0)
                return 0
            tentativas += 1
            if tentativas >= MAX_TENTATIVAS:
                libera, tentativas = agora + PUNICAO, 0
            self._estado[visitante] = (libera, tentativas)
            return math.ceil(libera - agora)
