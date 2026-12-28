---
name: ticket-frontend-development
description: Develop the native JavaScript frontend for Ticket Choose Seats. Use for event selection, seat maps, accessibility, buyer forms, administration, API calls and WebSockets.
---

# Frontend Development

## Quando utilizar

Use esta Skill em:
- `frontend/index.html`;
- `frontend/admin.html`;
- `frontend/js/app.js`;
- `frontend/js/admin.js`;
- `frontend/css/style.css`;
- `frontend/css/admin.css`.

Ative-a para interfaces públicas, mapas, compra, autenticação administrativa, estatísticas e gestão de assentos.

## Tecnologias e padrões

- JavaScript nativo, sem framework.
- HTML estático servido por Live Server.
- Fetch API para REST.
- WebSocket nativo.
- Estado em variáveis de módulo do browser.
- Mapas renderizados por DOM.
- CSS responsivo.
- AOA em cêntimos no backend e formatação no frontend.

URLs actuais:
- API pública/administrativa: `http://127.0.0.1:8000`;
- WebSocket derivado da configuração da API.

## Regras

- O frontend não é autoridade: backend valida dados, disponibilidade e preço.
- Use `selectedSeats` apenas para seleção local.
- Permitido: máximo 6 assentos por pedido.
- Estados do backend: `FREE`, `SOLD`, `BLOCKED`.
- Estado local: `SELECTED`.
- Assentos indisponíveis não podem ser clicáveis.
- Use `aria-label`, `aria-pressed` e textos visíveis para estados.
- Em erro HTTP, apresente `body.detail`.
- Depois de conflito 409, consulte o mapa novamente e remova seleções inválidas.
- Use `Map` ou estado local coerente, não duplicação silenciosa.
- Evite adicionar dependências/npm não necessárias.

## Procedimento

1. Determine se a alteração pertence ao cliente ou ao painel admin.
2. Leia `index.html`/`admin.html` para confirmar os elementos existentes.
3. Atualize estado e handlers em `app.js` ou `admin.js`.
4. Preserve a seleção entre recarregamentos locais.
5. Chame a API via `apiRequest()` para obter o mesmo tratamento de erros.
6. Re-renderize o mapa pelo estado recebido da API.
7. Atualize CSS e acessibilidade.
8. Reabra a página e teste desktop/mobile.

## Exemplos reais

Seleção pública:

```javascript
const selectedSeats = new Map();
if (seat.status === "FREE") {
    selectedSeats.set(seat.id, seat);
}
```

Compra:

```javascript
await apiRequest("/orders/", {
    method: "POST",
    body: JSON.stringify({
        event_id: eventId,
        seat_ids: seats.map(seat => seat.id),
        buyer_name: buyerName,
        buyer_email: buyerEmail,
    }),
});
```

Actualização por WebSocket:

```javascript
if (
    message.type === "seats_updated" &&
    Number(message.event_id) === Number(eventId)
) {
    await refreshSeatMap();
}
```

Reconciliação administrativa:
- `loadSectorSeats()` mantém o sector activo;
- consultas concorrentes devem ignorar respostas antigas;
- o painel actualiza sector e estatísticas após mensagens.

## Restrições

- Não revele ou reutilize tokens administrativos em logs.
- Não coloque credenciais no JavaScript.
- Não use um host WebSocket fixo como `127.0.0.1` fora do desenvolvimento.
- Não confie em cor para indicar estado.
- Não recalcule preço no frontend como autoridade.
- Não adicione frameworks nem TypeScript sem pedido explícito.
