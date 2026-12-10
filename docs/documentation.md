# Documentação do Projecto — Ticket Chose Seats

> Sistema de venda de bilhetes com escolha de assento para eventos (jogos de futebol, concertos, teatro, etc.).
> Este documento é o guia de desenvolvimento. Lê-o do início ao fim antes de escrever código e volta a ele sempre que tiveres dúvidas.

---

## Índice

1. [Visão geral](#1-visão-geral)
2. [Objectivos e âmbito](#2-objectivos-e-âmbito)
3. [Utilizadores do sistema](#3-utilizadores-do-sistema)
4. [Requisitos funcionais](#4-requisitos-funcionais)
5. [Requisitos não funcionais](#5-requisitos-não-funcionais)
6. [Regras de negócio](#6-regras-de-negócio)
7. [Estados de um assento](#7-estados-de-um-assento)
8. [Fluxo de compra](#8-fluxo-de-compra)
9. [Arquitectura e tecnologias](#9-arquitectura-e-tecnologias)
10. [Modelo de dados](#10-modelo-de-dados)
11. [API (backend)](#11-api-backend)
12. [Interface (frontend)](#12-interface-frontend)
13. [O problema da concorrência (importante)](#13-o-problema-da-concorrência-importante)
14. [Plano de desenvolvimento passo a passo](#14-plano-de-desenvolvimento-passo-a-passo)
15. [Testes](#15-testes)
16. [Convenções de trabalho](#16-convenções-de-trabalho)
17. [Funcionalidades futuras](#17-funcionalidades-futuras)
18. [Glossário](#18-glossário)

---

## 1. Visão geral

O sistema permite que um cliente:

1. Escolha um **evento** (ex.: *Petro de Luanda vs 1º de Agosto*).
2. Veja o **mapa de assentos** do local do evento no ecrã.
3. **Clique num ou mais assentos livres** para os seleccionar.
4. Clique em **Comprar** e receba o(s) **bilhete(s)**.

**Cada bilhete corresponde a exactamente um assento.** Depois de vendido, o assento fica **inactivo** (cinzento, não clicável) para todos os utilizadores.

```
  ┌─────────────────────── CAMPO / PALCO ───────────────────────┐
  │                                                             │
  └─────────────────────────────────────────────────────────────┘
   A  [01][02][03][04][05][06][07][08][09][10]
   B  [01][02][██][██][05][06][07][08][09][10]     [  ] Livre
   C  [01][02][03][04][▓▓][▓▓][07][08][09][10]     [▓▓] Seleccionado por mim
   D  [01][02][03][04][05][06][07][08][09][10]     [██] Vendido (inactivo)

   Seleccionados: C05, C06        Total: 10 000 Kz       [ COMPRAR ]
```

---

## 2. Objectivos e âmbito

### 2.1 Objectivo principal
Vender bilhetes de forma simples e **garantir que nunca se vende o mesmo assento duas vezes**.

### 2.2 Dentro do âmbito (MVP — primeira versão)
- Listar eventos.
- Mostrar o mapa de assentos de um evento com o estado de cada assento.
- Seleccionar/desseleccionar assentos livres.
- Comprar os assentos seleccionados (pagamento **simulado**).
- Gerar um bilhete por assento com um código único.
- Assentos vendidos ficam inactivos no ecrã.
- Área de administração simples para criar eventos e gerar os assentos.

### 2.3 Fora do âmbito (para já)
- Pagamento real (Multicaixa Express, cartão, etc.).
- Envio de e-mails/SMS.
- Aplicação móvel nativa.
- Cancelamento e reembolso.

Estes pontos estão em [Funcionalidades futuras](#17-funcionalidades-futuras).

---

## 3. Utilizadores do sistema

| Actor | O que pode fazer |
|---|---|
| **Visitante** | Ver eventos e o mapa de assentos. |
| **Cliente** | Tudo o que o visitante faz, mais seleccionar e comprar assentos e ver os seus bilhetes. |
| **Administrador** | Criar/editar eventos, definir sectores, filas, assentos e preços, e ver as vendas. |

> No MVP, o "cliente" pode identificar-se só com **nome e e-mail** no momento da compra. A autenticação com conta/palavra-passe é a fase 6.

---

## 4. Requisitos funcionais

Cada requisito tem um código (RF-xx) para ser referido em tarefas, commits e pull requests.

### Eventos
| Código | Descrição |
|---|---|
| RF-01 | O sistema deve listar os eventos futuros com nome, data, hora, local e preço mínimo. |
| RF-02 | O utilizador deve poder abrir um evento e ver os detalhes. |
| RF-03 | O administrador deve poder criar um evento (nome, descrição, data/hora, local, imagem opcional). |
| RF-04 | O administrador deve poder gerar os assentos de um evento indicando sectores, número de filas, número de assentos por fila e preço por sector. |

### Mapa de assentos
| Código | Descrição |
|---|---|
| RF-05 | O sistema deve mostrar todos os assentos do evento organizados por sector e fila. |
| RF-06 | Cada assento deve mostrar visualmente o seu estado: **livre**, **seleccionado**, **vendido**. |
| RF-07 | Assentos vendidos devem estar **desactivados**: não reagem ao clique e têm cursor `not-allowed`. |
| RF-08 | Ao passar o rato por cima de um assento deve aparecer: sector, fila, número e preço. |
| RF-09 | O mapa deve actualizar-se automaticamente quando outro utilizador compra um assento (polling a cada 5 s no MVP; WebSocket na fase 5). |

### Selecção e compra
| Código | Descrição |
|---|---|
| RF-10 | Clicar num assento livre selecciona-o; clicar de novo desselecciona-o. |
| RF-11 | O utilizador pode seleccionar no máximo **6 assentos** por compra (valor configurável). |
| RF-12 | Deve existir um resumo com os assentos seleccionados, preço de cada um e total. |
| RF-13 | O botão **Comprar** só fica activo se houver pelo menos 1 assento seleccionado. |
| RF-14 | Ao clicar em Comprar abre-se um formulário (nome, e-mail) e um botão **Confirmar pagamento**. |
| RF-15 | O backend deve validar que **todos** os assentos ainda estão livres e vendê-los numa **única transacção**. Se algum já foi vendido, a compra inteira falha e nenhum assento é vendido. |
| RF-16 | Em caso de falha por assento já vendido, o frontend mostra uma mensagem clara ("O assento B03 acabou de ser vendido") e actualiza o mapa. |
| RF-17 | Em caso de sucesso, é gerado **um bilhete por assento**, com código único (UUID ou código curto) e QR code. |
| RF-18 | Após a compra, o utilizador vê uma página de confirmação com os bilhetes, e os assentos aparecem como vendidos. |

### Bilhetes
| Código | Descrição |
|---|---|
| RF-19 | O cliente deve poder consultar os seus bilhetes pelo código da encomenda ou pelo e-mail. |
| RF-20 | O bilhete mostra: evento, data, local, sector, fila, assento, preço, nome do comprador, código e QR code. |

### Administração
| Código | Descrição |
|---|---|
| RF-21 | O administrador vê, por evento, quantos assentos foram vendidos, quantos estão livres e a receita total. |
| RF-22 | O administrador pode bloquear assentos (ex.: lugares para imprensa) para não serem vendidos. |

---

## 5. Requisitos não funcionais

| Código | Descrição |
|---|---|
| RNF-01 | **Consistência**: é impossível vender o mesmo assento duas vezes, mesmo com cliques simultâneos (ver secção 13). |
| RNF-02 | **Responsivo**: o mapa deve funcionar em telemóvel (≥ 360 px), com scroll/zoom se necessário. |
| RNF-03 | **Desempenho**: o mapa de um evento com até 5 000 assentos deve carregar em menos de 2 s. |
| RNF-04 | **Acessibilidade**: assentos são `<button>` com `aria-label` (ex.: "Sector A, fila B, assento 3, livre, 5 000 Kz"); o estado não pode depender só da cor. |
| RNF-05 | **Segurança**: validar todos os dados no backend; nunca confiar no preço enviado pelo frontend; rotas de admin protegidas. |
| RNF-06 | **Código**: TypeScript em todo o projecto, lint (ESLint) e formatação (Prettier) obrigatórios. |
| RNF-07 | **Configuração** por variáveis de ambiente (`.env`), nunca credenciais no código. |

---

## 6. Regras de negócio

- **RN-01** — Um bilhete corresponde a um e só um assento de um evento.
- **RN-02** — Um assento só pode ter **um** bilhete válido.
- **RN-03** — O preço é sempre calculado no **backend** a partir do sector do assento.
- **RN-04** — Máximo de 6 assentos por encomenda.
- **RN-05** — Não se vendem bilhetes para eventos que já começaram.
- **RN-06** — Assentos `BLOCKED` (bloqueados pelo admin) aparecem como inactivos, tal como os vendidos.
- **RN-07** — Valores monetários são guardados em **cêntimos (inteiro)** para evitar erros de arredondamento. Ex.: 5 000,00 Kz → `500000`.

---

## 7. Estados de um assento

Estado **guardado na base de dados**:

| Estado | Significado | Clicável? | Cor sugerida |
|---|---|---|---|
| `AVAILABLE` | Livre para venda | Sim | Verde / branco |
| `SOLD` | Vendido | Não | Cinzento escuro |
| `BLOCKED` | Bloqueado pelo admin | Não | Cinzento claro com risca |
| `HELD` *(fase 5)* | Reservado temporariamente por outro cliente | Não | Amarelo |

Estado **só no frontend** (não vai para a base de dados):

| Estado | Significado | Cor sugerida |
|---|---|---|
| `SELECTED` | Seleccionado pelo utilizador actual, ainda não comprado | Azul |

```
           clique                      Confirmar pagamento
AVAILABLE ───────▶ SELECTED (front) ─────────────────────▶ SOLD
    ▲                 │
    └─── clique ──────┘
```

---

## 8. Fluxo de compra

```
Cliente                     Frontend                         Backend                     Base de dados
  │  abre evento               │                                │                              │
  │──────────────────────────▶ │  GET /events/:id/seats         │                              │
  │                            │──────────────────────────────▶ │  SELECT seats                │
  │                            │ ◀──────────────────────────────│◀─────────────────────────────│
  │  vê mapa                   │                                │                              │
  │  clica em C05, C06         │  (estado local SELECTED)       │                              │
  │  clica em Comprar          │  mostra formulário             │                              │
  │  confirma                  │  POST /orders {seatIds, ...}   │                              │
  │                            │──────────────────────────────▶ │  BEGIN                       │
  │                            │                                │  UPDATE seats SET SOLD       │
  │                            │                                │   WHERE id IN (...)          │
  │                            │                                │   AND status = 'AVAILABLE'   │
  │                            │                                │  linhas afectadas == 2 ?     │
  │                            │                                │   sim → cria order + tickets │
  │                            │                                │         COMMIT → 201         │
  │                            │                                │   não → ROLLBACK → 409       │
  │                            │ ◀──────────────────────────────│                              │
  │  vê bilhetes / ou erro     │                                │                              │
```

---

## 9. Arquitectura e tecnologias

### 9.1 Visão
```
┌──────────────┐   HTTP/JSON   ┌──────────────┐    SQL    ┌──────────────┐
│  Frontend    │ ────────────▶ │  Backend API │ ────────▶ │  PostgreSQL  │
│  React (SPA) │ ◀──────────── │  Node/Express│ ◀──────── │              │
└──────────────┘               └──────────────┘           └──────────────┘
```

### 9.2 Stack proposta
| Camada | Tecnologia | Porquê |
|---|---|---|
| Frontend | **React + Vite + TypeScript** | Simples de começar, rápido, muito material de estudo. |
| Estilos | **Tailwind CSS** | Rápido para criar a grelha de assentos. |
| Pedidos HTTP / cache | **TanStack Query** | Faz o polling (RF-09) e gere loading/erro. |
| Backend | **Node.js + Express + TypeScript** | Mesma linguagem do frontend. |
| Validação | **Zod** | Valida o corpo dos pedidos. |
| ORM | **Prisma** | Migrações e tipos automáticos. |
| Base de dados | **PostgreSQL** | Transacções fiáveis (essencial para a secção 13). |
| QR code | `qrcode` (npm) | Gerar QR do bilhete. |
| Testes | **Vitest** + **Supertest** | Testes unitários e de API. |
| Ambiente | **Docker Compose** | Subir a base de dados com um comando. |

> Se a equipa preferir outra stack (ex.: NestJS, Laravel, Next.js), as regras, o modelo de dados e a API continuam válidos.

### 9.3 Estrutura de pastas
```
ticket-chose-seats/
├── Readme.md
├── docs/
│   └── documentation.md
├── docker-compose.yml
├── backend/
│   ├── prisma/
│   │   ├── schema.prisma
│   │   └── seed.ts
│   ├── src/
│   │   ├── app.ts              # configuração do Express
│   │   ├── server.ts           # arranque
│   │   ├── config/env.ts
│   │   ├── modules/
│   │   │   ├── events/         # routes, controller, service, schema (zod)
│   │   │   ├── seats/
│   │   │   ├── orders/
│   │   │   └── tickets/
│   │   ├── middlewares/        # erros, auth admin
│   │   └── lib/prisma.ts
│   ├── tests/
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── api/                # funções que chamam o backend
    │   ├── components/
    │   │   ├── Seat.tsx
    │   │   ├── SeatMap.tsx
    │   │   ├── SeatLegend.tsx
    │   │   └── OrderSummary.tsx
    │   ├── pages/
    │   │   ├── EventsPage.tsx
    │   │   ├── EventSeatsPage.tsx
    │   │   ├── CheckoutPage.tsx
    │   │   ├── ConfirmationPage.tsx
    │   │   ├── MyTicketsPage.tsx
    │   │   └── admin/
    │   ├── types/
    │   └── main.tsx
    └── .env.example
```

---

## 10. Modelo de dados

### 10.1 Diagrama
```
Event 1 ──── N Section 1 ──── N Seat 1 ──── 0..1 Ticket N ──── 1 Order
```

### 10.2 Tabelas

**events**

| Campo | Tipo | Notas |
|---|---|---|
| id | UUID (PK) | |
| name | string | "Petro vs 1º de Agosto" |
| description | text | opcional |
| venue | string | "Estádio 11 de Novembro" |
| starts_at | timestamp | data e hora |
| image_url | string | opcional |
| created_at | timestamp | |

**sections** (sectores: Tribuna, Bancada Norte, VIP…)

| Campo | Tipo | Notas |
|---|---|---|
| id | UUID (PK) | |
| event_id | FK → events | |
| name | string | "Tribuna" |
| price_cents | integer | preço de cada assento do sector |

**seats**

| Campo | Tipo | Notas |
|---|---|---|
| id | UUID (PK) | |
| event_id | FK → events | duplicado para consultas rápidas |
| section_id | FK → sections | |
| row | string | "A", "B"… |
| number | integer | 1, 2, 3… |
| status | enum | `AVAILABLE`, `SOLD`, `BLOCKED` (`HELD` na fase 5) |
| version | integer | opcional, para *optimistic locking* |
| **único** | (event_id, section_id, row, number) | evita assentos duplicados |

**orders** (encomenda = uma compra, pode ter vários bilhetes)

| Campo | Tipo | Notas |
|---|---|---|
| id | UUID (PK) | |
| code | string único | código curto, ex.: `ORD-7F3K9Q` |
| event_id | FK → events | |
| buyer_name | string | |
| buyer_email | string | |
| total_cents | integer | calculado no backend |
| status | enum | `PAID` (no MVP), `CANCELLED` (futuro) |
| created_at | timestamp | |

**tickets**

| Campo | Tipo | Notas |
|---|---|---|
| id | UUID (PK) | |
| code | string único | código do bilhete (vai no QR) |
| order_id | FK → orders | |
| seat_id | FK → seats, **UNIQUE** | garante RN-02 ao nível da base de dados |
| price_cents | integer | preço no momento da compra |
| created_at | timestamp | |

### 10.3 Exemplo Prisma (ponto de partida)
```prisma
enum SeatStatus { AVAILABLE SOLD BLOCKED }
enum OrderStatus { PAID CANCELLED }

model Event {
  id          String    @id @default(uuid())
  name        String
  description String?
  venue       String
  startsAt    DateTime
  imageUrl    String?
  createdAt   DateTime  @default(now())
  sections    Section[]
  seats       Seat[]
  orders      Order[]
}

model Section {
  id         String @id @default(uuid())
  eventId    String
  event      Event  @relation(fields: [eventId], references: [id])
  name       String
  priceCents Int
  seats      Seat[]
}

model Seat {
  id        String     @id @default(uuid())
  eventId   String
  event     Event      @relation(fields: [eventId], references: [id])
  sectionId String
  section   Section    @relation(fields: [sectionId], references: [id])
  row       String
  number    Int
  status    SeatStatus @default(AVAILABLE)
  ticket    Ticket?

  @@unique([eventId, sectionId, row, number])
  @@index([eventId])
}

model Order {
  id         String      @id @default(uuid())
  code       String      @unique
  eventId    String
  event      Event       @relation(fields: [eventId], references: [id])
  buyerName  String
  buyerEmail String
  totalCents Int
  status     OrderStatus @default(PAID)
  createdAt  DateTime    @default(now())
  tickets    Ticket[]
}

model Ticket {
  id         String   @id @default(uuid())
  code       String   @unique
  orderId    String
  order      Order    @relation(fields: [orderId], references: [id])
  seatId     String   @unique
  seat       Seat     @relation(fields: [seatId], references: [id])
  priceCents Int
  createdAt  DateTime @default(now())
}
```

---

## 11. API (backend)

Base: `/api`. Todas as respostas em JSON. Erros no formato:
```json
{ "error": { "code": "SEAT_UNAVAILABLE", "message": "Alguns assentos já foram vendidos", "details": { "seatIds": ["..."] } } }
```

### 11.1 Público
| Método | Rota | Descrição | Respostas |
|---|---|---|---|
| GET | `/api/events` | Lista eventos futuros | 200 |
| GET | `/api/events/:id` | Detalhe do evento + sectores | 200, 404 |
| GET | `/api/events/:id/seats` | Todos os assentos com estado | 200, 404 |
| POST | `/api/orders` | Compra assentos | 201, 400, 409, 422 |
| GET | `/api/orders/:code` | Encomenda e bilhetes | 200, 404 |
| GET | `/api/tickets/:code` | Um bilhete (para validação na entrada) | 200, 404 |

**GET `/api/events/:id/seats`** — resposta:
```json
{
  "eventId": "e1",
  "sections": [
    {
      "id": "s1", "name": "Tribuna", "priceCents": 500000,
      "rows": [
        { "row": "A", "seats": [
          { "id": "seat-1", "number": 1, "status": "AVAILABLE" },
          { "id": "seat-2", "number": 2, "status": "SOLD" }
        ]}
      ]
    }
  ]
}
```

**POST `/api/orders`** — pedido:
```json
{
  "eventId": "e1",
  "seatIds": ["seat-1", "seat-5"],
  "buyerName": "João Manuel",
  "buyerEmail": "joao@example.com"
}
```
Validações:
- `seatIds`: 1 a 6 elementos, sem repetidos, todos do `eventId` indicado → senão **400**.
- `buyerEmail` válido, `buyerName` com 2–100 caracteres → senão **400**.
- Evento já começou → **422** (`EVENT_STARTED`).
- Algum assento não está `AVAILABLE` → **409** (`SEAT_UNAVAILABLE`) com a lista dos assentos em causa.

Resposta **201**:
```json
{
  "order": { "code": "ORD-7F3K9Q", "totalCents": 1000000, "buyerName": "João Manuel" },
  "tickets": [
    { "code": "TCK-A1B2C3", "section": "Tribuna", "row": "A", "number": 1, "priceCents": 500000 },
    { "code": "TCK-D4E5F6", "section": "Tribuna", "row": "A", "number": 5, "priceCents": 500000 }
  ]
}
```

### 11.2 Administração (protegido)
No MVP, proteger com um cabeçalho `x-admin-key` comparado com `ADMIN_API_KEY` do `.env`. Na fase 6 passa a JWT.

| Método | Rota | Descrição |
|---|---|---|
| POST | `/api/admin/events` | Cria evento |
| PUT | `/api/admin/events/:id` | Edita evento |
| POST | `/api/admin/events/:id/sections` | Cria sector e gera assentos: `{ name, priceCents, rows: ["A","B","C"], seatsPerRow: 20 }` |
| PATCH | `/api/admin/seats/:id` | Bloqueia/desbloqueia: `{ status: "BLOCKED" \| "AVAILABLE" }` (não permitido se `SOLD`) |
| GET | `/api/admin/events/:id/stats` | `{ total, sold, available, blocked, revenueCents }` |

---

## 12. Interface (frontend)

### 12.1 Páginas
| Rota | Página | Conteúdo |
|---|---|---|
| `/` | Lista de eventos | Cartões com imagem, nome, data, local, "desde X Kz", botão **Escolher lugares**. |
| `/events/:id` | Mapa de assentos | Cabeçalho do evento, indicação do campo/palco, mapa, legenda, resumo lateral (ou inferior no telemóvel) com botão **Comprar**. |
| `/events/:id/checkout` | Finalizar | Lista dos assentos, total, formulário nome/e-mail, **Confirmar pagamento**. |
| `/orders/:code` | Confirmação | Mensagem de sucesso e bilhetes com QR code; botão imprimir. |
| `/my-tickets` | Os meus bilhetes | Campo para inserir código da encomenda. |
| `/admin/...` | Administração | Criar evento, gerar sectores, ver estatísticas, bloquear assentos. |

### 12.2 Componentes principais
- **`<Seat />`** — recebe `seat`, `isSelected`, `onToggle`. Renderiza um `<button>`:
  - `disabled` quando `status !== 'AVAILABLE'`;
  - classes de cor conforme o estado;
  - `aria-pressed={isSelected}` e `aria-label` descritivo;
  - `title` com sector/fila/número/preço.
- **`<SeatMap />`** — recebe os sectores e desenha filas (letra da fila à esquerda, assentos em linha).
- **`<SeatLegend />`** — mostra o significado das cores.
- **`<OrderSummary />`** — lista seleccionados, total, botão Comprar (desactivado se vazio).

### 12.3 Lógica de selecção (exemplo)
```tsx
const MAX_SEATS = 6;
const [selected, setSelected] = useState<Set<string>>(new Set());

function toggleSeat(seatId: string) {
  setSelected(prev => {
    const next = new Set(prev);
    if (next.has(seatId)) next.delete(seatId);
    else if (next.size < MAX_SEATS) next.add(seatId);
    else toast(`Pode escolher no máximo ${MAX_SEATS} assentos`);
    return next;
  });
}
```

Quando os dados do mapa forem actualizados (polling), **remover da selecção** qualquer assento que tenha deixado de estar `AVAILABLE` e avisar o utilizador.

### 12.4 Tratamento de erros na compra
- **409** → mostrar "Os assentos X, Y acabaram de ser vendidos. Escolha outros.", remover esses assentos da selecção e recarregar o mapa.
- **400/422** → mostrar a mensagem devolvida.
- Erro de rede → "Não foi possível concluir a compra. Tente novamente." (não assumir que falhou nem que teve sucesso — o utilizador pode verificar em `/my-tickets`).
- Desactivar o botão **Confirmar** enquanto o pedido está em curso (evita compra dupla por duplo clique).

---

## 13. O problema da concorrência (importante)

**Cenário:** a Ana e o Bruno vêem o assento B03 livre e clicam em Comprar no mesmo segundo. Se o backend fizer:

```ts
// ❌ ERRADO — condição de corrida
const seat = await prisma.seat.findUnique({ where: { id } });
if (seat.status === 'AVAILABLE') {
  await prisma.seat.update({ where: { id }, data: { status: 'SOLD' } });
}
```
os dois pedidos podem ler `AVAILABLE` antes de qualquer um escrever, e **ambos compram**.

**Solução:** fazer a verificação e a actualização numa única instrução condicional, dentro de uma transacção:

```ts
// ✅ CERTO
const result = await prisma.$transaction(async (tx) => {
  const updated = await tx.seat.updateMany({
    where: { id: { in: seatIds }, eventId, status: 'AVAILABLE' },
    data:  { status: 'SOLD' },
  });

  if (updated.count !== seatIds.length) {
    // algum assento já não estava livre → lançar erro faz ROLLBACK de tudo
    throw new SeatUnavailableError(/* descobrir quais falharam */);
  }

  const seats = await tx.seat.findMany({ where: { id: { in: seatIds } }, include: { section: true } });
  const totalCents = seats.reduce((sum, s) => sum + s.section.priceCents, 0);

  const order = await tx.order.create({ data: { /* ... */ totalCents } });
  await tx.ticket.createMany({
    data: seats.map(s => ({ orderId: order.id, seatId: s.id, priceCents: s.section.priceCents, code: generateCode('TCK') })),
  });
  return order;
});
```

A base de dados garante que só um dos `UPDATE ... WHERE status = 'AVAILABLE'` consegue mudar a linha. Como segunda barreira, `tickets.seat_id` é **UNIQUE**.

> ✅ Há um teste obrigatório para isto na secção 15.

---

## 14. Plano de desenvolvimento passo a passo

Cada fase termina com algo que funciona e pode ser demonstrado. Não avançar para a fase seguinte sem cumprir os critérios de aceitação.

### Fase 0 — Preparação do ambiente (½ dia)
- [ ] Instalar Node.js LTS, Docker, Git, VS Code (extensões: ESLint, Prettier, Prisma).
- [ ] Criar `docker-compose.yml` com PostgreSQL.
- [ ] Criar `backend/` (Express + TS) e `frontend/` (Vite React TS).
- [ ] Configurar ESLint + Prettier nos dois.
- [ ] Criar `.env.example` em cada pasta.

**Aceitação:** `docker compose up -d`, `npm run dev` no backend responde em `GET /api/health` → `{ "status": "ok" }`; o frontend abre no browser.

### Fase 1 — Base de dados e seed (1 dia)
- [ ] Escrever `schema.prisma` (secção 10.3) e correr a primeira migração.
- [ ] Criar `seed.ts` com 2 eventos, cada um com 2–3 sectores, 5 filas × 10 assentos; marcar alguns como `SOLD` e `BLOCKED`.

**Aceitação:** `npx prisma studio` mostra os dados; `npm run seed` pode ser corrido várias vezes sem erro.

### Fase 2 — API de leitura (1–2 dias)
- [ ] `GET /api/events`
- [ ] `GET /api/events/:id`
- [ ] `GET /api/events/:id/seats` agrupado por sector e fila, ordenado.
- [ ] Middleware de erros com o formato da secção 11.
- [ ] Testes com Supertest.

**Aceitação:** as três rotas devolvem o formato documentado; 404 para id inexistente.

### Fase 3 — Frontend: lista e mapa (2–3 dias)
- [ ] Página de eventos (RF-01, RF-02).
- [ ] Componentes `Seat`, `SeatMap`, `SeatLegend` (RF-05 a RF-08).
- [ ] Selecção com limite de 6 (RF-10, RF-11).
- [ ] `OrderSummary` com total e botão Comprar (RF-12, RF-13).
- [ ] Polling de 5 s com TanStack Query (`refetchInterval: 5000`) (RF-09).
- [ ] Versão telemóvel.

**Aceitação:** assentos vendidos/bloqueados não são clicáveis; seleccionar/desseleccionar actualiza o total; alterar um assento para `SOLD` no Prisma Studio faz o mapa actualizar sozinho em ≤ 5 s.

### Fase 4 — Compra (2–3 dias)
- [ ] `POST /api/orders` com validação Zod e transacção (secção 13).
- [ ] Geração de códigos de encomenda e bilhete.
- [ ] `GET /api/orders/:code` e `GET /api/tickets/:code`.
- [ ] Página de checkout, confirmação com QR code, e "Os meus bilhetes".
- [ ] Tratamento de erro 409 no frontend (secção 12.4).
- [ ] Teste de concorrência.

**Aceitação:** compra de 2 assentos gera 1 encomenda e 2 bilhetes; os assentos ficam inactivos para outro browser; o teste de concorrência passa.

### Fase 5 — Melhorias de tempo real (opcional, 2–3 dias)
- [ ] Substituir polling por **WebSocket** (Socket.IO): o backend emite `seats:updated` com os ids alterados após cada compra.
- [ ] Reserva temporária (`HELD`) de 5 minutos ao entrar no checkout, com libertação automática (job a cada minuto ou `held_until` comparado na leitura).

### Fase 6 — Administração e autenticação (3–4 dias)
- [ ] Rotas de admin (secção 11.2) protegidas.
- [ ] Páginas de admin: criar evento, gerar sectores, bloquear assentos, estatísticas (RF-03, RF-04, RF-21, RF-22).
- [ ] (Opcional) Contas de cliente com login (JWT) e lista de bilhetes do utilizador.

### Fase 7 — Entrega (1–2 dias)
- [ ] Rever README e esta documentação.
- [ ] Testes a passar na CI (GitHub Actions: lint + testes).
- [ ] Deploy (ex.: frontend no Vercel/Netlify, backend + Postgres no Render/Railway).

---

## 15. Testes

### Backend (obrigatórios)
| Teste | Esperado |
|---|---|
| Listar assentos de evento inexistente | 404 |
| Comprar 2 assentos livres | 201, 2 bilhetes, assentos `SOLD` |
| Comprar com um assento já `SOLD` | 409 e **nenhum** assento alterado |
| Comprar assento `BLOCKED` | 409 |
| Comprar 7 assentos | 400 |
| `seatIds` repetidos ou de outro evento | 400 |
| Preço enviado pelo cliente é ignorado | `totalCents` calculado pelo servidor |
| **Concorrência:** 10 pedidos em paralelo (`Promise.all`) para o mesmo assento | exactamente **1** devolve 201, os outros 409; existe 1 só bilhete para o assento |


### Frontend
- `Seat` com estado `SOLD` está `disabled`.
- Clicar num assento livre adiciona-o ao resumo; clicar de novo remove-o.
- Não é possível seleccionar o 7º assento.
- Botão Comprar desactivado sem selecção.

### Teste manual (checklist antes de cada entrega)
1. Abrir o mesmo evento em dois browsers.
2. Comprar um assento no browser 1.
3. Confirmar que no browser 2 ele fica cinzento em ≤ 5 s.
4. Seleccionar o mesmo assento nos dois antes de comprar e confirmar em ambos → apenas um consegue.

---

## 16. Convenções de trabalho

- **Branches:** `feature/RF-10-selecao-assentos`, `fix/erro-409-checkout`.
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) — `feat(seats): permitir seleccionar assento (RF-10)`.
- **Pull requests:** pequenas, com descrição do que foi feito, como testar e capturas de ecrã se houver UI. Pelo menos uma revisão antes de fazer merge.
- **Nomes:** código em inglês (`seat`, `order`), textos da interface em português.
- **Dinheiro:** sempre em cêntimos (`priceCents`), formatar só na apresentação:
  ```ts
  new Intl.NumberFormat('pt-AO', { style: 'currency', currency: 'AOA' }).format(cents / 100)
  ```
- **Datas:** guardar em UTC, mostrar no fuso do utilizador.
- **Quando estiveres bloqueado mais de 1 hora**, pede ajuda — explica o que tentaste.

---

## 17. Funcionalidades futuras

- Pagamento real (Multicaixa Express / referência / cartão).
- Envio do bilhete por e-mail em PDF.
- Validação de bilhetes à entrada (app que lê o QR e marca como usado).
- Cancelamento e reembolso (assento volta a `AVAILABLE`).
- Mapas de estádio com formas reais (SVG) em vez de grelha.
- Preços diferentes por fila e descontos (criança, sócio).
- Relatórios de vendas exportáveis (CSV/Excel).

---

## 18. Glossário

| Termo | Significado |
|---|---|
| **Evento** | A actividade (jogo, concerto) com data, hora e local. |
| **Sector** | Zona do local com o mesmo preço (Tribuna, Bancada Norte, VIP). |
| **Fila** | Linha de assentos dentro de um sector, identificada por letra. |
| **Assento** | Lugar individual; corresponde a no máximo um bilhete. |
| **Encomenda (Order)** | Uma compra; pode conter vários bilhetes. |
| **Bilhete (Ticket)** | Comprovativo de direito a um assento, com código único e QR. |
| **Transacção** | Conjunto de operações na base de dados que acontece "tudo ou nada". |
| **Condição de corrida** | Erro quando dois pedidos simultâneos interferem um com o outro. |
| **Polling** | O frontend pergunta ao servidor periodicamente se há mudanças. |
| **Seed** | Script que preenche a base de dados com dados de exemplo. |
