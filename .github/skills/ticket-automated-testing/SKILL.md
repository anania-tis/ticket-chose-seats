---
name: ticket-automated-testing
description: Create and run automated pytest tests for Ticket Choose Seats. Use for SQLAlchemy models, seat blocking, ordering concurrency, Outbox events, Pydantic validation and FastAPI behaviour.
---

# Automated Testing

## Quando utilizar

Use esta Skill para:
- testes pytest em `backend/tests/`;
- regressões de assentos;
- compra concorrente;
- modelos SQLAlchemy;
- migrações;
- Outbox e notificação;
- validação Pydantic;
- testes de routers FastAPI.

## Ferramentas existentes

- pytest.
- SQLAlchemy.
- SQLite em memória para testes unitários específicos.
- PostgreSQL/Docker para testes de concorrência real.
- `backend/test_concurrency.py` como script HTTP manual.

## Regras

- Teste regras de negócio, não implementação trivial.
- Concentre-se em casos que podem quebrar vendas duplicadas ou consistência.
- Use fixtures isolados e feche sessões/engines.
- Mantenha dados específicos em cada teste.
- Use `BigInteger` compilado como inteiro em SQLite quando necessário.
- Não considere “passou um teste manual” equivalente a cobertura automatizada.
- O cenário crítico é exatamente uma compra bem-sucedida para o mesmo assento.

## Procedimento

1. Identifique o módulo e a regra.
2. Escolha teste de controller, API ou integração.
3. Crie fixture mínima.
4. Prepare estado válido.
5. Teste sucesso e falha.
6. Confirme transação e estado persistido.
7. Execute o teste focado.
8. Execute a suite pytest do backend.

Comandos:

```bash
cd backend
.venv/Scripts/python.exe -m pytest tests -q
alembic heads
```

Em PowerShell também pode ser usado o executável directo `.venv/Scripts/python.exe`.

## Exemplos reais

Assento por template:

```python
first_seat.status == "FREE"
blocked = block_event_seat(db, first_event.id, first_seat.id)
assert blocked.status == "BLOCKED"
assert first_map["rows"][0]["seats"][0]["status"] == "BLOCKED"
assert second_map["rows"][0]["seats"][0]["status"] == "FREE"
```

Outbox:

```python
outbox_events = db.scalars(
    select(OutboxEvent).order_by(OutboxEvent.id)
).all()
assert outbox_events[0].payload["seat_ids"] == [first_seat.id]
assert outbox_events[0].payload["idempotency_key"] == outbox_events[0].idempotency_key
```

Concorrência manual:
`backend/test_concurrency.py` lança dois pedidos contra o mesmo `seat_ids: [73]` e espera HTTP 201 para um e HTTP 409 para o outro.

## Restrições

- Não teste apenas que uma função não lançou exceção.
- Não use estados compartilhados entre testes.
- Não ignore rollback em transações.
- Não substitua PostgreSQL por SQLite quando o comportamento a verificar depende de locks reais.
- Não marque como resolvido um conflito sem confirmar o estado final em base de dados.
