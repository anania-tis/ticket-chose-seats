
const API_URL = "http://127.0.0.1:8000";

const loginSection = document.getElementById("login-section");
const dashboardSection = document.getElementById("dashboard-section");
const loginForm = document.getElementById("login-form");
const eventForm = document.getElementById("event-form");
const logoutButton = document.getElementById("logout-button");
const adminMessage = document.getElementById("admin-message");
const adminEvents = document.getElementById("admin-events");

const sectorForm = document.getElementById("sector-form");
const sectorEventSelect = document.getElementById("sector-event");
const viewSectorEventSelect = document.getElementById("view-sector-event");
const sectorMessage = document.getElementById("sector-message");
const adminSectors = document.getElementById("admin-sectors");
const adminSeats = document.getElementById("admin-seats");

const statisticsEventSelect = document.getElementById("statistics-event");
const statisticsMessage = document.getElementById("statistics-message");
const eventStatistics = document.getElementById("event-statistics");

const templateEventSelect = document.getElementById("template-event");
const templateLayoutSelect = document.getElementById("template-layout");
const applyTemplateButton = document.getElementById("apply-template-button");
const templateMessage = document.getElementById("template-message");
const adminSeatMap = document.getElementById("admin-seat-map");

let accessToken = null;

let adminSocket = null;
let activeSectorId = null;
let activeSectorName = null;
let activeEventId = null;

// Controlo da reconexão WebSocket
let reconnectTimer = null;
let reconnectAttempts = 0;

const MAX_RECONNECT_DELAY = 30000;


// ========================================
// MENSAGENS
// ========================================

function showMessage(message, type = "info") {
    adminMessage.textContent = message;
    adminMessage.dataset.type = type;
}


// ========================================
// REQUISIÇÕES À API
// ========================================

async function apiRequest(path, options = {}) {
    const response = await fetch(`${API_URL}${path}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(accessToken
                ? { Authorization: `Bearer ${accessToken}` }
                : {}),
            ...options.headers
        }
    });

    const data = response.status === 204
        ? null
        : await response.json();

    if (!response.ok) {
        throw new Error(
            data?.detail || "Ocorreu um erro na operação."
        );
    }

    return data;
}


// ========================================
// AUTENTICAÇÃO
// ========================================

async function login(email, password) {
    const response = await fetch(`${API_URL}/api/admins/login`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            email,
            password
        })
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            data?.detail || "Falha na autenticação."
        );
    }

    if (!data.access_token) {
        throw new Error("O servidor não devolveu um token de acesso.");
    }

    return data;
}


// ========================================
// EVENTOS
// ========================================

function populateEventSelects(events) {
    const selects = [
        sectorEventSelect,
        viewSectorEventSelect,
        statisticsEventSelect,
        templateEventSelect
    ];

    selects.forEach((select) => {
        const previousValue = select.value;

        select.replaceChildren();

        const defaultOption = document.createElement("option");
        defaultOption.value = "";
        defaultOption.textContent = "Seleccionar evento";

        select.appendChild(defaultOption);

        events.forEach((event) => {
            const option = document.createElement("option");

            option.value = event.id;
            option.textContent = event.name;

            select.appendChild(option);
        });

        if (events.some(
            (event) => String(event.id) === previousValue
        )) {
            select.value = previousValue;
        }
    });
}


async function loadEvents() {
    const events = await apiRequest("/events/");

    populateEventSelects(events);

    adminEvents.replaceChildren();

    if (events.length === 0) {
        adminEvents.textContent =
            "Ainda não existem eventos registados.";
        return;
    }

    events.forEach((event) => {
        const article = document.createElement("article");
        const title = document.createElement("h4");
        const venue = document.createElement("p");
        const date = document.createElement("p");
        const editButton = document.createElement("button");
        const deleteButton = document.createElement("button");

        title.textContent = event.name;
        venue.textContent = `Local: ${event.venue}`;

        date.textContent =
            `Data: ${new Date(event.starts_at).toLocaleString("pt-PT")}`;

        editButton.type = "button";
        editButton.textContent = "Editar";

        editButton.addEventListener("click", () => {
            document.getElementById("event-id").value = event.id;
            document.getElementById("event-name").value = event.name;
            document.getElementById("event-venue").value = event.venue;
            document.getElementById("event-description").value =
                event.description || "";
            document.getElementById("event-image").value =
                event.image_url || "";

            const categorySelect =
                document.getElementById("event-category");
            if (categorySelect) {
                categorySelect.value = event.category || "";
            }

            const localDate = new Date(event.starts_at);
            const timezoneOffset = localDate.getTimezoneOffset() * 60000;

            document.getElementById("event-date").value =
                new Date(localDate.getTime() - timezoneOffset)
                    .toISOString()
                    .slice(0, 16);

            document.getElementById("save-event-button").textContent =
                "Guardar alterações";

            document.getElementById("cancel-edit-button").hidden = false;

            showMessage(`A editar: ${event.name}`);

            eventForm.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        });

        deleteButton.type = "button";
        deleteButton.textContent = "Eliminar";

        deleteButton.addEventListener("click", async () => {
            const confirmed = confirm(
                `Tens a certeza de que pretendes eliminar "${event.name}"?`
            );

            if (!confirmed) {
                return;
            }

            try {
                showMessage("A eliminar evento...");

                await apiRequest(`/events/${event.id}`, {
                    method: "DELETE"
                });

                await loadEvents();
                await refreshTemplateEvents();

                showMessage(
                    "Evento eliminado com sucesso.",
                    "success"
                );

            } catch (error) {
                showMessage(error.message, "error");
            }
        });

        article.append(
            title,
            venue,
            date,
            editButton,
            deleteButton
        );

        adminEvents.appendChild(article);
    });
}


// ========================================
// SECTORES
// ========================================

let activeEventCategory = "other";

async function loadSectors(eventId) {
    adminSectors.replaceChildren();
    adminSeats.replaceChildren();

    if (!eventId) {
        return;
    }

    try {
        const [sectors, eventData] = await Promise.all([
            apiRequest(`/sectors/event/${eventId}`),
            apiRequest(`/events/${eventId}`).catch(() => null)
        ]);

        if (eventData) {
            activeEventCategory = VenueMap.normalizeCategory(
                eventData.category ||
                VenueMap.inferCategoryFromText(
                    `${eventData.name || ""} ${eventData.venue || ""}`
                )
            );
        }

        if (sectors.length === 0) {
            adminSectors.textContent =
                "Este evento ainda não tem sectores.";
            return;
        }

        sectors.forEach((sector) => {
            const article = document.createElement("article");
            const title = document.createElement("h4");
            const price = document.createElement("p");
            const viewButton = document.createElement("button");

            title.textContent = sector.name;

            price.textContent =
                `Preço por assento: ${(sector.price_cents / 100).toLocaleString("pt-PT")} Kz`;

            viewButton.type = "button";
            viewButton.textContent = "Ver assentos";

            viewButton.addEventListener("click", () => {
                loadSectorSeats(sector.id, sector.name);
            });

            article.append(title, price, viewButton);

            adminSectors.appendChild(article);
        });

    } catch (error) {
        adminSectors.textContent = error.message;
    }
}


// ========================================
// VISTA DE CIMA NO PAINEL ADMIN
// ========================================

function renderAdminSeatMap(rows) {
    // Vista de cima do evento completo (todos os sectores do evento)
    // se ainda não tivermos o mapa; senão mostra apenas o sector actual.
    const container = document.getElementById("admin-seat-map");

    if (!container) {
        return;
    }

    // O mapa usa a categoria do evento actual (futebol, basquetebol...).
    if (!rows || rows.length === 0) {
        container.replaceChildren();
        return;
    }

    // O sector activo tem coordenadas próprias.
    const activeSeatRows = rows;
    const selectedId = activeSectorId;

    // Carrega os restantes sectores do evento para desenhar o recinto todo
    // (o sector activo com o estado real).
    const eventId = viewSectorEventSelect.value;
    if (!eventId) {
        return;
    }

    apiRequest(`/sectors/event/${eventId}`)
        .then(async (sectors) => {
            const mapSectors = [];

            for (const sector of sectors) {
                let sectorRows = sector.rows;
                let stateRows = activeSeatRows;

                if (Number(sector.id) !== Number(selectedId)) {
                    const seatData = await apiRequest(
                        `/seats/sector/${sector.id}`
                    );
                    sectorRows = seatData.rows;
                    stateRows = seatData.rows;
                } else {
                    sectorRows = activeSeatRows;
                }

                // Os assentos do sector seleccionado são os que têm estado
                // actualizado (activeSeatRows); os outros vêm da API.
                mapSectors.push({
                    ...sector,
                    rows: stateRows
                });
            }

            const wrapper = document.createElement("div");
            wrapper.className = "venue-map-wrapper is-compact";

            const totalSeats = mapSectors.reduce(
                (total, sector) =>
                    total +
                    (sector.rows || []).reduce(
                        (count, row) => count + (row.seats || []).length,
                        0
                    ),
                0
            );

            VenueMap.render(wrapper, {
                category: activeEventCategory,
                sectors: mapSectors,
                interactive: false,
                showSectorLabels: true,
                seatRadius: totalSeats > 600 ? 4 : totalSeats > 300 ? 5 : 6.5,
                getSeatStatus: seat => seat.status,
            });

            container.replaceChildren(wrapper);

            container.querySelectorAll(".venue-sector").forEach((group) => {
                const sectorId = group.getAttribute("data-sector-id");
                if (Number(sectorId) === Number(selectedId)) {
                    group.classList.add("is-selected");
                }
            });

            // Clica num sector do mapa para ver os seus assentos.
            container.querySelectorAll(".venue-sector").forEach((group) => {
                group.style.cursor = "pointer";
                group.addEventListener("click", () => {
                    const sectorId = Number(
                        group.getAttribute("data-sector-id")
                    );
                    const sector = sectors.find(
                        (item) => Number(item.id) === sectorId
                    );
                    if (sector) {
                        loadSectorSeats(sector.id, sector.name);
                    }
                });
            });
        })
        .catch((error) => {
            console.error("Erro ao desenhar o mapa:", error);
        });
}


// ========================================
// ASSENTOS
// ========================================

async function loadSectorSeats(sectorId, sectorName) {
    activeSectorId = sectorId;
    activeSectorName = sectorName;

    adminSeats.replaceChildren();

    try {
        const data = await apiRequest(
            `/seats/sector/${sectorId}`
        );

        const title = document.createElement("h3");
        title.textContent = `Assentos — ${sectorName}`;

        adminSeats.appendChild(title);

        if (!data.rows || data.rows.length === 0) {
            adminSeats.textContent =
                "Este sector ainda não tem assentos.";
            return;
        }

        // Vista de cima do recinto com o estado real dos assentos.
        renderAdminSeatMap(data.rows);

        data.rows.forEach((row) => {
            const rowContainer = document.createElement("section");
            const rowTitle = document.createElement("h4");
            const seatsContainer = document.createElement("div");

            rowTitle.textContent = `Fila ${row.row}`;
            seatsContainer.className = "seat-list";

            row.seats.forEach((seat) => {
                const seatContainer = document.createElement("div");
                const seatElement = document.createElement("span");

                seatElement.textContent = seat.number;

                seatElement.className =
                    `seat seat-${seat.status.toLowerCase()}`;

                seatElement.title =
                    `Assento ${row.row}${seat.number} — ${seat.status}`;

                seatContainer.appendChild(seatElement);

                if (
                    seat.status === "FREE" ||
                    seat.status === "BLOCKED"
                ) {
                    const actionButton =
                        document.createElement("button");

                    const isBlocked = seat.status === "BLOCKED";

                    actionButton.type = "button";

                    actionButton.textContent =
                        isBlocked ? "Desbloquear" : "Bloquear";

                    actionButton.addEventListener("click", async () => {
                        const action = isBlocked
                            ? "unblock"
                            : "block";

                        try {
                            actionButton.disabled = true;

                            await apiRequest(
                                `/seats/${seat.id}/${action}`,
                                {
                                    method: "PATCH"
                                }
                            );

                            sectorMessage.textContent = isBlocked
                                ? "Assento desbloqueado com sucesso."
                                : "Assento bloqueado com sucesso.";

                            sectorMessage.dataset.type = "success";

                            // A actualização também chegará pelo WebSocket.
                            // Esta chamada actualiza imediatamente
                            // o próprio administrador.
                            await loadSectorSeats(sectorId, sectorName);

                        } catch (error) {
                            sectorMessage.textContent = error.message;
                            sectorMessage.dataset.type = "error";

                            // Actualiza o mapa para obter o estado real.
                            await loadSectorSeats(sectorId, sectorName);
                        }
                    });

                    seatContainer.appendChild(actionButton);
                }

                seatsContainer.appendChild(seatContainer);
            });

            rowContainer.append(rowTitle, seatsContainer);

            adminSeats.appendChild(rowContainer);
        });

    } catch (error) {
        adminSeats.textContent = error.message;
    }
}


// ========================================
// WEBSOCKET — ACTUALIZAÇÕES EM TEMPO REAL
// ========================================

function clearReconnectTimer() {
    if (reconnectTimer !== null) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
    }
}


function closeAdminWebSocket() {
    clearReconnectTimer();

    if (adminSocket) {
        const socket = adminSocket;

        // Retira a referência antes de fechar.
        // O onclose desta ligação não iniciará reconexão.
        adminSocket = null;

        socket.close();
    }
}


function scheduleAdminReconnect(eventId) {
    if (
        !activeEventId ||
        activeEventId !== String(eventId) ||
        reconnectTimer !== null
    ) {
        return;
    }

    const exponentialDelay = Math.min(
        1000 * (2 ** reconnectAttempts),
        MAX_RECONNECT_DELAY
    );

    // Jitter: pequena variação aleatória.
    const jitter = Math.random() * 1000;

    const delay = exponentialDelay + jitter;

    reconnectAttempts++;

    console.log(
        `Nova tentativa WebSocket em ${(delay / 1000).toFixed(1)} segundos.`
    );

    reconnectTimer = setTimeout(() => {
        reconnectTimer = null;

        if (activeEventId === String(eventId)) {
            connectAdminWebSocket(eventId, true);
        }
    }, delay);
}


function connectAdminWebSocket(eventId, isReconnect = false) {
    if (!eventId || !accessToken) {
        return;
    }

    clearReconnectTimer();

    if (!isReconnect) {
        reconnectAttempts = 0;
    }

    closeAdminWebSocket();

    activeEventId = String(eventId);

    const socket = new WebSocket(
        `ws://127.0.0.1:8000/ws/events/${eventId}`
    );

    adminSocket = socket;

    socket.onopen = () => {
        if (adminSocket !== socket) {
            return;
        }

        reconnectAttempts = 0;

        console.log(
            `Admin ligado ao evento ${eventId}`
        );

        // Sincroniza o mapa após a ligação ou reconexão.
        if (activeSectorId !== null) {
            loadSectorSeats(
                activeSectorId,
                activeSectorName
            );
        }

        // Sincroniza as estatísticas.
        if (
            String(statisticsEventSelect.value) === activeEventId
        ) {
            loadEventStatistics(activeEventId);
        }
    };

    socket.onmessage = (event) => {
        if (adminSocket !== socket) {
            return;
        }

        try {
            const message = JSON.parse(event.data);

            if (
                message.type === "seats_updated" &&
                String(message.event_id) === activeEventId
            ) {
                console.log(
                    "Actualização de assentos recebida:",
                    message
                );

                if (activeSectorId !== null) {
                    loadSectorSeats(
                        activeSectorId,
                        activeSectorName
                    );
                }

                if (
                    String(statisticsEventSelect.value) === activeEventId
                ) {
                    loadEventStatistics(activeEventId);
                }
            }

        } catch (error) {
            console.error(
                "Não foi possível interpretar a mensagem WebSocket:",
                error
            );
        }
    };

    socket.onclose = () => {
        if (adminSocket !== socket) {
            return;
        }

        adminSocket = null;

        console.log(
            `Ligação WebSocket encerrada para o evento ${eventId}`
        );

        scheduleAdminReconnect(eventId);
    };

    socket.onerror = (error) => {
        console.error(
            "Erro no WebSocket:",
            error
        );

        // O onclose será responsável pela reconexão.
    };
}


// ========================================
// CICLO DE VIDA DA PÁGINA — BFCache
// ========================================

window.addEventListener("pagehide", () => {
    closeAdminWebSocket();
});


window.addEventListener("pageshow", (event) => {
    if (
        event.persisted &&
        activeEventId &&
        accessToken &&
        !dashboardSection.hidden
    ) {
        console.log(
            "Página recuperada do BFCache. A restabelecer WebSocket..."
        );

        connectAdminWebSocket(activeEventId, true);
    }
});


// ========================================
// ESTATÍSTICAS
// ========================================

async function loadEventStatistics(eventId) {
    eventStatistics.replaceChildren();

    statisticsMessage.textContent = "";
    statisticsMessage.removeAttribute("data-type");

    if (!eventId) {
        statisticsMessage.textContent =
            "Selecciona um evento para consultar as estatísticas.";

        statisticsMessage.dataset.type = "info";
        return;
    }

    try {
        statisticsMessage.textContent =
            "A carregar estatísticas...";

        const data = await apiRequest(
            `/statistics/events/${eventId}`
        );

        const indicators = [
            ["Total de assentos", data.total_seats],
            ["Assentos vendidos", data.sold_seats],
            ["Assentos disponíveis", data.available_seats],
            ["Assentos bloqueados", data.blocked_seats],
            [
                "Receita total",
                `${(data.revenue_cents / 100).toLocaleString("pt-PT")} Kz`
            ]
        ];

        indicators.forEach(([label, value]) => {
            const article = document.createElement("article");
            const title = document.createElement("h4");
            const result = document.createElement("p");

            title.textContent = label;
            result.textContent = value;

            article.append(title, result);

            eventStatistics.appendChild(article);
        });

        statisticsMessage.textContent =
            "Estatísticas carregadas com sucesso.";

        statisticsMessage.dataset.type = "success";

    } catch (error) {
        statisticsMessage.textContent = error.message;
        statisticsMessage.dataset.type = "error";
    }
}


// ========================================
// TEMPLATES DE ASSENTOS
// ========================================

function setTemplateMessage(message, type = "info") {
    templateMessage.textContent = message;
    templateMessage.dataset.type = type;
}

function updateApplyTemplateButton() {
    applyTemplateButton.disabled = !(
        templateEventSelect.value && templateLayoutSelect.value
    );
}

async function loadTemplates() {
    templateLayoutSelect.replaceChildren();
    templateLayoutSelect.disabled = true;

    const defaultOption = document.createElement("option");
    defaultOption.value = "";
    defaultOption.textContent = "Seleccionar template";
    templateLayoutSelect.appendChild(defaultOption);

    try {
        const layouts = await apiRequest("/api/templates/layouts");

        layouts.forEach((layout) => {
            const option = document.createElement("option");
            option.value = `${layout.venue_id}|${layout.id}`;
            option.textContent =
                `${layout.name} (${layout.venue_id}) — ${layout.sector_count} sectores, ${layout.seat_count} assentos`;
            templateLayoutSelect.appendChild(option);
        });

        templateLayoutSelect.disabled = layouts.length === 0;
        updateApplyTemplateButton();
    } catch (error) {
        setTemplateMessage(error.message, "error");
    }
}

templateEventSelect.addEventListener("change", updateApplyTemplateButton);
templateLayoutSelect.addEventListener("change", updateApplyTemplateButton);

applyTemplateButton.addEventListener("click", async () => {
    const eventId = Number(templateEventSelect.value);
    const selection = templateLayoutSelect.value;

    if (!eventId || !selection) {
        setTemplateMessage("Selecciona um evento e um template.", "error");
        return;
    }

    const [venueId, layoutId] = selection.split("|");

    try {
        applyTemplateButton.disabled = true;
        setTemplateMessage("A aplicar template...");

        const sectors = await apiRequest(
            `/api/templates/${encodeURIComponent(venueId)}/layouts/${encodeURIComponent(layoutId)}/apply`,
            {
                method: "POST",
                body: JSON.stringify({ event_id: eventId })
            }
        );

        setTemplateMessage(
            `Template aplicado: ${sectors.length} sectores criados.`,
            "success"
        );

        // Actualiza a lista de sectores do evento seleccionado.
        if (String(viewSectorEventSelect.value) === String(eventId)) {
            await loadSectors(eventId);
        } else {
            viewSectorEventSelect.value = String(eventId);
            await loadSectors(eventId);
        }
    } catch (error) {
        setTemplateMessage(error.message, "error");
    } finally {
        updateApplyTemplateButton();
    }
});


// ========================================
// TEMPLATE APLICADO PELO EDITOR
// ========================================

window.onTemplateApplied = async (eventId) => {
    try {
        if (String(viewSectorEventSelect.value) === String(eventId)) {
            await loadSectors(eventId);
        } else {
            viewSectorEventSelect.value = String(eventId);
            await loadSectors(eventId);
        }

        await loadTemplates();

        if (typeof TemplateEditor !== "undefined") {
            await TemplateEditor.refresh();
        }
    } catch (error) {
        console.error("Erro ao actualizar após aplicar template:", error);
    }
};

// Mantém o select de eventos do editor actualizado quando os eventos
// são criados/editados/eliminados no painel.
async function refreshTemplateEvents() {
    if (typeof TemplateEditor !== "undefined") {
        await TemplateEditor.refresh();
    }
}


// ========================================
// CRIAÇÃO DE SECTORES
// ========================================

sectorForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const eventId = Number(sectorEventSelect.value);

    const name = document
        .getElementById("sector-name")
        .value.trim();

    const price = Number(
        document.getElementById("sector-price").value
    );

    const rowsInput =
        document.getElementById("sector-rows").value;

    const seatsPerRow = Number(
        document.getElementById("seats-per-row").value
    );

    const rows = rowsInput
        .split(",")
        .map((row) => row.trim().replace(/^["']|["']$/g, "").trim())
        .filter(Boolean);

    if (
        !eventId ||
        !name ||
        !Number.isFinite(price) ||
        price < 0
    ) {
        sectorMessage.textContent =
            "Preencha correctamente os dados do sector.";
        return;
    }

    if (
        rows.length === 0 ||
        new Set(rows).size !== rows.length ||
        !Number.isInteger(seatsPerRow) ||
        seatsPerRow < 1
    ) {
        sectorMessage.textContent =
            "Verifique as filas e a quantidade de assentos.";
        return;
    }

    const payload = {
        event_id: eventId,
        name,
        price_cents: Math.round(price * 100),
        rows,
        seats_per_row: seatsPerRow
    };

    try {
        sectorMessage.textContent =
            "A criar sector e gerar assentos...";

        await apiRequest("/sectors/", {
            method: "POST",
            body: JSON.stringify(payload)
        });

        sectorForm.reset();

        sectorMessage.textContent =
            `Sector criado com sucesso. Foram gerados ${rows.length * seatsPerRow} assentos.`;

        sectorMessage.dataset.type = "success";

    } catch (error) {
        sectorMessage.textContent = error.message;
        sectorMessage.dataset.type = "error";
    }
});


// ========================================
// LOGIN
// ========================================

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const email = document
        .getElementById("admin-email")
        .value.trim();

    const password = document
        .getElementById("admin-password")
        .value;

    try {
        showMessage("A autenticar...");

        const result = await login(email, password);

        accessToken = result.access_token;

        loginSection.hidden = true;
        dashboardSection.hidden = false;
        logoutButton.hidden = false;

        loginForm.reset();

        await loadEvents();
        await loadTemplates();

        // Abre o editor gráfico de templates.
        if (typeof TemplateEditor !== "undefined") {
            await TemplateEditor.open(apiRequest, setTemplateMessage);
        }

        showMessage(
            "Autenticação efectuada com sucesso.",
            "success"
        );

    } catch (error) {
        accessToken = null;

        showMessage(error.message, "error");
    }
});


// ========================================
// CRIAR E EDITAR EVENTOS
// ========================================

eventForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const eventId =
        document.getElementById("event-id").value;

    const payload = {
        name: document.getElementById("event-name").value.trim(),

        venue: document.getElementById("event-venue").value.trim(),

        description:
            document.getElementById("event-description").value.trim() || null,

        starts_at: new Date(
            document.getElementById("event-date").value
        ).toISOString(),

        image_url:
            document.getElementById("event-image").value.trim() || null,

        category:
            document.getElementById("event-category").value || null
    };

    try {
        const isEditing = Boolean(eventId);

        showMessage(
            isEditing
                ? "A actualizar evento..."
                : "A criar evento..."
        );

        await apiRequest(
            isEditing
                ? `/events/${eventId}`
                : "/events/",
            {
                method: isEditing ? "PUT" : "POST",
                body: JSON.stringify(payload)
            }
        );

        eventForm.reset();

        document.getElementById("event-id").value = "";

        document.getElementById("save-event-button").textContent =
            "Criar evento";

        document.getElementById("cancel-edit-button").hidden = true;

        await loadEvents();
        await refreshTemplateEvents();

        showMessage(
            isEditing
                ? "Evento actualizado com sucesso."
                : "Evento criado com sucesso.",
            "success"
        );

    } catch (error) {
        showMessage(error.message, "error");
    }
});


// ========================================
// CANCELAR EDIÇÃO
// ========================================

const cancelEditButton =
    document.getElementById("cancel-edit-button");

cancelEditButton.addEventListener("click", () => {
    eventForm.reset();

    document.getElementById("event-id").value = "";

    document.getElementById("save-event-button").textContent =
        "Criar evento";

    cancelEditButton.hidden = true;

    showMessage("Edição cancelada.");
});


// ========================================
// SELECÇÃO DO EVENTO PARA VISUALIZAR ASSENTOS
// ========================================

viewSectorEventSelect.addEventListener("change", () => {
    const eventId = viewSectorEventSelect.value;

    activeSectorId = null;
    activeSectorName = null;

    adminSeats.replaceChildren();
    adminSectors.replaceChildren();

    closeAdminWebSocket();

    activeEventId = null;
    reconnectAttempts = 0;

    if (!eventId) {
        return;
    }

    loadSectors(eventId);

    connectAdminWebSocket(eventId);
});


// ========================================
// SELECÇÃO DO EVENTO PARA ESTATÍSTICAS
// ========================================

statisticsEventSelect.addEventListener("change", () => {
    loadEventStatistics(statisticsEventSelect.value);
});


// ========================================
// LOGOUT
// ========================================

logoutButton.addEventListener("click", () => {
    accessToken = null;

    closeAdminWebSocket();

    activeEventId = null;
    activeSectorId = null;
    activeSectorName = null;
    reconnectAttempts = 0;

    dashboardSection.hidden = true;
    loginSection.hidden = false;
    logoutButton.hidden = true;

    adminEvents.replaceChildren();
    adminSectors.replaceChildren();
    adminSeats.replaceChildren();
    eventStatistics.replaceChildren();
    templateMessage.textContent = "";
    templateMessage.removeAttribute("data-type");
    templateLayoutSelect.replaceChildren();
    templateLayoutSelect.disabled = true;
    applyTemplateButton.disabled = true;

    eventForm.reset();
    sectorForm.reset();
    loginForm.reset();

    showMessage("Sessão terminada.");
});
