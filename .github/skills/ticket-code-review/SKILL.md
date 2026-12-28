---
name: ticket-code-review
description: Review architecture and code changes in Ticket Choose Seats. Use for pull requests, bug analysis, architectural audits and verification of backend, database, real-time sync and frontend consistency.
---

# Code and Architecture Review

## Quando utilizar

Use esta Skill antes de concluir ou integrar alterações relacionadas com:
- FastAPI;
- SQLAlchemy/PostgreSQL;
- Redis/WebSockets;
- frontend público ou administrativo;
- regras de compra;
- migrações;
- testes;
- pull requests.

## Arquitetura a manter

- `main.py` inicializa FastAPI e registra módulos.
- Routers são finos; controllers contêm operações SQLAlchemy.
- PostgreSQL é fonte de autoridade.
- Redis Pub/Sub é transporte efémero.
- Outbox liga a transação de negócio à notificação.
- Frontend reconcilia com REST após receber WebSocket ou recuperar ligação.
- Assentos existem no modelo legado ou por templates de recinto.
- Valores monetários são inteiros em cêntimos.
- Um ticket representa um assento.

## Fluxos críticos

### Compra
1. Validar evento.
2. Verificar data de início.
3. Validar pertença dos assentos.
4. Bloquear linhas.
5. Verificar `FREE`.
6. Criar pedido e tickets.
7. Marcar assentos `SOLD`.
8. Criar evento Outbox.
9. Confirmar transação.

### Sincronização
1. Alterar estado no PostgreSQL.
2. Criar Outbox na mesma transação.
3. Worker publica no Redis.
4. WebSocket encaminha a mensagem.
5. Frontend refresca pela API.

## Checklist de revisão

### Backend
- Existem validações Pydantic e códigos HTTP coerentes?
- Operações compostas usam transação e rollback?
- Preços vêm do backend?
- O evento iniciado é rejeitado?
- Cada assento pertence ao evento?
- `SELECT FOR UPDATE` cobre todos os assentos e compras concorrentes?

### Base de dados
- Modelo e migração estão alinhados?
- Constraints refletem a regra?
- Índices cobrem consultas reais?
- Sementes são idempotentes ou controladas?
- Migrações têm upgrade/downgrade?

### Redis/WebSockets
- Outbox é criado na mesma transação?
- Evento contém idempotência?
- Reconexão atualiza pela API?
- Mensagens de outro evento são ignoradas?
- Falhas Redis são tratadas sem corromper PostgreSQL?

### Frontend
- Estados indisponíveis não são clicáveis?
- Limite de seleção é aplicado?
- 409 limpa ou atualiza assentos vendidos?
- Administração aplica autorização?
- WebSocket usa `ws/wss` conforme ambiente?

### Testes
- Existe teste focado para a regra alterada?
- Compra concorrente confirma exatamente uma venda?
- Outbox é criado uma vez por operação?
- Estado final é consultado em PostgreSQL?

## Procedimento

1. Leia o diff e o contexto dos módulos tocados.
2. Trace o fluxo ponta a ponta.
3. Registe apenas problemas com impacto real ou risco verificável.
4. Confirme o problema em código, migração ou teste.
5. Dê severidade e passo de reprodução.
6. Sugira uma correção mínima que preserve padrões.
7. Não proponha funcionalidades fora do âmbito sem identificação clara.

## Restrições

- Não aproxime Redis Pub/Sub de confirmação de compra.
- Não confunda sincronização visual com consistência transacional.
- Não considere ausência de teste como certeza de correto.
- Não solicite pagamentos reais ou funcionalidades futuras como parte de uma correção incidental.
- Não altere requisitos para justificar uma implementação diferente.
