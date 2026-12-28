---
name: ticket-backend-development
description: Develop FastAPI backend modules for Ticket Choose Seats. Use when adding or changing API routes, Pydantic schemas, SQLAlchemy controllers/models, authentication, or application services.
---

# Backend Development

## Quando utilizar

Utilize esta Skill para alterações em `backend/app/`, incluindo routers, controllers, schemas, models e configuração.

Ative-a para pedidos como:
- adicionar ou alterar um endpoint;
- criar um módulo funcional;
- corrigir validação Pydantic;
- adaptar regras de compra, eventos, sectores, assentos, bilhetes ou estatísticas;
- integrar autenticação administrativa.

Não utilize esta Skill para executar migrações (use `ticket-database-migrations`) ou para alterar apenas o JavaScript.

## Arquitetura existente

- FastAPI expõe routers em `backend/app/modules/<domínio>/`.
- Cada módulo segue, quando aplicável, `router.py`, `controller.py`, `schemas.py` e `models.py`.
- `main.py` cria a aplicação e regista routers.
- SQLAlchemy usa `Session` síncrona e `get_db()` como dependência.
- Pydantic v2 valida a entrada.
- JWT protege operações administrativas.
- PostgreSQL é a fonte de verdade.
- Redis é usado para publicação de tempo real, não para autoridade sobre compras.

## Regras arquitecturais

- Separe transporte HTTP, validação, regras de negócio e acesso à base de dados:
  - `router.py`: rotas, `Depends`, `HTTPException` e `response_model`;
  - `schemas.py`: Pydantic;
  - `controller.py`: operações SQLAlchemy e regras;
  - `models.py`: entidades SQLAlchemy.
- Reutilize `get_db()` em `backend/app/database/connection.py`.
- Proteja rotas administrativas com `get_current_admin`.
- Deixe o backend calcular preços em cêntimos.
- Rejeite valores inválidos através de Pydantic ou `HTTPException`; não confie em dados enviados pelo frontend.
- Use transações SQLAlchemy e `rollback()` em operações compostas.
- Use `with_for_update()` para linhas que participam numa compra ou alteração concorrente.
- Preserve o limite máximo de assentos por encomenda configurado em `settings.max_seats_per_order`.
- Não armazene valores monetários como `float`.

## Procedimento

1. Identifique o módulo em `backend/app/modules/`.
2. Leia o router, schemas, controller e models relacionados.
3. Confirme os requisitos e estados existentes em `docs/documentation.md`.
4. Acrescente ou altere primeiro o schema de entrada/saída.
5. Implemente a regra no controller.
6. Exponha o controller num router FastAPI.
7. Registe o router em `backend/app/main.py` apenas se necessário.
8. Verifique respostas, códigos HTTP e alterações transacionais.
9. Adicione ou ajuste testes.

## Exemplos reais

Compra de assentos:

```python
@router.post("/", response_model=OrderConfirmationResponse, status_code=201)
def create_order(order_data: OrderCreate, db: Session = Depends(get_db)):
    result = controller.create_order(db, order_data)
```

O pedido é validado por `OrderCreate.seat_ids` e `buyer_name` em `backend/app/modules/orders/schemas.py`.

Autenticação administrativa:

```python
@router.patch(
    "/event/{event_id}/seat/{event_seat_id}/block",
)
def block_event_seat(
    event_id: int,
    event_seat_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
```

Alternativa de assentos para recintos com template:
- `EventSeat.status` é `FREE`, `SOLD` ou `BLOCKED`;
- `VenueSeat` representa a geometria física;
- `EventSeat` representa o estado específico de cada evento.

Preços:
- `Sector.price_cents`;
- `VenueSector.default_price_cents`;
- `Ticket.price_cents`.

## Restrições

- Não aceite preço, estado final ou disponibilidade exclusivamente do frontend.
- Não altere vários registos sem transação.
- Não use Redis para bloquear assentos ou confirmar uma compra.
- Não introduza novos estados sem actualizar schemas, modelos, migrações e frontend.
- Não misture o modelo legado `Seat/Sector` com `EventSeat/VenueSeat` numa única interpretação sem escolher o modelo pelo `Event.venue_id`.
- Não invente endpoints, pagamentos reais, contas de cliente ou cancelamentos que não existam no projecto.
