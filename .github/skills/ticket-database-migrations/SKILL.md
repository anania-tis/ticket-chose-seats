---
name: ticket-database-migrations
description: Manage PostgreSQL schema and Alembic migrations for Ticket Choose Seats. Use when changing SQLAlchemy models, constraints, indexes, seeds, venue templates, orders, tickets, seats or transactional Outbox.
---

# Database and Migration Management

## Quando utilizar

Utilize esta Skill para alterações em:
- `backend/app/modules/*/models.py`;
- `backend/alembic/versions/`;
- sementes de recintos;
- restrições, índices, chaves únicas ou migração de dados;
- compatibilidade PostgreSQL/SQLite.

## Arquitetura existente

- PostgreSQL é a base de produção.
- SQLAlchemy define os modelos tipados.
- Alembic gere o esquema.
- Docker Compose inicia PostgreSQL 17.
- Existem dois modelos de assentos:
  - legado: `Sector` + `Seat`;
  - templates: `Venue` + `VenueSector` + `VenueSeat` + `EventSeat`.
- A compra usa transações, `SELECT FOR UPDATE` e confirmações únicas.
- `outbox_events` faz ponte transacional entre PostgreSQL e Redis.

## Convenções

- Uma migração por alteração coerente.
- Defina `revision` e `down_revision` explicitamente.
- Atualize o modelo SQLAlchemy e a migração no mesmo trabalho.
- Utilize `server_default` para valores persistidos automaticamente.
- Acrescente `CheckConstraint`, `UniqueConstraint` e índices quando reforçam uma regra.
- Guarde moeda como inteiro em cêntimos.
- Preserve os dados em `upgrade()`; não faça apenas uma alteração destrutiva.
- `downgrade()` deve tentar restaurar o estado anterior de forma segura.
- Não apague dados para resolver uma migração quando a regra pode ser corrigida por uma migração de dados.

## Procedimento

1. Leia o modelo actual e a cadeia de revisões Alembic.
2. Confirme a utilização do campo por modelos, controllers e schemas.
3. Gere ou escreva a revisão manualmente.
4. Atualize o modelo SQLAlchemy correspondente.
5. Inclua criação/remoção de índices e constraints.
6. Atualize migrations que já contêm dados, se aplicável.
7. Execute `alembic heads`.
8. Execute `alembic upgrade head` num PostgreSQL local ou Docker.
9. Execute testes pytest que dependem de `Base.metadata`.

Comandos existentes:

```bash
cd backend
alembic heads
alembic upgrade head
```

## Exemplos reais

Assento legado:

```python
CheckConstraint("status IN ('FREE', 'SOLD', 'BLOCKED')")
UniqueConstraint("sector_id", "row", "number")
```

Assento por template:

```python
UniqueConstraint("event_id", "venue_seat_id")
CheckConstraint("status IN ('FREE', 'SOLD', 'BLOCKED')")
```

Outbox transacional:

```python
published_at: Mapped[datetime | None]
attempts: Mapped[int]
last_error: Mapped[str | None]
idempotency_key: Mapped[str]
failed_at: Mapped[datetime | None]
```

Migração criada para a chave idempotente e estado de falha:
`backend/alembic/versions/b3d4e5f6a798_harden_outbox_events.py`.

## Restrições

- Não edite migrações já aplicadas em produção sem necessidade e plano de compatibilidade.
- Não use `float` para valores monetários.
- Não altere `EventSeat.status` sem actualizar testes, frontend e Outbox.
- Não gere migrações a partir de SQLite quando o comportamento a validar depende de PostgreSQL.
- Não utilize SQL de PostgreSQL específico em testes SQLite sem registrar compatibilidade no fixture.
