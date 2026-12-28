---
name: ticket-realtime-seat-sync
description: Maintain Redis and WebSocket seat synchronization for Ticket Choose Seats. Use for Pub/Sub, Outbox events, reconnection, live seat maps, Redis failures and seat update delivery.
---

# Real-Time Seat Synchronization

## Quando utilizar

Use esta Skill para mudanças em:
- `backend/app/modules/seats/websocket.py`;
- `backend/app/core/redis.py`;
- `backend/app/modules/outbox/`;
- WebSockets no frontend público ou administrativo;
- sincronização após compra, bloqueio ou desbloqueio;
- reconexão e recuperação de mensagens perdidas.

## Modelo arquitectural

Fluxo actual:
1. PostgreSQL confirma a transação de negócio.
2. `record_seat_update()` cria um `OutboxEvent` na mesma transação.
3. `app.modules.outbox.worker` publica no canal `event:{event_id}:seats`.
4. Redis Pub/Sub distribui o payload aos WebSockets inscritos.
5. O frontend recebe `seats_updated` e recarrega o mapa pela API.

`OutboxEvent` não substitui PostgreSQL:
- PostgreSQL decide disponibilidade e vendas;
- Redis entrega notificações;
- a API permanece a fonte autoritativa do estado dos assentos.

## Regras

- Canal: `event:{event_id}:seats`.
- Payload mínimo:
  - `type: "seats_updated"`;
  - `event_id`;
  - `seat_ids`;
  - `idempotency_key`.
- Antes de fechar uma ligação WebSocket, remova a subscrição Pub/Sub.
- Em reconexão, refaça uma consulta HTTP ao estado real.
- Valide `event_id` antes de aplicar uma mensagem no frontend.
- Não publique diretamente após uma operação sem registo Outbox.
- Não use Redis para persistir o estado permanente dos assentos.
- Não trate “sem falta de mensagem” como garantia de sincronização.

## Procedimento

1. Identifique a operação que altera `Seat.status` ou `EventSeat.status`.
2. Garanta que a alteração e `record_seat_update()` ficam na mesma transação.
3. Confirme o canal e o `event_id`.
4. Atualize o worker ou WebSocket sem alterar a fonte de verdade.
5. No frontend, aceite a mensagem apenas para o evento activo.
6. Recarregue sectores pela API.
7. Remova da seleção local assentos que deixam de estar `FREE`.
8. Teste reconexão e mensagens perdidas.

## Exemplos reais

Criação do evento Outbox:

```python
record_seat_update(
    db,
    event_id=event.id,
    seat_ids=[event_seat.id for event_seat in seat_rows],
)
```

Subscrição FastAPI:

```python
pubsub = redis_client.pubsub()
await pubsub.subscribe(f"event:{event_id}:seats")
```

Frontend público:
- liga `/ws/events/{eventId}`;
- reage a `message.type === "seats_updated"`;
- chama `refreshSeatMap()`;
- após reconexão, chama `refreshSeatMap()` novamente.

Frontend administrativo:
- deriva `ws/wss` da configuração `API_URL`;
- recarrega o sector activo e estatísticas.

## Restrições

- Redis Pub/Sub não é persistente nem garante entrega.
- Evite criar uma subscrição por cliente de forma descontrolada em escala.
- Não confunda reconciliação HTTP com garantia de entrega em tempo real.
- Não use `seat_ids` para assumir que o estado global está actualizado.
- Não invente reservas temporárias (`HELD`) sem persistência e TTL definidos.
- Não remova o refetch HTTP porque o WebSocket "pareceu" entregar.
