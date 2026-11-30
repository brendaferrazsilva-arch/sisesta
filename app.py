import os
import re
import math
import sqlite3
from datetime import datetime

from flask import Flask, render_template, request, jsonify

# ═══════════════════════════════════════════════════════
#  CONFIGURAÇÃO
# ═══════════════════════════════════════════════════════
app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), 'estacionamento.db')

PRECO_PRIMEIRA_HORA = 10.00
PRECO_HORA_ADICIONAL = 5.00
FMT = '%Y-%m-%d %H:%M:%S'


# ═══════════════════════════════════════════════════════
#  BANCO DE DADOS
# ═══════════════════════════════════════════════════════
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA journal_mode = WAL')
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

    c.execute('''
        CREATE TABLE IF NOT EXISTS veiculos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            placa TEXT UNIQUE NOT NULL,
            marca TEXT,
            modelo TEXT,
            cor TEXT,
            ano INTEGER,
            criado_em TEXT NOT NULL,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE RESTRICT
        )
    ''')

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

    c.execute('CREATE INDEX IF NOT EXISTS idx_clientes_placa   ON clientes(placa)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_clientes_nome    ON clientes(nome)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_veiculos_placa   ON veiculos(placa)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_veiculos_cliente ON veiculos(cliente_id)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_hist_placa      ON historico(placa)')

    c.execute('SELECT COUNT(*) FROM vagas')
    if c.fetchone()[0] == 0:
        for i in range(1, 21):
            c.execute('INSERT INTO vagas (numero) VALUES (?)', (i,))

    conn.commit()
    conn.close()


# ═══════════════════════════════════════════════════════
#  VALIDAÇÕES
# ═══════════════════════════════════════════════════════
RE_PLACA = re.compile(r'^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$')
RE_EMAIL = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')
RE_TELEFONE = re.compile(r'^[0-9]{10,11}$')


def normalizar_placa(placa):
    return (placa or '').strip().upper().replace('-', '').replace(' ', '')


def validar_placa(placa):
    p = normalizar_placa(placa)
    return p if RE_PLACA.match(p) else None


def validar_nome(nome):
    n = (nome or '').strip()
    if len(n) < 3:
        return None, 'Nome deve ter pelo menos 3 caracteres.'
    if len(n) > 120:
        return None, 'Nome muito longo (máximo 120 caracteres).'
    if not re.search(r'[A-Za-zÀ-ÿ]', n):
        return None, 'Nome deve conter letras.'
    return n, None


def validar_telefone(telefone):
    if not telefone:
        return '', None
    digitos = re.sub(r'\D', '', telefone)
    if not digitos:
        return '', None
    if not RE_TELEFONE.match(digitos):
        return None, 'Telefone inválido. Informe DDD + número (10 ou 11 dígitos).'
    return digitos, None


def validar_email(email):
    if not email:
        return '', None
    e = email.strip().lower()
    if len(e) > 150:
        return None, 'E-mail muito longo (máximo 150 caracteres).'
    if not RE_EMAIL.match(e):
        return None, 'E-mail inválido.'
    return e, None


# ═══════════════════════════════════════════════════════
#  REGRAS DE NEGÓCIO
# ═══════════════════════════════════════════════════════
def calcular_valor(hora_entrada_str):
    if not hora_entrada_str:
        return 0.0, 0, 0
    entrada = datetime.strptime(hora_entrada_str, FMT)
    minutos = max(0, int((datetime.now() - entrada).total_seconds() / 60))
    horas = max(1, math.ceil(minutos / 60))
    valor = PRECO_PRIMEIRA_HORA + (horas - 1) * PRECO_HORA_ADICIONAL
    return round(valor, 2), horas, minutos


def vaga_por_numero(conn, numero):
    return conn.execute('SELECT * FROM vagas WHERE numero = ?', (numero,)).fetchone()


def placa_estacionada(conn, placa):
    return conn.execute(
        'SELECT * FROM vagas WHERE placa = ? AND ocupada = 1', (placa,)
    ).fetchone()


def cliente_por_placa(conn, placa):
    return conn.execute('SELECT * FROM clientes WHERE placa = ?', (placa,)).fetchone()


# ═══════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════
def erro(msg, status=400):
    return jsonify({'error': msg}), status


def ok(**kwargs):
    return jsonify({'success': True, **kwargs})


# ═══════════════════════════════════════════════════════
#  PÁGINAS
# ═══════════════════════════════════════════════════════
@app.route('/')
def index():
    return render_template('index.html')


@app.route('/clientes')
def pagina_clientes():
    return render_template('clientes.html')


@app.route('/veiculos')
def pagina_veiculos():
    return render_template('veiculos.html')


# ═══════════════════════════════════════════════════════
#  API — VAGAS
# ═══════════════════════════════════════════════════════
@app.route('/api/vagas')
def api_vagas():
    conn = get_db()
    vagas = conn.execute('SELECT * FROM vagas ORDER BY numero').fetchall()
    conn.close()

    resultado = []
    for v in vagas:
        item = dict(v)
        if v['ocupada']:
            valor, horas, minutos = calcular_valor(v['hora_entrada'])
            item['valor_atual'] = valor
            item['horas'] = horas
            item['minutos'] = minutos
        resultado.append(item)
    return jsonify(resultado)


@app.route('/api/estacionar', methods=['POST'])
def api_estacionar():
    data = request.json or {}
    numero = data.get('numero')
    placa = validar_placa(data.get('placa', ''))

    if not numero:
        return erro('Informe o número da vaga.')
    if not placa:
        return erro('Placa inválida. Use ABC1234 ou ABC1D23.')

    conn = get_db()
    try:
        conn.execute('BEGIN IMMEDIATE')
        vaga = vaga_por_numero(conn, numero)
        if not vaga:
            conn.rollback()
            return erro('Vaga não encontrada.', 404)
        if vaga['ocupada']:
            conn.rollback()
            return erro('Vaga já está ocupada.')

        ja = placa_estacionada(conn, placa)
        if ja:
            conn.rollback()
            return erro(f'Veículo {placa} já está na vaga {ja["numero"]}.')

        hora = datetime.now().strftime(FMT)
        conn.execute(
            'UPDATE vagas SET ocupada=1, placa=?, hora_entrada=? WHERE numero=?',
            (placa, hora, numero),
        )
        conn.commit()
    except sqlite3.Error as e:
        conn.rollback()
        return erro(f'Erro ao estacionar: {e}', 500)
    finally:
        conn.close()

    return ok(message=f'Veículo {placa} estacionado na vaga {numero}.')


@app.route('/api/calcular/<int:numero>')
def api_calcular(numero):
    conn = get_db()
    vaga = vaga_por_numero(conn, numero)
    conn.close()
    if not vaga or not vaga['ocupada']:
        return erro('Vaga livre ou não encontrada.', 404)

    valor, horas, minutos = calcular_valor(vaga['hora_entrada'])
    return jsonify({
        'numero': vaga['numero'],
        'placa': vaga['placa'],
        'hora_entrada': vaga['hora_entrada'],
        'horas': horas,
        'minutos': minutos,
        'valor': valor,
    })


@app.route('/api/sair', methods=['POST'])
def api_sair():
    data = request.json or {}
    numero = data.get('numero')
    if not numero:
        return erro('Informe o número da vaga.')

    conn = get_db()
    try:
        conn.execute('BEGIN IMMEDIATE')
        vaga = vaga_por_numero(conn, numero)
        if not vaga or not vaga['ocupada']:
            conn.rollback()
            return erro('Vaga livre ou não encontrada.', 404)

        placa = vaga['placa']
        entrada = vaga['hora_entrada']
        valor, horas, minutos = calcular_valor(entrada)
        saida = datetime.now().strftime(FMT)

        cli = cliente_por_placa(conn, placa)
        cliente_id = cli['id'] if cli else None

        conn.execute(
            '''INSERT INTO historico
               (vaga_numero, placa, cliente_id, hora_entrada, hora_saida,
                minutos, horas_cobradas, valor_pago)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (numero, placa, cliente_id, entrada, saida, minutos, horas, valor),
        )
        conn.execute(
            'UPDATE vagas SET ocupada=0, placa=NULL, hora_entrada=NULL WHERE numero=?',
            (numero,),
        )
        conn.commit()
    except sqlite3.Error as e:
        conn.rollback()
        return erro(f'Erro ao registrar saída: {e}', 500)
    finally:
        conn.close()

    return ok(
        message=f'Veículo {placa} liberado da vaga {numero}.',
        placa=placa,
        valor=valor,
        horas=horas,
        minutos=minutos,
    )


@app.route('/api/buscar')
def api_buscar_vaga():
    placa = validar_placa(request.args.get('placa', ''))
    if not placa:
        return erro('Placa inválida.')
    conn = get_db()
    vaga = placa_estacionada(conn, placa)
    conn.close()
    if vaga:
        return jsonify(dict(vaga))
    return erro('Veículo não está estacionado.', 404)


# ═══════════════════════════════════════════════════════
#  API — HISTÓRICO
# ═══════════════════════════════════════════════════════
@app.route('/api/historico')
def api_historico():
    placa = request.args.get('placa', '').strip().upper()
    try:
        limite = min(int(request.args.get('limite', 100)), 500)
    except ValueError:
        limite = 100

    conn = get_db()
    if placa:
        rows = conn.execute(
            'SELECT * FROM historico WHERE placa LIKE ? ORDER BY id DESC LIMIT ?',
            (f'%{placa}%', limite),
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM historico ORDER BY id DESC LIMIT ?', (limite,)
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ═══════════════════════════════════════════════════════
#  API — CLIENTES
# ═══════════════════════════════════════════════════════
@app.route('/api/clientes', methods=['GET'])
def api_listar_clientes():
    busca = request.args.get('busca', '').strip()
    conn = get_db()
    if busca:
        like = f'%{busca}%'
        rows = conn.execute(
            '''SELECT * FROM clientes
               WHERE nome LIKE ? COLLATE NOCASE
                  OR placa LIKE ? COLLATE NOCASE
                  OR telefone LIKE ?
               ORDER BY nome COLLATE NOCASE''',
            (like, like, like),
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM clientes ORDER BY nome COLLATE NOCASE'
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route('/api/clientes', methods=['POST'])
def api_cadastrar_cliente():
    data = request.json or {}

    nome, err = validar_nome(data.get('nome', ''))
    if err:
        return erro(err)

    placa = validar_placa(data.get('placa', ''))
    if not placa:
        return erro('Placa inválida. Use ABC1234 ou ABC1D23.')

    telefone, err = validar_telefone(data.get('telefone', ''))
    if err:
        return erro(err)

    email, err = validar_email(data.get('email', ''))
    if err:
        return erro(err)

    observacoes = (data.get('observacoes') or '').strip()[:500]

    conn = get_db()
    try:
        existe = conn.execute(
            'SELECT id FROM clientes WHERE placa = ?', (placa,)
        ).fetchone()
        if existe:
            return erro(f'Já existe um cliente com a placa {placa}.')

        conn.execute(
            '''INSERT INTO clientes
               (nome, placa, telefone, email, observacoes, criado_em)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (nome, placa, telefone, email, observacoes,
             datetime.now().strftime(FMT)),
        )
        conn.commit()
        novo = conn.execute(
            'SELECT * FROM clientes WHERE placa = ?', (placa,)
        ).fetchone()
    except sqlite3.IntegrityError:
        return erro(f'Já existe um cliente com a placa {placa}.')
    finally:
        conn.close()

    return jsonify({'success': True, 'cliente': dict(novo)}), 201


@app.route('/api/clientes/<int:cid>', methods=['PUT'])
def api_atualizar_cliente(cid):
    data = request.json or {}
    conn = get_db()
    try:
        atual = conn.execute(
            'SELECT * FROM clientes WHERE id = ?', (cid,)
        ).fetchone()
        if not atual:
            return erro('Cliente não encontrado.', 404)

        if 'nome' in data:
            nome, err = validar_nome(data['nome'])
            if err:
                return erro(err)
        else:
            nome = atual['nome']

        if 'placa' in data:
            nova_placa = validar_placa(data['placa'])
            if not nova_placa:
                return erro('Placa inválida. Use ABC1234 ou ABC1D23.')

            if nova_placa != atual['placa']:
                vaga_atual = placa_estacionada(conn, atual['placa'])
                if vaga_atual:
                    return erro(
                        f'Não é possível alterar a placa: o veículo {atual["placa"]} '
                        f'está estacionado na vaga {vaga_atual["numero"]}. '
                        'Registre a saída antes de alterar.'
                    )
                dup = conn.execute(
                    'SELECT id FROM clientes WHERE placa = ? AND id != ?',
                    (nova_placa, cid),
                ).fetchone()
                if dup:
                    return erro(f'Placa {nova_placa} já pertence a outro cliente.')
            placa = nova_placa
        else:
            placa = atual['placa']

        if 'telefone' in data:
            telefone, err = validar_telefone(data['telefone'])
            if err:
                return erro(err)
        else:
            telefone = atual['telefone']

        if 'email' in data:
            email, err = validar_email(data['email'])
            if err:
                return erro(err)
        else:
            email = atual['email']

        observacoes = (data.get('observacoes', atual['observacoes']) or '').strip()[:500]

        try:
            conn.execute(
                '''UPDATE clientes
                   SET nome=?, placa=?, telefone=?, email=?, observacoes=?
                   WHERE id=?''',
                (nome, placa, telefone, email, observacoes, cid),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return erro(f'Placa {placa} já pertence a outro cliente.')

        atualizado = conn.execute(
            'SELECT * FROM clientes WHERE id = ?', (cid,)
        ).fetchone()
    finally:
        conn.close()

    return ok(cliente=dict(atualizado))


@app.route('/api/clientes/<int:cid>', methods=['DELETE'])
def api_remover_cliente(cid):
    conn = get_db()
    try:
        atual = conn.execute(
            'SELECT * FROM clientes WHERE id = ?', (cid,)
        ).fetchone()
        if not atual:
            return erro('Cliente não encontrado.', 404)

        vaga = placa_estacionada(conn, atual['placa'])
        if vaga:
            return erro(
                f'Não é possível excluir: o veículo {atual["placa"]} '
                f'está estacionado na vaga {vaga["numero"]}. '
                'Registre a saída antes de excluir o cliente.'
            )

        tem_veiculos = conn.execute(
            'SELECT COUNT(*) FROM veiculos WHERE cliente_id = ?', (cid,)
        ).fetchone()[0]
        if tem_veiculos:
            return erro(
                f'Não é possível excluir: o cliente possui {tem_veiculos} '
                f'veículo(s) cadastrado(s). Exclua os veículos primeiro.'
            )

        conn.execute('DELETE FROM clientes WHERE id = ?', (cid,))
        conn.commit()
    finally:
        conn.close()

    return ok(message='Cliente removido.')


@app.route('/api/clientes/placa/<placa>')
def api_cliente_por_placa(placa):
    p = validar_placa(placa)
    if not p:
        return erro('Placa inválida.')
    conn = get_db()
    row = cliente_por_placa(conn, p)
    conn.close()
    if row:
        return jsonify(dict(row))
    return erro('Cliente não encontrado.', 404)


# ═══════════════════════════════════════════════════════
#  API — VEÍCULOS
# ═══════════════════════════════════════════════════════
def _veiculo_com_cliente(conn, vid):
    return conn.execute(
        '''SELECT v.*, c.nome AS cliente_nome
           FROM veiculos v
           LEFT JOIN clientes c ON c.id = v.cliente_id
           WHERE v.id = ?''',
        (vid,),
    ).fetchone()


@app.route('/api/veiculos', methods=['GET'])
def api_listar_veiculos():
    busca = request.args.get('busca', '').strip()
    conn = get_db()
    if busca:
        like = f'%{busca}%'
        rows = conn.execute(
            '''SELECT v.*, c.nome AS cliente_nome
               FROM veiculos v
               LEFT JOIN clientes c ON c.id = v.cliente_id
               WHERE v.placa   LIKE ? COLLATE NOCASE
                  OR v.marca   LIKE ? COLLATE NOCASE
                  OR v.modelo  LIKE ? COLLATE NOCASE
                  OR c.nome    LIKE ? COLLATE NOCASE
               ORDER BY v.placa COLLATE NOCASE''',
            (like, like, like, like),
        ).fetchall()
    else:
        rows = conn.execute(
            '''SELECT v.*, c.nome AS cliente_nome
               FROM veiculos v
               LEFT JOIN clientes c ON c.id = v.cliente_id
               ORDER BY v.placa COLLATE NOCASE'''
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route('/api/veiculos', methods=['POST'])
def api_cadastrar_veiculo():
    data = request.json or {}

    cliente_id = data.get('cliente_id')
    if not cliente_id:
        return erro('Selecione o cliente proprietário do veículo.')

    placa = validar_placa(data.get('placa', ''))
    if not placa:
        return erro('Placa inválida. Use ABC1234 ou ABC1D23.')

    marca = (data.get('marca') or '').strip()[:40]
    modelo = (data.get('modelo') or '').strip()[:60]
    cor = (data.get('cor') or '').strip()[:30]

    ano = None
    if data.get('ano') not in (None, '', 0):
        try:
            ano = int(data['ano'])
            if ano < 1900 or ano > datetime.now().year + 1:
                return erro('Ano inválido.')
        except (TypeError, ValueError):
            return erro('Ano inválido.')

    conn = get_db()
    try:
        if not conn.execute('SELECT id FROM clientes WHERE id = ?', (cliente_id,)).fetchone():
            return erro('Cliente não encontrado.', 404)

        if conn.execute('SELECT id FROM veiculos WHERE placa = ?', (placa,)).fetchone():
            return erro(f'Já existe um veículo com a placa {placa}.')

        conn.execute(
            '''INSERT INTO veiculos
               (cliente_id, placa, marca, modelo, cor, ano, criado_em)
               VALUES (?, ?, ?, ?, ?, ?, ?)''',
            (cliente_id, placa, marca, modelo, cor, ano,
             datetime.now().strftime(FMT)),
        )
        conn.commit()
        novo_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        novo = _veiculo_com_cliente(conn, novo_id)
    except sqlite3.IntegrityError:
        return erro(f'Já existe um veículo com a placa {placa}.')
    finally:
        conn.close()

    return jsonify({'success': True, 'veiculo': dict(novo)}), 201


@app.route('/api/veiculos/<int:vid>', methods=['PUT'])
def api_atualizar_veiculo(vid):
    data = request.json or {}
    conn = get_db()
    try:
        atual = conn.execute('SELECT * FROM veiculos WHERE id = ?', (vid,)).fetchone()
        if not atual:
            return erro('Veículo não encontrado.', 404)

        cliente_id = data.get('cliente_id', atual['cliente_id'])
        if not conn.execute('SELECT id FROM clientes WHERE id = ?', (cliente_id,)).fetchone():
            return erro('Cliente não encontrado.', 404)

        if 'placa' in data:
            nova = validar_placa(data['placa'])
            if not nova:
                return erro('Placa inválida. Use ABC1234 ou ABC1D23.')

            if nova != atual['placa']:
                vaga = placa_estacionada(conn, atual['placa'])
                if vaga:
                    return erro(
                        f'Não é possível alterar a placa: o veículo {atual["placa"]} '
                        f'está estacionado na vaga {vaga["numero"]}. '
                        'Registre a saída antes de alterar.'
                    )
                if conn.execute(
                    'SELECT id FROM veiculos WHERE placa = ? AND id != ?',
                    (nova, vid),
                ).fetchone():
                    return erro(f'Placa {nova} já pertence a outro veículo.')
            placa = nova
        else:
            placa = atual['placa']

        marca = (data.get('marca', atual['marca']) or '').strip()[:40]
        modelo = (data.get('modelo', atual['modelo']) or '').strip()[:60]
        cor = (data.get('cor', atual['cor']) or '').strip()[:30]

        ano = atual['ano']
        if 'ano' in data:
            if data['ano'] in (None, '', 0):
                ano = None
            else:
                try:
                    ano = int(data['ano'])
                    if ano < 1900 or ano > datetime.now().year + 1:
                        return erro('Ano inválido.')
                except (TypeError, ValueError):
                    return erro('Ano inválido.')

        try:
            conn.execute(
                '''UPDATE veiculos
                   SET cliente_id=?, placa=?, marca=?, modelo=?, cor=?, ano=?
                   WHERE id=?''',
                (cliente_id, placa, marca, modelo, cor, ano, vid),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return erro(f'Placa {placa} já pertence a outro veículo.')

        atualizado = _veiculo_com_cliente(conn, vid)
    finally:
        conn.close()

    return ok(veiculo=dict(atualizado))


@app.route('/api/veiculos/<int:vid>', methods=['DELETE'])
def api_remover_veiculo(vid):
    conn = get_db()
    try:
        atual = conn.execute('SELECT * FROM veiculos WHERE id = ?', (vid,)).fetchone()
        if not atual:
            return erro('Veículo não encontrado.', 404)

        vaga = placa_estacionada(conn, atual['placa'])
        if vaga:
            return erro(
                f'Não é possível excluir: o veículo {atual["placa"]} '
                f'está estacionado na vaga {vaga["numero"]}. '
                'Registre a saída antes de excluir.'
            )

        conn.execute('DELETE FROM veiculos WHERE id = ?', (vid,))
        conn.commit()
    finally:
        conn.close()

    return ok(message='Veículo removido.')


@app.route('/api/veiculos/cliente/<int:cid>')
def api_veiculos_do_cliente(cid):
    conn = get_db()
    rows = conn.execute(
        'SELECT * FROM veiculos WHERE cliente_id = ? ORDER BY placa',
        (cid,),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ═══════════════════════════════════════════════════════
#  INICIALIZAÇÃO
# ═══════════════════════════════════════════════════════
init_db()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)