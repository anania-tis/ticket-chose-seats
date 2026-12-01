# 🎟️ Ticket Chose Seats

Sistema web de **venda de bilhetes com escolha de assento** para eventos — jogos de futebol, concertos, teatro ou qualquer outra actividade com lugares marcados.

Cada bilhete corresponde a **um assento** desenhado no ecrã. O cliente clica nos assentos livres, carrega em **Comprar**, e os assentos vendidos ficam **inactivos** (cinzentos e não clicáveis) para todos os utilizadores.

> 📘 A documentação completa para desenvolvimento (requisitos, regras de negócio, modelo de dados, API, plano por fases e testes) está em **[docs/documentation.md](docs/documentation.md)**.

---

## ✨ Funcionalidades

### Cliente
- Ver a lista de eventos futuros.
- Ver o mapa de assentos de um evento, organizado por sector e fila.
- Distinguir visualmente assentos **livres**, **seleccionados** e **vendidos/bloqueados**.
- Seleccionar até **6 assentos** com um clique (clicar de novo desselecciona).
- Ver o resumo da selecção com o preço total.
- Comprar e receber **um bilhete por assento**, com código único e QR code.
- Consultar os bilhetes pelo código da encomenda.
- Mapa actualizado automaticamente quando outros clientes compram.

### Administrador
- Criar e editar eventos.
- Criar sectores e gerar assentos automaticamente (filas × assentos por fila).
- Definir preço por sector.
- Bloquear assentos (imprensa, convidados).
- Ver estatísticas: vendidos, livres, receita.

---

## 📐 Especificações

| Item | Especificação |
|---|---|
| Relação bilhete ↔ assento | 1 bilhete = 1 assento; um assento só pode ser vendido uma vez |
| Estados do assento | `AVAILABLE`, `SOLD`, `BLOCKED` (+ `SELECTED` só no frontend) |
| Máximo por compra | 6 assentos (configurável) |
| Preço | Definido por sector, calculado **sempre no backend** |
| Valores monetários | Inteiros em cêntimos (`priceCents`), moeda AOA |
| Compra | Atómica: ou todos os assentos são vendidos, ou nenhum |
| Conflito (assento já vendido) | HTTP `409` com a lista de assentos em causa |
| Actualização do mapa | Polling a cada 5 s (MVP) → WebSocket (fase 5) |
| Pagamento | Simulado no MVP |
| Ecrãs suportados | Desktop e telemóvel (≥ 360 px) |
| Acessibilidade | Assentos são `<button>` com `aria-label`; estado não depende só da cor |

---

## 🧱 Tecnologias

| Camada | Tecnologia |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind CSS, TanStack Query |
| Backend | Node.js, Express, TypeScript, Zod |
| Base de dados | PostgreSQL + Prisma ORM |
| Testes | Vitest, Supertest |
| Ambiente | Docker Compose |

---

## 📁 Estrutura

```
ticket-chose-seats/
├── Readme.md
├── docs/documentation.md   # documentação técnica completa
├── docker-compose.yml      # PostgreSQL
├── backend/                # API REST (Express + Prisma)
└── frontend/               # SPA (React + Vite)
```

---

## 🚀 Como correr o projecto

### Pré-requisitos
- Node.js 20 LTS ou superior
- Docker e Docker Compose
- Git

### 1. Clonar
```bash
git clone <url-do-repositorio>
cd ticket-chose-seats
```

### 2. Subir a base de dados
```bash
docker compose up -d
```

### 3. Backend
```bash
cd backend
cp .env.example .env
npm install
npx prisma migrate dev
npm run seed
npm run dev            # http://localhost:3333
```

### 4. Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev            # http://localhost:5173
```

### Variáveis de ambiente

**backend/.env**
```env
PORT=3333
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/tickets
ADMIN_API_KEY=troque-esta-chave
MAX_SEATS_PER_ORDER=6
CORS_ORIGIN=http://localhost:5173
```

**frontend/.env**
```env
VITE_API_URL=http://localhost:3333/api
```

---

## 🔌 API (resumo)

| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/health` | Estado do servidor |
| GET | `/api/events` | Lista eventos |
| GET | `/api/events/:id` | Detalhe do evento |
| GET | `/api/events/:id/seats` | Mapa de assentos com estados |
| POST | `/api/orders` | Comprar assentos |
| GET | `/api/orders/:code` | Encomenda e bilhetes |
| GET | `/api/tickets/:code` | Detalhe de um bilhete |
| POST | `/api/admin/events` | Criar evento 🔒 |
| POST | `/api/admin/events/:id/sections` | Criar sector e gerar assentos 🔒 |
| PATCH | `/api/admin/seats/:id` | Bloquear/desbloquear assento 🔒 |
| GET | `/api/admin/events/:id/stats` | Estatísticas de vendas 🔒 |

Exemplo de compra:
```bash
curl -X POST http://localhost:3333/api/orders \
  -H "Content-Type: application/json" \
  -d '{"eventId":"<id>","seatIds":["<seat1>","<seat2>"],"buyerName":"João Manuel","buyerEmail":"joao@example.com"}'
```

Detalhes de pedidos, respostas e erros: [docs/documentation.md — secção 11](docs/documentation.md#11-api-backend).

---

## 🧪 Testes

```bash
cd backend && npm test
cd frontend && npm test
```

O teste mais importante é o de **concorrência**: vários pedidos simultâneos para o mesmo assento devem resultar em **exactamente uma** venda.

---

## 🗺️ Roadmap

- [ ] **Fase 0** — Ambiente (Docker, backend, frontend, lint)
- [ ] **Fase 1** — Base de dados e seed
- [ ] **Fase 2** — API de leitura (eventos e assentos)
- [ ] **Fase 3** — Frontend: lista de eventos e mapa de assentos
- [ ] **Fase 4** — Compra, bilhetes e QR code
- [ ] **Fase 5** — Tempo real (WebSocket) e reserva temporária
- [ ] **Fase 6** — Administração e autenticação
- [ ] **Fase 7** — CI e deploy

---

## 🤝 Contribuir

1. Criar uma branch: `feature/RF-10-selecao-assentos`
2. Commits no formato [Conventional Commits](https://www.conventionalcommits.org/): `feat(seats): ...`
3. Abrir pull request com descrição e passos para testar.

Ver as convenções completas em [docs/documentation.md — secção 16](docs/documentation.md#16-convenções-de-trabalho).
