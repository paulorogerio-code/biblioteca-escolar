"""Testes das regras de empréstimo da biblioteca escolar.

Rodar da raiz do projeto:
    python3 -m unittest discover -s testes
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import biblioteca
from biblioteca import ErroBiblioteca

HOJE = date(2026, 12, 30)


class TestBiblioteca(unittest.TestCase):
    def setUp(self):
        self.conexao = biblioteca.conectar(":memory:")
        biblioteca.cadastrar_livro(
            self.conexao, "L001", "Dom Casmurro", "Machado de Assis",
            "Literatura", 1,
        )
        biblioteca.cadastrar_livro(
            self.conexao, "L002", "Python para Iniciantes", "Equipe DS",
            "Tecnologia", 2,
        )
        biblioteca.cadastrar_aluno(self.conexao, "Ana Exemplo", "1º A")
        biblioteca.cadastrar_aluno(self.conexao, "Bruno Exemplo", "1º A")

    def tearDown(self):
        self.conexao.close()

    def test_emprestimo_respeita_exemplares_e_fila(self):
        _, prazo = biblioteca.emprestar(
            self.conexao, "L001", "Ana Exemplo", "1º A", hoje=HOJE
        )
        self.assertEqual(prazo, HOJE + timedelta(days=7))

        # Único exemplar emprestado: segundo empréstimo é barrado.
        with self.assertRaises(ErroBiblioteca):
            biblioteca.emprestar(
                self.conexao, "L001", "Bruno Exemplo", "1º A", hoje=HOJE
            )

        posicao = biblioteca.entrar_na_fila(
            self.conexao, "L001", "Bruno Exemplo", "1º A", hoje=HOJE
        )
        self.assertEqual(posicao, 1)

        # Com fila, renovação é barrada.
        with self.assertRaises(ErroBiblioteca):
            biblioteca.renovar(
                self.conexao, "L001", "Ana Exemplo", "1º A", hoje=HOJE
            )

        atraso, proximo = biblioteca.devolver(
            self.conexao, "L001", "Ana Exemplo", "1º A", hoje=HOJE
        )
        self.assertEqual(atraso, 0)
        self.assertEqual(proximo["nome"], "Bruno Exemplo")

    def test_aluno_com_atraso_nao_pega_outro_livro(self):
        biblioteca.emprestar(
            self.conexao, "L002", "Ana Exemplo", "1º A",
            hoje=HOJE - timedelta(days=12),
        )
        vencidos = biblioteca.atrasados(self.conexao, hoje=HOJE)
        self.assertEqual(len(vencidos), 1)
        self.assertEqual(vencidos[0]["nome"], "Ana Exemplo")

        with self.assertRaises(ErroBiblioteca):
            biblioteca.emprestar(
                self.conexao, "L001", "Ana Exemplo", "1º A", hoje=HOJE
            )

        atraso, _ = biblioteca.devolver(
            self.conexao, "L002", "Ana Exemplo", "1º A", hoje=HOJE
        )
        self.assertEqual(atraso, 5)

        # Depois de devolver, volta a poder emprestar.
        biblioteca.emprestar(
            self.conexao, "L001", "Ana Exemplo", "1º A", hoje=HOJE
        )

    def test_renovacao_uma_vez_sem_fila(self):
        biblioteca.emprestar(
            self.conexao, "L002", "Bruno Exemplo", "1º A", hoje=HOJE
        )
        novo_prazo = biblioteca.renovar(
            self.conexao, "L002", "Bruno Exemplo", "1º A", hoje=HOJE
        )
        self.assertEqual(novo_prazo, HOJE + timedelta(days=7))
        with self.assertRaises(ErroBiblioteca):
            biblioteca.renovar(
                self.conexao, "L002", "Bruno Exemplo", "1º A", hoje=HOJE
            )

    def test_busca_e_relatorio(self):
        biblioteca.emprestar(
            self.conexao, "L002", "Ana Exemplo", "1º A", hoje=HOJE
        )
        resultados = biblioteca.buscar(self.conexao, "python")
        self.assertEqual(len(resultados), 1)
        self.assertEqual(resultados[0]["codigo"], "L002")

        texto = biblioteca.relatorio(self.conexao, hoje=HOJE)
        self.assertIn("Python para Iniciantes", texto)
        self.assertIn("1º A", texto)
        self.assertIn("Atrasados hoje: 0", texto)


if __name__ == "__main__":
    unittest.main()
