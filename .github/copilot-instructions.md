# Instruções do GitHub Copilot Agent

## Contexto do projecto
- Backend: Python e FastAPI.
- ORM: SQLAlchemy.
- Base de dados: PostgreSQL.
- Migrações: Alembic.
- Testes: pytest.
- Ambiente Python: `.venv`.
- Dependências: `backend/requirements.txt`.
- Execução local: Windows PowerShell e Docker Compose.

## Comportamento obrigatório

1. Analisa os ficheiros relevantes antes de modificar código.
2. Não assumas que uma implementação está correcta sem executar verificações.
3. Executa os testes relevantes utilizando o Python do ambiente `.venv`.
4. Quando possível, executa a suite completa de testes.
5. Analisa e corrige os erros encontrados.
6. Repete os testes depois de cada correcção relevante.
7. Verifica as dependências e imports.
8. Analisa as migrações Alembic e identifica inconsistências.
9. Quando necessário, utiliza o MCP Database Server para consultar a estrutura da base de dados de testes.
10. Apresenta os comandos executados, resultados e eventuais limitações.

## Segurança da base de dados

- Nunca executar alterações na base de dados principal sem autorização explícita.
- Utilizar exclusivamente `ticket_chose_seats_test` para experiências de integração.
- Não executar DROP, TRUNCATE ou DELETE sem autorização.
- Não aplicar migrações automaticamente sem autorização.
- Preferir `alembic upgrade --sql` para revisão offline de SQL quando aplicável.

## Ambiente Windows

Utilizar PowerShell.

Executar os testes através de:

`.\.venv\Scripts\python.exe -m pytest`

Não utilizar npm, npx, Poetry ou ferramentas que exijam instalação global de Node.js.

## Relatório final

No final de cada tarefa, apresentar:
- Ficheiros alterados.
- Testes executados.
- Número de testes aprovados, falhados e ignorados.
- Verificações de dependências.
- Estado das migrações.
- Problemas encontrados.
- Acções que necessitam de autorização humana.