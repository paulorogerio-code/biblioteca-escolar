# Biblioteca da escola, empréstimo sem caderno

Controle de empréstimo de livros da biblioteca escolar em Python e SQLite.
Nasceu de um problema simples: livro emprestado que não volta, fila de
espera no papel, aluno que não acha o título e controle em caderno ou
planilha solta. Aqui a regra fica no programa, testada, e o relatório
mostra quem está atrasado e quais turmas mais leem.

Não precisa instalar biblioteca nenhuma. Só Python 3.10 ou mais novo.
No Windows, o comando costuma ser `python` em vez de `python3`.

## Como usar

Crie os dados fictícios de demonstração e veja o relatório:

```bash
python3 biblioteca.py exemplo
python3 biblioteca.py relatorio
python3 biblioteca.py atrasados
python3 biblioteca.py buscar python
```

Cadastro e empréstimo no dia a dia:

```bash
python3 biblioteca.py livro L005 "Memórias Póstumas de Brás Cubas" "Machado de Assis" Literatura 2
python3 biblioteca.py aluno "Maria Exemplo" "2º A"
python3 biblioteca.py emprestar L005 "Maria Exemplo" "2º A"
python3 biblioteca.py renovar L005 "Maria Exemplo" "2º A"
python3 biblioteca.py devolver L005 "Maria Exemplo" "2º A"
python3 biblioteca.py fila L003 "Maria Exemplo" "2º A"
```

O banco fica no arquivo `biblioteca.db`, criado na primeira execução.
Para usar outro arquivo, passe `--banco outro.db` antes do comando.

## Regras que o programa faz cumprir

- Não empresta se não houver exemplar livre. O caminho é a fila de espera.
- Aluno com livro atrasado em aberto não pega outro. Devolve primeiro.
- Prazo padrão de 7 dias, renovável uma vez.
- Renovação só se ninguém estiver na fila daquele título.
- Devolução libera o exemplar e avisa quem é o próximo da fila.
- Busca por título, autor ou categoria, mostrando se tem exemplar livre
  ou se está tudo emprestado.
- Relatório com títulos e exemplares, empréstimos em aberto, livros mais
  emprestados, turmas que mais leem e atrasados com dias de atraso.

## Como os dados se organizam

Quatro tabelas: `livro`, `aluno`, `emprestimo` e `espera`.

Livro guarda código, título, autor, categoria e quantidade de exemplares.
Aluno guarda só nome e turma, sem dado sensível. Empréstimo liga livro e
aluno com data de saída, prazo, devolução e número de renovações. Espera
guarda a fila por título, na ordem do pedido.

Exemplar livre não é um número guardado à parte. É calculado: total de
exemplares menos empréstimos em aberto. Assim o número nunca dessincroniza
do que realmente está fora da prateleira.

## Cuidado com dado de aluno

Dado real de aluno nunca vai para o GitHub. Neste repositório só entram
o programa e o exemplo fictício. O banco local `biblioteca.db` está no
`.gitignore` e fica na máquina da escola. Nome e turma bastam para o
empréstimo funcionar. Não cadastre documento, telefone ou endereço.

## Testes

```bash
python3 -m unittest discover -s testes
```

Os testes cobrem exemplar esgotado, fila de espera, renovação barrada
com fila, aluno com atraso sem pegar outro livro, renovação única,
busca e relatório.

## Para o aluno adaptar

O mesmo esqueleto serve para biblioteca da sala, gibiteca, empréstimo de
jogos de tabuleiro, de material de laboratório ou de instrumentos.
Troque o contexto, os dados e pelo menos uma regra: prazo diferente,
multa simbólica em dias sem empréstimo, reserva por turma, ou aviso de
devolução próxima. Copiar sem mudar nada não vira projeto seu.

Professor de Desenvolvimento de Sistemas em Guarulhos. Projeto de aula
e de uso real na escola, feito para ser lido, testado e adaptado.
