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
| RF-09 | O mapa deve reconciliar o estado através da API quando recebe uma notificação WebSocket ou recupera a ligação. |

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
| RF-23 | O cliente deve poder descarregar os bilhetes em formato PDF, individualmente ou todos os bilhetes de uma encomenda num único ficheiro, com cada bilhete numa página separada. |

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
| RNF-02 | **Responsivo**: o mapa funciona em telemóvel (≥ 360 px), com zoom nos controlos, roda do rato, gesto de pinça e arrasto para navegar; a pré-visualização administrativa também oferece esses controlos e repõe a vista. |
| RNF-03 | **Desempenho**: o mapa de um evento com até 5 000 assentos deve carregar em menos de 2 s. |
| RNF-04 | **Acessibilidade**: assentos são `<button>` com `aria-label` (ex.: "Sector A, fila B, assento 3, livre, 5 000 Kz"); o estado não pode depender só da cor. |
| RNF-05 | **Segurança**: validar todos os dados no backend; nunca confiar no preço enviado pelo frontend; rotas de admin protegidas. |
| RNF-06 | **Manutenção do código**: requisito original de TypeScript, ESLint e Prettier. A implementação final utiliza Python e JavaScript nativo. |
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


## 9. Arquitectura do sistema

### 9.1. Visão geral

O sistema Ticket Chose Seats utiliza uma arquitectura cliente-servidor, organizada em duas aplicações principais:

- **Frontend:** HTML5, CSS3 e JavaScript nativo.
- **Backend:** Python com FastAPI.
- **Base de dados:** PostgreSQL.
- **ORM:** SQLAlchemy.
- **Migrações:** Alembic.
- **Autenticação administrativa:** JWT (JSON Web Token).
- **Ambiente de execução:** Docker Compose.

O frontend comunica com o backend através de uma API REST, utilizando pedidos HTTP e respostas em JSON.

### 9.2. Tecnologias utilizadas

| Componente | Tecnologia |
|---|---|
| Linguagem do backend | Python |
| Framework backend | FastAPI |
| Validação de dados | Pydantic |
| ORM | SQLAlchemy |
| Base de dados | PostgreSQL |
| Migrações | Alembic |
| Autenticação | JWT |
| Password hashing | Biblioteca de hashing do projecto |
| Frontend | HTML5, CSS3 e JavaScript |
| Comunicação | Fetch API e JSON |
| QR Code | Gerado no backend |
| Contentorização | Docker e Docker Compose |

### 9.3. Estrutura do projecto

A estrutura principal do projecto é:

```text
ticket-chose-seats/
├── backend/
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── config/
│   │   │   └── env.py
│   │   ├── core/
│   │   │   ├── dependencies.py
│   │   │   ├── password.py
│   │   │   └── security.py
│   │   ├── database/
│   │   │   ├── base.py
│   │   │   └── connection.py
│   │   ├── modules/
│   │   │   ├── admins/
│   │   │   ├── events/
│   │   │   ├── orders/
│   │   │   ├── seats/
│   │   │   ├── sectors/
│   │   │   ├── statistics/
│   │   │   └── tickets/
│   │   └── main.py
│   └── scripts/
├── docs/
├── frontend/
│   ├── css/
│   │   ├── admin.css
│   │   └── style.css
│   ├── js/
│   │   ├── admin.js
│   │   └── app.js
│   ├── admin.html
│   ├── index.html
│   └── README.md
└── docker-compose.yml
```

### 9.4. Organização do backend

O backend está dividido por módulos funcionais:

- **config:** configurações e variáveis de ambiente.
- **core:** funcionalidades transversais, como autenticação, segurança e dependências.
- **database:** configuração da ligação à base de dados e base dos modelos SQLAlchemy.
- **admins:** autenticação e gestão dos administradores.
- **events:** criação, consulta, actualização e eliminação de eventos.
- **sectors:** gestão de sectores e criação dos respectivos assentos.
- **seats:** consulta, bloqueio e desbloqueio de assentos.
- **orders:** processamento das encomendas e consulta das compras.
- **tickets:** modelos e schemas dos bilhetes.- **tickets:** modelos, schemas, endpoints de download e geração de bilhetes em PDF.
  - `router.py`: disponibiliza os endpoints de download individual e combinado.
  - `pdf_service.py`: gera os documentos PDF com os dados e QR Codes dos bilhetes.
- **statistics:** estatísticas de vendas e ocupação.
- **main.py:** inicialização da aplicação FastAPI e registo dos routers.

As operações relacionadas com a compra e emissão de bilhetes são integradas no fluxo de encomendas.

### 9.5. Organização do frontend

O frontend utiliza JavaScript nativo, sem framework SPA.

- **index.html:** interface pública de consulta de eventos, selecção de assentos e compra.
- **admin.html:** interface administrativa.
- **css/style.css:** estilos da interface pública.
- **css/admin.css:** estilos da interface administrativa.
- **js/app.js:** lógica de consulta de eventos, mapa de assentos e compras.
- **js/admin.js:** autenticação administrativa, gestão de eventos, sectores, assentos e estatísticas.

A comunicação com o backend é realizada através da Fetch API.

### 9.6. Comunicação entre componentes

O fluxo geral de comunicação é:

1. O utilizador interage com o frontend.
2. O JavaScript envia um pedido HTTP à API FastAPI.
3. O backend valida os dados recebidos.
4. As operações necessárias são executadas através do SQLAlchemy.
5. O PostgreSQL armazena ou devolve os dados.
6. O backend responde em JSON.
7. O frontend actualiza a interface.

O frontend público pode ser executado através de um servidor HTTP local, enquanto o backend e a base de dados são executados através do ambiente configurado no Docker Compose.
```

```

## 10. Modelo de dados

A aplicação utiliza PostgreSQL como sistema de gestão de base de dados e SQLAlchemy como ORM.

Os modelos estão organizados por módulos funcionais no backend.

### 10.1. Entidades principais

#### Event (Evento)

Representa um evento disponível para venda de bilhetes.

- `id`: identificador inteiro (PK).
- `name`: nome do evento.
- `venue`: local de realização.
- `description`: descrição opcional.
- `starts_at`: data e hora do evento.
- `image_url`: endereço opcional da imagem.

#### Sector (Sector)

Representa uma zona do recinto com um preço próprio.

- `id`: identificador inteiro (PK).
- `event_id`: referência ao evento (FK).
- `name`: nome do sector.
- `price_cents`: preço por assento, em cêntimos.

Existe uma restrição de unicidade para impedir sectores com o mesmo nome no mesmo evento.

#### Seat (Assento)

Representa um lugar individual dentro de um sector.

- `id`: identificador inteiro (PK).
- `sector_id`: referência ao sector (FK).
- `row`: identificação da fila.
- `number`: número do assento.
- `status`: estado actual do assento.

Estados persistidos:
- `FREE`: disponível.
- `SOLD`: vendido.
- `BLOCKED`: bloqueado pelo administrador.

O estado `SELECTED` existe apenas no frontend e não é persistido na base de dados.

#### Order (Encomenda)

Representa uma compra efectuada por um cliente.

- `id`: identificador UUID (PK).
- `code`: código único da encomenda.
- `event_id`: referência ao evento (FK).
- `buyer_name`: nome do comprador.
- `buyer_email`: endereço de e-mail do comprador.
- `total_cents`: valor total da encomenda, em cêntimos.
- `status`: estado da encomenda.
- `created_at`: data e hora de criação.

Estados definidos:
- `PAID`: encomenda registada como paga.
- `CANCELLED`: encomenda cancelada.

O estado `PAID` representa o registo da compra no sistema; não significa que exista integração com um serviço externo de pagamento.

#### Ticket (Bilhete)

Representa o direito de utilização de um assento adquirido.

- `id`: identificador UUID (PK).
- `code`: código único do bilhete.
- `order_id`: referência à encomenda (FK).
- `seat_id`: referência ao assento (FK).
- `price_cents`: preço do bilhete, em cêntimos.
- `created_at`: data e hora de criação.

A coluna `seat_id` possui uma restrição de unicidade, impedindo que o mesmo assento seja associado a vários bilhetes.

#### Admin (Administrador)

Representa um utilizador autorizado a aceder às funcionalidades administrativas.

- `id`: identificador inteiro (PK).
- `email`: endereço de e-mail único.
- `hashed_password`: palavra-passe armazenada sob a forma de hash.
- `is_active`: indica se a conta está activa.
- `created_at`: data e hora de criação.

### 10.2. Relações entre entidades

- Um evento pode possuir vários sectores.
- Um evento pode possuir várias encomendas.
- Um sector pertence a um evento e pode possuir vários assentos.
- Um assento pertence a um sector.
- Um assento pode estar associado a, no máximo, um bilhete.
- Uma encomenda pertence a um evento e pode possuir vários bilhetes.
- Cada bilhete pertence a uma encomenda e está associado a um assento.

### 10.3. Regras e integridade dos dados

A base de dados aplica restrições para proteger a integridade:

- Os preços e totais não podem ser negativos.
- O número do assento deve ser positivo.
- A fila não pode estar vazia.
- O estado do assento deve ser `FREE`, `SOLD` ou `BLOCKED`.
- O estado da encomenda deve ser `PAID` ou `CANCELLED`.
- O código da encomenda e o código do bilhete são únicos.
- Um assento não pode possuir mais de um bilhete.
- As chaves estrangeiras garantem a relação entre as entidades.

### 10.4. Tratamento de valores monetários

Os valores monetários são armazenados como números inteiros em cêntimos (`price_cents` e `total_cents`).

A conversão para kwanzas é realizada apenas na apresentação dos valores ao utilizador.

### 10.5. Identificadores

Os identificadores de eventos, sectores, assentos e administradores são inteiros.

As encomendas e os bilhetes utilizam UUID, permitindo identificadores únicos para estes registos.


## 11. API REST

O backend disponibiliza uma API REST desenvolvida com FastAPI. Os endpoints recebem e devolvem dados em JSON.

A documentação interactiva pode ser consultada em:

`http://127.0.0.1:8000/docs`

### 11.1. Autenticação administrativa

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/api/admins/login` | Autenticar administrador e obter token JWT |

O pedido recebe o e-mail e a palavra-passe do administrador.

Em caso de autenticação válida, devolve um token de acesso JWT e o tipo de token (`bearer`).

As rotas administrativas protegidas exigem o cabeçalho:

`Authorization: Bearer <token>`

### 11.2. Eventos

| Método | Endpoint | Descrição | Acesso |
|---|---|---|---|
| GET | `/events/` | Listar eventos | Público |
| GET | `/events/{event_id}` | Consultar evento | Público |
| POST | `/events/` | Criar evento | Admin |
| PUT | `/events/{event_id}` | Actualizar evento | Admin |
| DELETE | `/events/{event_id}` | Eliminar evento | Admin |

A eliminação de um evento com encomendas associadas é recusada com HTTP 409.

### 11.3. Sectores

| Método | Endpoint | Descrição | Acesso |
|---|---|---|---|
| GET | `/sectors/event/{event_id}` | Listar sectores de um evento | Público |
| POST | `/sectors/` | Criar sector e respectivos assentos | Admin |

A criação de um sector requer que o evento exista.

### 11.4. Assentos

| Método | Endpoint | Descrição | Acesso |
|---|---|---|---|
| GET | `/seats/event/{event_id}/map` | Obter o snapshot completo de sectores, filas, assentos, geometria, preços e estados | Público |
| GET | `/seats/sector/{sector_id}` | Consultar assentos de um sector | Público |
| GET | `/seats/event/{event_id}/sector/{sector_id}` | Consultar assentos de um sector associado a um evento | Público |
| PATCH | `/seats/{seat_id}/block` | Bloquear assento | Admin |
| PATCH | `/seats/{seat_id}/unblock` | Desbloquear assento | Admin |

O snapshot preserva o formato legado e, quando existe recinto, inclui a geometria persistida do recinto, superfícies, sectores, filas e assentos. Para assentos de evento, o preço e o estado devolvidos pertencem ao respectivo `EventSeat`; os intervalos de preço do sector são calculados a partir desses assentos.

Regras:
- Um assento vendido não pode ser bloqueado.
- Apenas um assento bloqueado pode ser desbloqueado.
- As operações inválidas devolvem HTTP 409.

### 11.4.1. Templates versionados

As operações de ciclo de vida das versões exigem autenticação administrativa. A API mantém as rotas legacy `/venues/templates` separadas das identidades versionadas.

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/venues/templates/versioned` | Listar identidades e o resumo da versão mais recente |
| POST | `/venues/templates/versioned` | Criar identidade lógica com `{ "key": "arena-kassa" }` |
| GET | `/venues/templates/versioned/{template_id}/versions` | Consultar histórico e estados das versões |
| POST | `/venues/templates/versioned/{template_id}/versions` | Criar o próximo rascunho com `schema_version` e `document` |
| GET | `/venues/templates/versioned/{template_id}/versions/{version_id}` | Consultar o documento completo de uma versão |
| PUT | `/venues/templates/versioned/{template_id}/versions/{version_id}` | Actualizar um rascunho |
| POST | `/venues/templates/versioned/{template_id}/versions/{version_id}/validate` | Validar um rascunho contra o contrato geométrico |
| POST | `/venues/templates/versioned/{template_id}/versions/{version_id}/publish` | Publicar uma versão validada |
| POST | `/venues/templates/versioned/{template_id}/versions/{version_id}/retire` | Retirar uma versão publicada, preservando o histórico |

As transições permitidas são `DRAFT → VALIDATED → PUBLISHED → RETIRED`. As versões históricas não são editáveis; publicar uma versão não materializa nem altera recintos ou eventos existentes. Chaves duplicadas devolvem HTTP 409, versões ou identidades inexistentes devolvem HTTP 404 e documentos inválidos devolvem HTTP 422.

### 11.5. Encomendas

| Método | Endpoint | Descrição | Acesso |
|---|---|---|---|
| POST | `/orders/` | Criar encomenda e emitir bilhetes | Público |
| GET | `/orders/{order_code}?email={email}` | Consultar encomenda | Público |
| GET | `/tickets/orders/{order_code}/pdf?email={email}` | Descarregar todos os bilhetes da encomenda num único PDF | Público |
| GET | `/tickets/orders/{order_code}/{ticket_id}/pdf?email={email}` | Descarregar um bilhete individual em PDF | Público |

Os downloads em PDF requerem o código da encomenda e o e-mail do comprador.

O sistema disponibiliza duas modalidades:

- **PDF individual:** gera um ficheiro PDF com os dados e o QR Code de um único bilhete.
- **PDF da encomenda:** gera um único ficheiro PDF com todos os bilhetes, colocando cada bilhete numa página separada.

A geração dos documentos é realizada no backend através da biblioteca ReportLab. Os ficheiros são devolvidos com o tipo de conteúdo `application/pdf`.


A criação de uma encomenda recebe:
- Identificador do evento.
- Lista de identificadores dos assentos.
- Nome do comprador.
- E-mail do comprador.

O backend valida os dados, calcula os preços com base nos sectores e processa a compra.

A resposta de sucesso utiliza HTTP 201 e contém os dados da encomenda e os bilhetes emitidos.

Principais respostas de erro:
- HTTP 404: evento inexistente.
- HTTP 409: evento já iniciado ou assentos indisponíveis.
- HTTP 422: limite de assentos excedido ou dados inválidos.

A consulta de uma encomenda requer o código da encomenda e o e-mail do comprador.

### 11.6. Estatísticas

| Método | Endpoint | Descrição | Acesso |
|---|---|---|---|
| GET | `/statistics/events/{event_id}` | Consultar estatísticas de um evento | Admin |

A resposta inclui:
- `event_id`: identificador do evento.
- `total_seats`: total de assentos.
- `sold_seats`: assentos vendidos.
- `available_seats`: assentos disponíveis.
- `blocked_seats`: assentos bloqueados.
- `revenue_cents`: receita em cêntimos.

### 11.7. Códigos HTTP

| Código | Significado |
|---|---|
| 200 | Pedido processado com sucesso |
| 201 | Recurso criado com sucesso |
| 401 | Autenticação inválida ou ausente |
| 404 | Recurso não encontrado |
| 409 | Conflito com o estado actual dos dados |
| 422 | Dados inválidos ou regra de negócio não satisfeita |

---


## 12. Frontend

O frontend foi desenvolvido com HTML5, CSS3 e JavaScript nativo, sem utilização de frameworks SPA.

A aplicação disponibiliza duas interfaces:

### 12.1. Interface pública

Ficheiro principal: `frontend/index.html`

Permite ao utilizador:

- Consultar os eventos disponíveis.
- Seleccionar um evento.
- Consultar os sectores e os respectivos assentos.
- Visualizar o estado dos assentos.
- Seleccionar e remover assentos da selecção.
- Consultar a quantidade de assentos seleccionados e o valor total.
- Preencher os dados do comprador.
- Confirmar uma encomenda.
- Consultar a confirmação da compra e os bilhetes emitidos.

A lógica está implementada em `frontend/js/app.js`.

O mapa de assentos distingue os seguintes estados:

- Disponível (`FREE`).
- Seleccionado (`SELECTED`), estado temporário mantido no frontend.
- Vendido (`SOLD`).
- Bloqueado (`BLOCKED`).

Os assentos vendidos e bloqueados não podem ser seleccionados. O cliente carrega o snapshot através de `GET /seats/event/{event_id}/map`; as notificações WebSocket `seats_updated` e a recuperação da ligação desencadeiam nova consulta REST, que permanece a fonte autoritativa do estado.

### 12.2. Interface administrativa

Ficheiro principal: `frontend/admin.html`

Disponibiliza funcionalidades para administradores autenticados:

- Iniciar e terminar sessão.
- Criar, consultar, actualizar e eliminar eventos.
- Criar sectores e gerar os respectivos assentos.
- Consultar sectores e assentos.
- Bloquear e desbloquear assentos.
- Consultar estatísticas dos eventos.

A lógica está implementada em `frontend/js/admin.js`.

O token JWT recebido durante a autenticação é mantido em memória no JavaScript e enviado nos pedidos às rotas protegidas.

### 12.3. Comunicação com o backend

A comunicação é realizada através da Fetch API.

Os pedidos utilizam HTTP e os dados são transmitidos em JSON.

O frontend trata as respostas e apresenta mensagens de sucesso, aviso ou erro, incluindo conflitos de compra, como a indisponibilidade de assentos.

### 12.4. Acessibilidade e responsividade

A interface utiliza atributos semânticos e elementos de acessibilidade, incluindo:

- `aria-label`.
- `aria-pressed`.
- Regiões com `aria-live`.
- Estados visuais diferenciados.
- Controlos desactivados para assentos indisponíveis.

A interface foi desenvolvida para se adaptar a diferentes dimensões de ecrã.

---

## 13. Concorrência e consistência das compras

A compra de assentos exige controlo de concorrência para impedir que dois compradores adquiram o mesmo lugar.

### 13.1. Problema de concorrência

Uma condição de corrida pode ocorrer quando dois utilizadores tentam comprar simultaneamente o mesmo assento.

Sem controlo adequado, ambos poderiam receber uma confirmação de compra para o mesmo lugar.

### 13.2. Tratamento implementado

O backend processa a criação da encomenda através de uma transacção na base de dados.

O processo inclui:

1. Receber e validar os dados da encomenda.
2. Verificar se o evento existe e ainda não começou.
3. Validar os assentos solicitados.
4. Verificar a disponibilidade dos assentos.
5. Calcular os preços a partir de `EventSeat.price_cents` para eventos com recinto, ou do preço do sector no formato legado.
6. Criar a encomenda.
7. Criar os respectivos bilhetes.
8. Actualizar os estados dos assentos para `SOLD`.
9. Confirmar a transacção.

Se ocorrer uma falha durante o processamento, a transacção é revertida, evitando que a encomenda fique parcialmente registada.

### 13.3. Tratamento de conflitos

Quando um ou mais assentos deixam de estar disponíveis, o backend devolve HTTP 409.

O frontend apresenta uma mensagem ao utilizador, actualiza o mapa de assentos e remove da selecção os lugares que já não estão disponíveis.

### 13.4. Verificação de concorrência

Foi realizada uma verificação prática com dois pedidos de compra concorrentes para o mesmo assento.

O resultado observado foi:

- Um pedido recebeu HTTP 201 e criou a encomenda.
- O outro recebeu HTTP 409, indicando que o assento já não estava disponível.
- O estado final do assento foi confirmado como `SOLD`.

Este comportamento demonstra que o sistema impede a venda duplicada do mesmo assento no cenário testado.

---

## 14. Implementação do projecto

O desenvolvimento foi realizado de forma incremental, seguindo os requisitos funcionais e não funcionais definidos para o sistema.

### 14.1. Funcionalidades implementadas

O projecto inclui:

- Gestão de eventos.
- Gestão de sectores e geração de assentos.
- Consulta do mapa de assentos.
- Selecção e remoção de assentos.
- Limitação da quantidade de assentos por encomenda.
- Cálculo dos preços no backend.
- Registo de encomendas.
- Emissão de bilhetes com códigos únicos e QR Code.
- Protecção contra venda duplicada de assentos.
- Consulta de encomendas.
- Gestão administrativa de assentos.
- Estatísticas de vendas e ocupação.

### 14.2. Requisitos não funcionais

Foram trabalhados os seguintes requisitos:

- **RNF-01 — Consistência:** utilização de transacções e controlo de disponibilidade para impedir vendas duplicadas.
- **RNF-02 — Responsividade:** adaptação da interface a diferentes dimensões de ecrã.
- **RNF-03 — Desempenho:** optimização do carregamento do mapa de assentos e verificação com um cenário de 5.000 assentos.
- **RNF-04 — Acessibilidade:** utilização de atributos ARIA e identificação dos estados dos assentos.
- **RNF-05 — Segurança:** autenticação administrativa, validação no backend e cálculo dos preços no servidor.
- **RNF-06 — Organização e manutenção:** separação do código em módulos funcionais e utilização de estruturas de validação.
- **RNF-07 — Configuração:** utilização de configurações e variáveis de ambiente para os parâmetros da aplicação.

A implementação utiliza Python e JavaScript. A exigência original de TypeScript, ESLint e Prettier não corresponde à stack efectivamente adoptada.

---

## 15. Testes e validação

A validação do sistema foi realizada através de pedidos HTTP, utilização da documentação interactiva do FastAPI e verificações práticas das funcionalidades.

### 15.1. Testes funcionais

Foram verificadas funcionalidades como:

- Consulta de eventos.
- Consulta de sectores e assentos.
- Criação e gestão de eventos.
- Criação de sectores e assentos.
- Selecção de assentos.
- Criação de encomendas.
- Emissão e consulta de bilhetes.
- Bloqueio e desbloqueio de assentos.
- Consulta de estatísticas.
- Autenticação administrativa.
- Download individual de bilhetes em PDF.
- Download combinado de todos os bilhetes de uma encomenda em PDF, com uma página por bilhete.

### 15.2. Testes de consistência

Foi verificado o comportamento de pedidos concorrentes de compra do mesmo assento.

O sistema aceitou uma encomenda com HTTP 201 e recusou a outra com HTTP 409.

Também foi confirmado que o assento terminou no estado `SOLD`.

### 15.3. Testes de desempenho

Foi utilizado um cenário com 5.000 assentos distribuídos por cinco filas.

Foram realizadas cinco consultas ao mapa de assentos, com os pedidos observados abaixo dos dois segundos.

O resultado observado variou entre o primeiro carregamento e os pedidos seguintes, devido ao aquecimento inicial e à execução das consultas.

### 15.4. Limitações dos testes

As verificações descritas representam testes práticos realizados durante o desenvolvimento.

Não se deve considerar que existe uma suite automatizada completa enquanto não forem implementados e executados testes automatizados para os módulos e cenários do sistema.

---

## 16. Git e controlo de versões

O projecto utiliza Git para controlo de versões e organização do desenvolvimento.

### 16.1. Convenção de branches

São utilizadas branches com nomes descritivos, por exemplo:

- `main`: branch principal.
- `feat/init`: branch de desenvolvimento inicial.
- `feat/seat-management`: implementação e evolução da gestão de assentos.

### 16.2. Convenção de commits

Os commits seguem uma convenção inspirada em Conventional Commits:

- `feat`: introdução de funcionalidades.
- `fix`: correcção de erros.
- `docs`: alterações à documentação.
- `refactor`: reorganização do código sem alterar o comportamento.
- `test`: alterações relacionadas com testes.

Sempre que possível, os commits fazem referência ao requisito relacionado, por exemplo:

`feat(RF-16): handle unavailable seats`

### 16.3. Pull Requests

As alterações são organizadas em branches e integradas através de Pull Requests, permitindo rever o trabalho antes da integração na branch de destino.

---

## 17. Funcionalidades futuras

As seguintes funcionalidades não fazem parte da implementação actual e poderão ser consideradas em versões futuras:

- Integração com pagamentos reais, como Multicaixa Express, referências ou cartões.
- Envio de bilhetes por e-mail em PDF.
- Validação dos bilhetes à entrada através da leitura do QR Code.
- Cancelamento e reembolso de compras.
- Libertação automática de assentos após cancelamento.
- Mapas de recintos com representação gráfica SVG.
- Preços diferenciados por fila.
- Descontos para categorias específicas de clientes.
- Relatórios de vendas exportáveis em CSV ou Excel.
- Autenticação e gestão de contas de clientes.

---

## 18. Glossário

| Termo | Significado |
|---|---|
| **Evento** | Actividade, como um jogo ou concerto, com data, hora e local. |
| **Sector** | Zona do recinto com uma determinada configuração e preço. |
| **Fila** | Linha de assentos dentro de um sector. |
| **Assento** | Lugar individual disponível para aquisição. |
| **Encomenda (Order)** | Registo de uma compra que pode conter vários bilhetes. |
| **Bilhete (Ticket)** | Comprovativo associado a um assento e a uma encomenda, com código único e QR Code. |
| **Administrador** | Utilizador autorizado a gerir as funcionalidades administrativas. |
| **Transacção** | Conjunto de operações na base de dados que deve ser concluído integralmente ou revertido. |
| **Condição de corrida** | Situação em que operações simultâneas podem interferir entre si. |
| **Polling** | Consulta periódica ao servidor para detectar alterações nos dados. |
| **Seed** | Script utilizado para inserir dados iniciais ou de exemplo. |
| **JWT** | JSON Web Token utilizado para autenticação e autorização. |
| **API REST** | Interface que permite a comunicação entre aplicações através de HTTP. |
