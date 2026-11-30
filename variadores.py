import re

RE_PLACA = re.compile(r'^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$')
RE_EMAIL = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')
RE_TELEFONE = re.compile(r'^[0-9]{10,11}$')  # apenas dígitos, DDD + número


def normalizar_placa(placa: str) -> str:
    return (placa or '').strip().upper().replace('-', '').replace(' ', '')


def validar_placa(placa: str):
    """Retorna a placa normalizada ou None se inválida."""
    p = normalizar_placa(placa)
    return p if RE_PLACA.match(p) else None


def validar_nome(nome: str):
    """Retorna (nome_limpo, erro)."""
    n = (nome or '').strip()
    if len(n) < 3:
        return None, 'Nome deve ter pelo menos 3 caracteres.'
    if len(n) > 120:
        return None, 'Nome muito longo (máximo 120 caracteres).'
    if not re.search(r'[A-Za-zÀ-ÿ]', n):
        return None, 'Nome deve conter letras.'
    return n, None


def validar_telefone(telefone: str):
    """Aceita vazio. Normaliza para só dígitos. Retorna (valor, erro)."""
    if not telefone:
        return '', None
    digitos = re.sub(r'\D', '', telefone)
    if not digitos:
        return '', None
    if not RE_TELEFONE.match(digitos):
        return None, 'Telefone inválido. Informe DDD + número (10 ou 11 dígitos).'
    return digitos, None


def validar_email(email: str):
    """Aceita vazio. Retorna (valor, erro)."""
    if not email:
        return '', None
    e = email.strip().lower()
    if len(e) > 150:
        return None, 'E-mail muito longo (máximo 150 caracteres).'
    if not RE_EMAIL.match(e):
        return None, 'E-mail inválido.'
    return e, None