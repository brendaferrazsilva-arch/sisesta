from datetime import datetime
import math

from database import get_db

# ─── Tarifas ────────────────────────────────────────────
PRECO_PRIMEIRA_HORA = 10.00
PRECO_HORA_ADICIONAL = 5.00

FMT = '%Y-%m-%d %H:%M:%S'


def calcular_valor(hora_entrada_str: str):
    """Retorna (valor, horas_cobradas, minutos_totais). Cobrança mínima: 1h."""
    if not hora_entrada_str:
        return 0.0, 0, 0
    entrada = datetime.strptime(hora_entrada_str, FMT)
    minutos = max(0, int((datetime.now() - entrada).total_seconds() / 60))
    horas = max(1, math.ceil(minutos / 60))
    valor = PRECO_PRIMEIRA_HORA + (horas - 1) * PRECO_HORA_ADICIONAL
    return round(valor, 2), horas, minutos


def vaga_por_numero(conn, numero):
    return conn.execute('SELECT * FROM vagas WHERE numero = ?', (numero,)).fetchone()


def placa_estacionada(conn, placa: str):
    """Retorna a vaga onde a placa está, ou None."""
    return conn.execute(
        'SELECT * FROM vagas WHERE placa = ? AND ocupada = 1', (placa,)
    ).fetchone()


def cliente_por_placa(conn, placa: str):
    return conn.execute('SELECT * FROM clientes WHERE placa = ?', (placa,)).fetchone()