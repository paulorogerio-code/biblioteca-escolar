"""Biblioteca da escola: empréstimo de livros sem caderno.

Controle local, em Python e SQLite, para a biblioteca escolar:
cadastro de livros e alunos, empréstimo com prazo, devolução,
renovação, fila de espera, alerta de atrasados e relatório de leitura.

Regras do empréstimo:
- não empresta se não houver exemplar livre;
- aluno com livro atrasado em aberto não pega outro;
- prazo padrão de 7 dias, renovável uma vez;
- renovação só se ninguém estiver na fila de espera do título;
- devolução libera o exemplar e avisa quem é o próximo da fila.

Dado real de aluno nunca vai para o GitHub. Aqui só código e
exemplo fictício. O banco local (biblioteca.db) fica na máquina
da escola e está no .gitignore.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

PRAZO_PADRAO_DIAS = 7
BANCO_PADRAO = "biblioteca.db"


class ErroBiblioteca(Exception):
    """Erro de regra de empréstimo, mostrado ao usuário sem traceback."""


def conectar(caminho: str | Path) -> sqlite3.Connection:
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    criar_tabelas(conexao)
    return conexao


def criar_tabelas(conexao: sqlite3.Connection) -> None:
    conexao.executescript(
        """
        CREATE TABLE IF NOT EXISTS livro (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT NOT NULL UNIQUE,
            titulo TEXT NOT NULL,
            autor TEXT NOT NULL,
            categoria TEXT NOT NULL,
            exemplares INTEGER NOT NULL CHECK (exemplares >= 0)
        );

        CREATE TABLE IF NOT EXISTS aluno (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            turma TEXT NOT NULL,
            UNIQUE (nome, turma)
        );

        CREATE TABLE IF NOT EXISTS emprestimo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            livro_id INTEGER NOT NULL REFERENCES livro(id),
            aluno_id INTEGER NOT NULL REFERENCES aluno(id),
            data_saida TEXT NOT NULL,
            data_prazo TEXT NOT NULL,
            data_devolucao TEXT,
            renovacoes INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS espera (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            livro_id INTEGER NOT NULL REFERENCES livro(id),
            aluno_id INTEGER NOT NULL REFERENCES aluno(id),
            data_pedido TEXT NOT NULL,
            UNIQUE (livro_id, aluno_id)
        );
        """
    )
    conexao.commit()


def cadastrar_livro(conexao, codigo, titulo, autor, categoria, exemplares):
    if exemplares < 0:
        raise ErroBiblioteca("Quantidade de exemplares não pode ser negativa.")
    try:
        cursor = conexao.execute(
            "INSERT INTO livro (codigo, titulo, autor, categoria, exemplares)"
            " VALUES (?, ?, ?, ?, ?)",
            (codigo.strip(), titulo.strip(), autor.strip(), categoria.strip(), exemplares),
        )
    except sqlite3.IntegrityError:
        raise ErroBiblioteca(f"Já existe livro com o código {codigo}.") from None
    conexao.commit()
    return cursor.lastrowid


def cadastrar_aluno(conexao, nome, turma):
    try:
        cursor = conexao.execute(
            "INSERT INTO aluno (nome, turma) VALUES (?, ?)",
            (nome.strip(), turma.strip()),
        )
    except sqlite3.IntegrityError:
        raise ErroBiblioteca(f"{nome} da turma {turma} já está cadastrado.") from None
    conexao.commit()
    return cursor.lastrowid


def _livro_por_codigo(conexao, codigo):
    livro = conexao.execute(
        "SELECT * FROM livro WHERE codigo = ?", (codigo.strip(),)
    ).fetchone()
    if livro is None:
        raise ErroBiblioteca(f"Livro com código {codigo} não encontrado.")
    return livro


def _aluno_por_nome(conexao, nome, turma):
    aluno = conexao.execute(
        "SELECT * FROM aluno WHERE nome = ? AND turma = ?",
        (nome.strip(), turma.strip()),
    ).fetchone()
    if aluno is None:
        raise ErroBiblioteca(f"Aluno {nome} da turma {turma} não cadastrado.")
    return aluno


def exemplares_livres(conexao, livro_id):
    livro = conexao.execute(
        "SELECT exemplares FROM livro WHERE id = ?", (livro_id,)
    ).fetchone()
    emprestados = conexao.execute(
        "SELECT COUNT(*) AS total FROM emprestimo"
        " WHERE livro_id = ? AND data_devolucao IS NULL",
        (livro_id,),
    ).fetchone()["total"]
    return livro["exemplares"] - emprestados


def aluno_tem_atraso(conexao, aluno_id, hoje):
    linha = conexao.execute(
        "SELECT COUNT(*) AS total FROM emprestimo"
        " WHERE aluno_id = ? AND data_devolucao IS NULL AND data_prazo < ?",
        (aluno_id, hoje.isoformat()),
    ).fetchone()
    return linha["total"] > 0


def emprestar(conexao, codigo, nome, turma, hoje=None, prazo_dias=PRAZO_PADRAO_DIAS):
    hoje = hoje or date.today()
    livro = _livro_por_codigo(conexao, codigo)
    aluno = _aluno_por_nome(conexao, nome, turma)

    if aluno_tem_atraso(conexao, aluno["id"], hoje):
        raise ErroBiblioteca(
            f"{nome} tem livro atrasado em aberto. Devolve primeiro, depois empresta outro."
        )
    if exemplares_livres(conexao, livro["id"]) <= 0:
        raise ErroBiblioteca(
            f"Sem exemplar livre de '{livro['titulo']}'. Coloque o aluno na fila de espera."
        )

    prazo = hoje + timedelta(days=prazo_dias)
    cursor = conexao.execute(
        "INSERT INTO emprestimo (livro_id, aluno_id, data_saida, data_prazo)"
        " VALUES (?, ?, ?, ?)",
        (livro["id"], aluno["id"], hoje.isoformat(), prazo.isoformat()),
    )
    # Se o aluno estava na fila deste título, sai da fila ao pegar o livro.
    conexao.execute(
        "DELETE FROM espera WHERE livro_id = ? AND aluno_id = ?",
        (livro["id"], aluno["id"]),
    )
    conexao.commit()
    return cursor.lastrowid, prazo


def devolver(conexao, codigo, nome, turma, hoje=None):
    hoje = hoje or date.today()
    livro = _livro_por_codigo(conexao, codigo)
    aluno = _aluno_por_nome(conexao, nome, turma)
    emprestimo = conexao.execute(
        "SELECT * FROM emprestimo WHERE livro_id = ? AND aluno_id = ?"
        " AND data_devolucao IS NULL ORDER BY data_saida LIMIT 1",
        (livro["id"], aluno["id"]),
    ).fetchone()
    if emprestimo is None:
        raise ErroBiblioteca(f"{nome} não tem '{livro['titulo']}' emprestado em aberto.")

    conexao.execute(
        "UPDATE emprestimo SET data_devolucao = ? WHERE id = ?",
        (hoje.isoformat(), emprestimo["id"]),
    )
    conexao.commit()

    proximo = conexao.execute(
        "SELECT a.nome, a.turma FROM espera e JOIN aluno a ON a.id = e.aluno_id"
        " WHERE e.livro_id = ? ORDER BY e.data_pedido, e.id LIMIT 1",
        (livro["id"],),
    ).fetchone()
    atraso = max(0, (hoje - date.fromisoformat(emprestimo["data_prazo"])).days)
    return atraso, proximo


def renovar(conexao, codigo, nome, turma, hoje=None, prazo_dias=PRAZO_PADRAO_DIAS):
    hoje = hoje or date.today()
    livro = _livro_por_codigo(conexao, codigo)
    aluno = _aluno_por_nome(conexao, nome, turma)
    emprestimo = conexao.execute(
        "SELECT * FROM emprestimo WHERE livro_id = ? AND aluno_id = ?"
        " AND data_devolucao IS NULL ORDER BY data_saida LIMIT 1",
        (livro["id"], aluno["id"]),
    ).fetchone()
    if emprestimo is None:
        raise ErroBiblioteca(f"{nome} não tem '{livro['titulo']}' emprestado em aberto.")
    if emprestimo["renovacoes"] >= 1:
        raise ErroBiblioteca("Este empréstimo já foi renovado uma vez. Precisa devolver.")
    fila = conexao.execute(
        "SELECT COUNT(*) AS total FROM espera WHERE livro_id = ?", (livro["id"],)
    ).fetchone()["total"]
    if fila > 0:
        raise ErroBiblioteca(
            "Tem aluno na fila de espera deste título. Não renova, devolve para o próximo."
        )

    novo_prazo = hoje + timedelta(days=prazo_dias)
    conexao.execute(
        "UPDATE emprestimo SET data_prazo = ?, renovacoes = renovacoes + 1 WHERE id = ?",
        (novo_prazo.isoformat(), emprestimo["id"]),
    )
    conexao.commit()
    return novo_prazo


def entrar_na_fila(conexao, codigo, nome, turma, hoje=None):
    hoje = hoje or date.today()
    livro = _livro_por_codigo(conexao, codigo)
    aluno = _aluno_por_nome(conexao, nome, turma)
    if exemplares_livres(conexao, livro["id"]) > 0:
        raise ErroBiblioteca(
            f"Tem exemplar livre de '{livro['titulo']}'. Empresta direto, sem fila."
        )
    try:
        conexao.execute(
            "INSERT INTO espera (livro_id, aluno_id, data_pedido) VALUES (?, ?, ?)",
            (livro["id"], aluno["id"], hoje.isoformat()),
        )
    except sqlite3.IntegrityError:
        raise ErroBiblioteca(f"{nome} já está na fila deste título.") from None
    conexao.commit()
    posicao = conexao.execute(
        "SELECT COUNT(*) AS total FROM espera WHERE livro_id = ?", (livro["id"],)
    ).fetchone()["total"]
    return posicao


def buscar(conexao, termo):
    padrao = f"%{termo.strip()}%"
    return conexao.execute(
        "SELECT * FROM livro WHERE titulo LIKE ? OR autor LIKE ? OR categoria LIKE ?"
        " ORDER BY titulo",
        (padrao, padrao, padrao),
    ).fetchall()


def atrasados(conexao, hoje=None):
    hoje = hoje or date.today()
    return conexao.execute(
        "SELECT a.nome, a.turma, l.titulo, e.data_prazo"
        " FROM emprestimo e"
        " JOIN aluno a ON a.id = e.aluno_id"
        " JOIN livro l ON l.id = e.livro_id"
        " WHERE e.data_devolucao IS NULL AND e.data_prazo < ?"
        " ORDER BY e.data_prazo",
        (hoje.isoformat(),),
    ).fetchall()


def relatorio(conexao, hoje=None):
    hoje = hoje or date.today()
    linhas = []
    total_livros = conexao.execute("SELECT COUNT(*) AS t FROM livro").fetchone()["t"]
    total_exemplares = conexao.execute(
        "SELECT COALESCE(SUM(exemplares), 0) AS t FROM livro"
    ).fetchone()["t"]
    em_aberto = conexao.execute(
        "SELECT COUNT(*) AS t FROM emprestimo WHERE data_devolucao IS NULL"
    ).fetchone()["t"]
    total_emprestimos = conexao.execute(
        "SELECT COUNT(*) AS t FROM emprestimo"
    ).fetchone()["t"]
    linhas.append(f"Títulos cadastrados: {total_livros} ({total_exemplares} exemplares)")
    linhas.append(f"Empréstimos em aberto: {em_aberto} de {total_emprestimos} no total")

    linhas.append("")
    linhas.append("Livros mais emprestados:")
    mais = conexao.execute(
        "SELECT l.titulo, COUNT(*) AS vezes FROM emprestimo e"
        " JOIN livro l ON l.id = e.livro_id GROUP BY l.id"
        " ORDER BY vezes DESC, l.titulo LIMIT 5"
    ).fetchall()
    if mais:
        for item in mais:
            linhas.append(f"- {item['titulo']}: {item['vezes']} empréstimo(s)")
    else:
        linhas.append("- nenhum empréstimo ainda")

    linhas.append("")
    linhas.append("Turmas que mais leem:")
    turmas = conexao.execute(
        "SELECT a.turma, COUNT(*) AS vezes FROM emprestimo e"
        " JOIN aluno a ON a.id = e.aluno_id GROUP BY a.turma"
        " ORDER BY vezes DESC, a.turma LIMIT 5"
    ).fetchall()
    if turmas:
        for item in turmas:
            linhas.append(f"- {item['turma']}: {item['vezes']} empréstimo(s)")
    else:
        linhas.append("- nenhum empréstimo ainda")

    vencidos = atrasados(conexao, hoje)
    linhas.append("")
    linhas.append(f"Atrasados hoje: {len(vencidos)}")
    for item in vencidos:
        dias = (hoje - date.fromisoformat(item["data_prazo"])).days
        linhas.append(
            f"- {item['nome']} ({item['turma']}): '{item['titulo']}',"
            f" prazo {item['data_prazo']}, {dias} dia(s) de atraso"
        )
    return "\n".join(linhas)


def exemplo(conexao):
    """Popula o banco com dados fictícios para demonstração em aula."""
    hoje = date.today()
    livros = [
        ("L001", "Dom Casmurro", "Machado de Assis", "Literatura", 3),
        ("L002", "O Pequeno Príncipe", "Antoine de Saint-Exupéry", "Literatura", 2),
        ("L003", "Python para Iniciantes", "Equipe DS", "Tecnologia", 1),
        ("L004", "História do Brasil em Quadrinhos", "Equipe História", "História", 2),
    ]
    for codigo, titulo, autor, categoria, exemplares in livros:
        try:
            cadastrar_livro(conexao, codigo, titulo, autor, categoria, exemplares)
        except ErroBiblioteca:
            pass
    alunos = [
        ("Ana Exemplo", "1º A"),
        ("Bruno Exemplo", "1º A"),
        ("Carla Exemplo", "2º B"),
        ("Diego Exemplo", "3º B"),
    ]
    for nome, turma in alunos:
        try:
            cadastrar_aluno(conexao, nome, turma)
        except ErroBiblioteca:
            pass

    # Um empréstimo em dia, um atrasado de propósito e uma fila de espera.
    try:
        emprestar(conexao, "L001", "Ana Exemplo", "1º A", hoje=hoje)
    except ErroBiblioteca:
        pass
    try:
        emprestar(
            conexao, "L003", "Bruno Exemplo", "1º A",
            hoje=hoje - timedelta(days=12),
        )
    except ErroBiblioteca:
        pass
    try:
        entrar_na_fila(conexao, "L003", "Carla Exemplo", "2º B", hoje=hoje)
    except ErroBiblioteca:
        pass
    return "Exemplo fictício criado: 4 títulos, 4 alunos, 1 empréstimo em dia, 1 atrasado e 1 aluno na fila."


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Biblioteca da escola: empréstimo de livros sem caderno."
    )
    parser.add_argument("--banco", default=BANCO_PADRAO, help="arquivo do banco SQLite")
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("livro", help="cadastra um livro")
    p.add_argument("codigo")
    p.add_argument("titulo")
    p.add_argument("autor")
    p.add_argument("categoria")
    p.add_argument("exemplares", type=int)

    p = sub.add_parser("aluno", help="cadastra um aluno (nome e turma)")
    p.add_argument("nome")
    p.add_argument("turma")

    for nome_comando, ajuda in [
        ("emprestar", "empresta um livro para um aluno"),
        ("devolver", "registra a devolução"),
        ("renovar", "renova o prazo uma vez, se não houver fila"),
        ("fila", "coloca o aluno na fila de espera do título"),
    ]:
        p = sub.add_parser(nome_comando, help=ajuda)
        p.add_argument("codigo")
        p.add_argument("nome")
        p.add_argument("turma")

    p = sub.add_parser("buscar", help="busca por título, autor ou categoria")
    p.add_argument("termo")

    sub.add_parser("atrasados", help="lista empréstimos vencidos")
    sub.add_parser("relatorio", help="relatório de leitura e atrasos")
    sub.add_parser("exemplo", help="cria dados fictícios para demonstração")

    args = parser.parse_args(argv)
    conexao = conectar(args.banco)
    try:
        if args.comando == "livro":
            cadastrar_livro(
                conexao, args.codigo, args.titulo, args.autor,
                args.categoria, args.exemplares,
            )
            print(f"Livro {args.codigo} cadastrado: {args.titulo}")
        elif args.comando == "aluno":
            cadastrar_aluno(conexao, args.nome, args.turma)
            print(f"Aluno cadastrado: {args.nome} ({args.turma})")
        elif args.comando == "emprestar":
            _, prazo = emprestar(conexao, args.codigo, args.nome, args.turma)
            print(f"Emprestado. Devolver até {prazo.isoformat()}.")
        elif args.comando == "devolver":
            atraso, proximo = devolver(conexao, args.codigo, args.nome, args.turma)
            if atraso > 0:
                print(f"Devolvido com {atraso} dia(s) de atraso.")
            else:
                print("Devolvido no prazo.")
            if proximo is not None:
                print(f"Próximo da fila: {proximo['nome']} ({proximo['turma']}).")
        elif args.comando == "renovar":
            prazo = renovar(conexao, args.codigo, args.nome, args.turma)
            print(f"Renovado. Novo prazo: {prazo.isoformat()}.")
        elif args.comando == "fila":
            posicao = entrar_na_fila(conexao, args.codigo, args.nome, args.turma)
            print(f"{args.nome} entrou na fila, posição {posicao}.")
        elif args.comando == "buscar":
            resultados = buscar(conexao, args.termo)
            if not resultados:
                print("Nenhum livro encontrado.")
            for livro in resultados:
                livres = exemplares_livres(conexao, livro["id"])
                estado = f"{livres} livre(s)" if livres > 0 else "tudo emprestado"
                print(
                    f"{livro['codigo']} - {livro['titulo']}, {livro['autor']}"
                    f" [{livro['categoria']}] - {estado}"
                )
        elif args.comando == "atrasados":
            vencidos = atrasados(conexao)
            if not vencidos:
                print("Nenhum empréstimo atrasado.")
            for item in vencidos:
                dias = (date.today() - date.fromisoformat(item["data_prazo"])).days
                print(
                    f"{item['nome']} ({item['turma']}): '{item['titulo']}',"
                    f" prazo {item['data_prazo']}, {dias} dia(s) de atraso"
                )
        elif args.comando == "relatorio":
            print(relatorio(conexao))
        elif args.comando == "exemplo":
            print(exemplo(conexao))
    except ErroBiblioteca as erro:
        print(f"Não deu: {erro}", file=sys.stderr)
        return 1
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
