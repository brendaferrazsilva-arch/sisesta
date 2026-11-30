import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'estacionamento.db')


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA journal_mode = WAL')  # melhora concorrência
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS vagas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero INTEGER UNIQUE NOT NULL,
            ocupada INTEGER DEFAULT 0,
            placa TEXT,
            hora_entrada TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            placa TEXT UNIQUE NOT NULL,
            telefone TEXT,
            email TEXT,
            observacoes TEXT,
            criado_em TEXT NOT NULL
        )
    ''')

    # Histórico completo de permanências — necessário para auditoria
    c.execute('''
        CREATE TABLE IF NOT EXISTS historico (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vaga_numero INTEGER NOT NULL,
            placa TEXT NOT NULL,
            cliente_id INTEGER,
            hora_entrada TEXT NOT NULL,
            hora_saida TEXT NOT NULL,
            minutos INTEGER NOT NULL,
            horas_cobradas INTEGER NOT NULL,
            valor_pago REAL NOT NULL,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE SET NULL
        )
    ''')

    c.execute('CREATE INDEX IF NOT EXISTS idx_clientes_placa ON clientes(placa)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_clientes_nome  ON clientes(nome)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_hist_placa     ON historico(placa)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_hist_entrada   ON historico(hora_entrada)')

    c.execute('SELECT COUNT(*) FROM vagas')
    if c.fetchone()[0] == 0:
        for i in range(1, 21):
            c.execute('INSERT INTO vagas (numero) VALUES (?)', (i,))

    conn.commit()
    conn.close()