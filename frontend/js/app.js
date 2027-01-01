
const API_URL = "http://127.0.0.1:8000";
const MAX_SEATS_PER_ORDER = 6;

// ========================================
// ESTADO DA APLICAÇÃO
// ========================================

let seatSocket = null;
let refreshInProgress = false;
let refreshPending = false;
let refreshPromise = null;
let eventSelectionVersion = 0;

let reconnectTimer = null;
let reconnectAttempts = 0;

const selectedSeats = new Map();
let focusedSectorId = null;
let arenaZoom = 1;
let arenaPan = { x: 0, y: 0 };
let arenaWasDragged = false;

let currentEvent = null;
let currentSectors = [];
let currentVenue = null;
let ticketQuantity = 1;
let priceFilterMaxCents = null;

const eventSelect = document.getElementById("event-select");
const eventCards = document.getElementById("event-cards");
const eventDetails = document.getElementById("event-details");
const seatingMap = document.getElementById("seating-map");
const availabilityMessage = document.getElementById("availability-message");
const bookingForm = document.getElementById("booking-form");
const bookingButton = document.getElementById("booking-button");
const selectionSummary = document.getElementById("selection-summary");

const confirmationSection = document.createElement("section");
confirmationSection.id = "confirmation-section";
confirmationSection.hidden = true;

document.querySelector("main").appendChild(confirmationSection);


// ========================================
// FORMATAÇÃO
// ========================================

function formatPrice(priceCents) {
    return new Intl.NumberFormat("pt-AO", {
        style: "currency",
        currency: "AOA"
    }).format(priceCents / 100);
}


function formatDate(dateValue) {
    return new Date(dateValue).toLocaleString("pt-AO", {
        dateStyle: "long",
        timeStyle: "short"
    });
}


function showMessage(message, type = "info") {
    availabilityMessage.textContent = message;
    availabilityMessage.dataset.type = type;
}


function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[character]);
}


// ========================================
// COMUNICAÇÃO COM A API
// ========================================

async function apiRequest(path, options = {}) {

    const response = await fetch(`${API_URL}${path}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        }
    });

    if (!response.ok) {

        let detail = `Erro HTTP ${response.status}`;

        try {
            const body = await response.json();
            detail = body.detail || detail;
        } catch {
            // Mantém a mensagem HTTP original.
        }

        const error = new Error(detail);
        error.status = response.status;

        throw error;
    }

    if (response.status === 204) {
        return null;
    }

    return response.json();
}


// ========================================
// CARREGAR EVENTOS
// ========================================

function updateEventCardSelection(eventId) {
    eventCards.querySelectorAll("[data-event-id]").forEach(card => {
        card.setAttribute(
            "aria-pressed",
            String(String(card.dataset.eventId) === String(eventId)),
        );
    });
}


function renderEventCards(events, totalCount = events.length) {
    eventCards.replaceChildren();
    if (events.length === 0) {
        const empty = document.createElement("p");
        empty.textContent = "Não existem eventos futuros disponíveis.";
        eventCards.appendChild(empty);
        return;
    }

    events.forEach(event => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "event-card";
        card.dataset.eventId = String(event.id);
        card.setAttribute("aria-pressed", "false");

        const imageBox = document.createElement("span");
        imageBox.className = "event-card-image";
        imageBox.setAttribute("aria-hidden", "true");

        const showFallback = () => {
            imageBox.classList.remove("event-card-image");
            imageBox.classList.add("event-card-fallback");
            imageBox.replaceChildren();
            const mark = document.createElement("span");
            mark.textContent = event.name
                .split(/\s+/)
                .filter(Boolean)
                .slice(0, 2)
                .map(word => word[0])
                .join("")
                .toUpperCase() || "TS";
            imageBox.appendChild(mark);
        };

        if (event.image_url) {
            const image = document.createElement("img");
            image.src = event.image_url;
            image.alt = "";
            image.loading = "lazy";
            image.decoding = "async";
            image.addEventListener("error", showFallback, { once: true });
            imageBox.appendChild(image);
        } else {
            showFallback();
        }

        const content = document.createElement("span");
        content.className = "event-card-content";
        const title = document.createElement("span");
        title.className = "event-card-title";
        title.textContent = event.name;
        const venue = document.createElement("span");
        venue.className = "event-card-meta";
        venue.textContent = event.venue || "Local a confirmar";
        const date = document.createElement("span");
        date.className = "event-card-date";
        const startsAt = new Date(event.starts_at);
        date.textContent = Number.isNaN(startsAt.getTime())
            ? "Data a confirmar"
            : startsAt.toLocaleDateString("pt-AO", {
                weekday: "short",
                day: "numeric",
                month: "short",
                year: "numeric",
            });
        content.append(title, venue, date);
        card.append(imageBox, content);
        card.addEventListener("click", () => {
            eventSelect.value = String(event.id);
            updateEventCardSelection(event.id);
            selectEvent(event.id);
        });
        eventCards.appendChild(card);
    });

    if (totalCount > events.length) {
        const moreEvents = document.createElement("p");
        moreEvents.className = "event-card-more";
        moreEvents.textContent =
            `A mostrar ${events.length} de ${totalCount} eventos. Usa a lista completa para ver os restantes.`;
        eventCards.appendChild(moreEvents);
    }
}


async function loadEvents() {

    try {

        const events = await apiRequest("/events/");

        eventSelect.innerHTML =
            '<option value="">Selecciona um evento</option>';

        const upcomingEvents = events
            .filter(event => new Date(event.starts_at) > new Date())
            .sort(
                (first, second) =>
                    new Date(first.starts_at).getTime() -
                    new Date(second.starts_at).getTime(),
            );

        upcomingEvents.forEach(event => {

            const option = document.createElement("option");

            option.value = event.id;
            option.textContent = event.name;

            eventSelect.appendChild(option);
        });

        renderEventCards(upcomingEvents.slice(0, 6), upcomingEvents.length);

        if (upcomingEvents.length === 0) {

            eventSelect.innerHTML =
                '<option value="">Não existem eventos futuros</option>';

            return;
        }

        eventSelect.value = upcomingEvents[0].id;
        updateEventCardSelection(upcomingEvents[0].id);

        await selectEvent(upcomingEvents[0].id);

    } catch (error) {

        eventSelect.innerHTML =
            '<option value="">Erro ao carregar eventos</option>';
        eventCards.replaceChildren();
        const errorMessage = document.createElement("p");
        errorMessage.textContent = "Não foi possível carregar os eventos.";
        eventCards.appendChild(errorMessage);

        showMessage(
            `Não foi possível carregar eventos: ${error.message}`,
            "error"
        );
    }
}


// ========================================
// WEBSOCKET - LIGAÇÃO DO CLIENTE
// ========================================


function connectEventSocket(eventId) {

    // Cancela uma tentativa de reconexão anterior.
    if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
    }

    reconnectAttempts = 0;

    // Fecha a ligação anterior.
    if (seatSocket) {
        const previousSocket = seatSocket;
        seatSocket = null;
        previousSocket.close();
    }

    openEventSocket(eventId, eventSelectionVersion);
}


function openEventSocket(eventId, selectionVersion) {

    // Não tenta ligar se o utilizador já mudou de evento.
    if (
        !currentEvent ||
        Number(currentEvent.id) !== Number(eventId) ||
        selectionVersion !== eventSelectionVersion
    ) {
        return;
    }

    const apiUrl = new URL(API_URL);

    const protocol = apiUrl.protocol === "https:"
        ? "wss:"
        : "ws:";

    const socketUrl =
        `${protocol}//${apiUrl.host}/ws/events/${eventId}`;

    const isReconnection = reconnectAttempts > 0;

    console.log("CLIENTE: a ligar ao WebSocket:", socketUrl);

    const socket = new WebSocket(socketUrl);

    seatSocket = socket;

    socket.onopen = async () => {

        if (seatSocket !== socket) return;

        console.log(`CLIENTE LIGADO AO EVENTO ${eventId}`);

        reconnectAttempts = 0;

        // Depois de recuperar a ligação, consulta a API.
        // Assim recupera eventuais notificações perdidas.
        if (isReconnection) {

            console.log(
                "CLIENTE: ligação recuperada. A sincronizar assentos..."
            );

            await refreshSeatMap();
        }
    };


    socket.onmessage = async (event) => {

        if (seatSocket !== socket) return;

        try {

            const message = JSON.parse(event.data);

            console.log(
                "CLIENTE RECEBEU NOTIFICAÇÃO:",
                message
            );

            if (
                message.type === "seats_updated" &&
                Number(message.event_id) === Number(eventId) &&
                currentEvent &&
                Number(currentEvent.id) === Number(eventId)
            ) {

                console.log(
                    "CLIENTE: a actualizar o mapa de assentos..."
                );

                await refreshSeatMap();
            }

        } catch (error) {

            console.error(
                "Erro ao processar mensagem WebSocket:",
                error
            );
        }
    };


    socket.onerror = (error) => {

        if (seatSocket !== socket) return;

        console.error(
            "ERRO NO WEBSOCKET DO CLIENTE:",
            error
        );
    };


    socket.onclose = () => {

        console.log(
            `WEBSOCKET DESCONECTADO DO EVENTO ${eventId}`
        );

        if (seatSocket !== socket) return;

        seatSocket = null;

        // Confirma que o cliente continua no mesmo evento.
        if (
            !currentEvent ||
            Number(currentEvent.id) !== Number(eventId) ||
            selectionVersion !== eventSelectionVersion
        ) {
            return;
        }

        // Backoff exponencial: 1, 2, 4, 8, 16 e até 30 segundos.
        const delay = Math.min(
            1000 * Math.pow(2, reconnectAttempts),
            30000
        );

        reconnectAttempts++;

        console.log(
            `CLIENTE: nova tentativa em ${delay / 1000} segundos.`
        );

        reconnectTimer = setTimeout(() => {

            reconnectTimer = null;

            if (
                !seatSocket &&
                currentEvent &&
                Number(currentEvent.id) === Number(eventId) &&
                selectionVersion === eventSelectionVersion
            ) {

                openEventSocket(eventId, selectionVersion);
            }

        }, delay);
    };
}


// ========================================
// RECUPERAR A PÁGINA APÓS BFCache
// ========================================
async function handlePageShow(event) {
    if (!event.persisted || !currentEvent) {
        return;
    }

    const eventId = currentEvent.id;

    console.log("CLIENTE: página recuperada da BFCache.");
    console.log(`CLIENTE: a restabelecer ligação ao evento ${eventId}...`);

    // Descarta a ligação anterior e abre uma nova.
    connectEventSocket(eventId);

    // Obtém o estado actual dos assentos através da API.
    console.log("CLIENTE: a sincronizar assentos...");
    await refreshSeatMap();
}



// ========================================
// SELECCIONAR EVENTO
// ========================================

async function selectEvent(eventId) {

    const selectionVersion = ++eventSelectionVersion;
    if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
    }

reconnectAttempts = 0;

    // Fecha a ligação do evento anterior.
    if (seatSocket) {

        const previousSocket = seatSocket;

        seatSocket = null;

        previousSocket.close();
    }

    selectedSeats.clear();
    focusedSectorId = null;
    arenaZoom = 1;
    arenaPan = { x: 0, y: 0 };

    currentEvent = null;
    currentSectors = [];
    currentVenue = null;
    ticketQuantity = 1;
    priceFilterMaxCents = null;

    confirmationSection.hidden = true;

    updateSelectionSummary();

    if (!eventId) {

        eventDetails.innerHTML = "";

        seatingMap.innerHTML =
            "<p>Selecciona um evento para visualizar os assentos.</p>";
        showMessage("");

        return;
    }

    try {

        showMessage("A carregar evento...");

        const eventData = await apiRequest(
            `/events/${eventId}`
        );

        // Impede respostas atrasadas de substituírem
        // o evento que o utilizador acabou de seleccionar.
        if (selectionVersion !== eventSelectionVersion) {
            return;
        }

        currentEvent = eventData;
        updateEventCardSelection(eventId);

        eventDetails.innerHTML = `
            <h3>${escapeHTML(currentEvent.name)}</h3>

            <p>
                <strong>Local:</strong>
                ${escapeHTML(currentEvent.venue)}
            </p>

            <p>
                <strong>Data:</strong>
                ${formatDate(currentEvent.starts_at)}
            </p>

            <p>
                ${escapeHTML(currentEvent.description || "")}
            </p>
        `;

        const seatMap = await apiRequest(
            `/seats/event/${eventId}/map`
        );

        if (selectionVersion !== eventSelectionVersion) {
            return;
        }

        if (Number(seatMap.event_id) !== Number(eventId)) {
            throw new Error("A API devolveu um mapa de outro evento.");
        }

        currentVenue = seatMap.venue;
        currentSectors = seatMap.sectors;

        // Liga o cliente ao WebSocket do evento.
        connectEventSocket(eventId);

        renderSeatMap();
        updateSelectionSummary();
        if (availabilityMessage.textContent === "A carregar evento...") {
            showMessage("");
        }

        console.log(
            `CLIENTE: evento ${eventId} carregado.`
        );

    } catch (error) {

        if (selectionVersion !== eventSelectionVersion) {
            return;
        }

        showMessage(
            `Erro ao carregar o evento: ${error.message}`,
            "error"
        );
    }
}


// ========================================
// ACTUALIZAR MAPA DE ASSENTOS
// ========================================

async function refreshSeatMap() {

    if (!currentEvent) {
        return false;
    }

    // Se já existe uma actualização em curso,
    // marca que será necessária outra consulta.
    if (refreshInProgress) {

        refreshPending = true;

        return await refreshPromise;
    }

    refreshInProgress = true;

    refreshPromise = (async () => {

        try {

            do {

                refreshPending = false;

                const eventId = currentEvent?.id;

                if (!eventId) {
                    return false;
                }

                const selectionVersion = eventSelectionVersion;
                const seatMap = await apiRequest(
                    `/seats/event/${eventId}/map`
                );

                if (
                    !currentEvent ||
                    Number(currentEvent.id) !== Number(eventId) ||
                    selectionVersion !== eventSelectionVersion
                ) {
                    return false;
                }

                if (Number(seatMap.event_id) !== Number(eventId)) {
                    throw new Error("A API devolveu um mapa de outro evento.");
                }

                const unavailableSeats = [];
                const refreshedSelection = new Map();

                for (const sector of seatMap.sectors) {

                    for (const row of sector.rows || []) {

                        for (const seat of row.seats || []) {

                            const selected = selectedSeats.get(seat.id);

                            if (!selected) {
                                continue;
                            }

                            if (seat.status !== "FREE") {
                                unavailableSeats.push(
                                    `${sector.name}, ${row.row}${String(seat.number).padStart(2, "0")}`
                                );
                                continue;
                            }

                            refreshedSelection.set(seat.id, {
                                ...selected,
                                number: seat.number,
                                row: row.row,
                                sectorId: sector.id,
                                sectorName: sector.name,
                                priceCents: getSeatPrice(seat, sector),
                            });
                        }
                    }
                }

                currentSectors = seatMap.sectors;
                currentVenue = seatMap.venue;
                selectedSeats.clear();
                for (const [seatId, seat] of refreshedSelection) {
                    selectedSeats.set(seatId, seat);
                }

                // Desenha novamente o mapa.
                renderSeatMap();

                updateSelectionSummary();

                if (unavailableSeats.length > 0) {

                    showMessage(
                        `O(s) assento(s) ${unavailableSeats.join(", ")} deixou/deixaram de estar disponível(eis). A selecção foi actualizada.`,
                        "warning"
                    );
                }

                // Se chegou outra notificação durante
                // a consulta, repete a actualização.
            } while (refreshPending);

            return true;

        } catch (error) {

            console.error(
                "Erro ao actualizar mapa:",
                error
            );

            showMessage(
                `Erro ao actualizar o mapa: ${error.message}`,
                "error"
            );

            return false;

        } finally {

            refreshInProgress = false;
            refreshPromise = null;
        }

    })();

    return await refreshPromise;
}


// ========================================
// DESENHAR MAPA DE ASSENTOS
// ========================================

function renderSeatMap() {

    seatingMap.innerHTML = "";

    if (currentSectors.length === 0) {

        seatingMap.innerHTML =
            "<p>Este evento ainda não tem sectores.</p>";

        return;
    }

    if (usesInfrastructureTemplate()) {
        renderVenueGeometryMap();
        return;
    }

    seatingMap.appendChild(createSeatMapToolbar());
    updateTicketQuantityControls();

    currentSectors.forEach(sector => {

        const sectorElement = document.createElement("div");

        sectorElement.className = "sector";

        const heading = document.createElement("h3");

        heading.textContent =
            `${sector.name} — ${formatPrice(sector.price_cents)}`;

        sectorElement.appendChild(heading);

        if (!sector.rows || sector.rows.length === 0) {

            const emptyMessage = document.createElement("p");

            emptyMessage.textContent =
                "Não existem assentos neste sector.";

            sectorElement.appendChild(emptyMessage);
        }

        (sector.rows || []).forEach(row => {

            const rowElement = document.createElement("div");

            rowElement.className = "seat-row";

            const rowLabel = document.createElement("span");

            rowLabel.className = "row-label";
            rowLabel.textContent = row.row;

            rowElement.appendChild(rowLabel);

            (row.seats || []).forEach(seat => {
                rowElement.appendChild(
                    createSeatButton(seat, row.row, sector)
                );
            });

            sectorElement.appendChild(rowElement);
        });

        seatingMap.appendChild(sectorElement);
    });
}


function isBasketballEvent() {
    const eventText = [
        currentEvent?.name,
        currentEvent?.venue,
        currentEvent?.description,
        currentEvent?.template_key,
        currentEvent?.template_category,
        currentEvent?.map_type,
    ].filter(Boolean).join(" ").toLocaleLowerCase();

    return /basquet|basket|nba|fedexforum|kassa event/.test(eventText);
}


function usesInfrastructureTemplate() {
    return Boolean(currentVenue);
}


function renderTemplateMapLegacy() {
    const templateKey = currentEvent?.template_key || "basketball-arena";
    const isBasketball = templateKey === "basketball-arena" || isBasketballEvent();
    const arena = document.createElement("div");
    arena.className = `basketball-arena ${templateKey} ${isBasketball ? "is-basketball" : "is-stadium"}`;
    arena.setAttribute("aria-label", "Mapa de assentos da arena de basquetebol");

    const toolbar = document.createElement("div");
    toolbar.className = "map-toolbar";
    toolbar.innerHTML = `
        <span class="map-filter map-filter-active">${selectedSeats.size || 1} bilhete${selectedSeats.size === 1 ? "" : "s"}</span>
        <span class="map-filter">Preço</span>
        <span class="map-filter">Tipo de bilhete</span>
    `;
    arena.appendChild(toolbar);

    const canvas = document.createElement("div");
    canvas.className = "arena-canvas";

    const court = document.createElement("div");
    court.className = `basketball-court ${isBasketball ? "" : "stadium-field"}`;
    court.innerHTML = `
        <div class="court-key">${escapeHTML(currentEvent?.venue || "ARENA")}</div>
        <div class="court-half court-half-left"></div>
        <div class="court-half court-half-right"></div>
        <div class="court-center-circle"></div>
        <div class="court-center-line"></div>
        <div class="court-hoop court-hoop-left"></div>
        <div class="court-hoop court-hoop-right"></div>
    `;
    canvas.appendChild(court);

    const positions = [
        "sector-top", "sector-top-right", "sector-right", "sector-bottom-right",
        "sector-bottom", "sector-bottom-left", "sector-left", "sector-top-left",
        "sector-inner-top", "sector-inner-right", "sector-inner-bottom", "sector-inner-left"
    ];

    currentSectors.forEach((sector, index) => {
        const sectorElement = document.createElement("div");
        sectorElement.className = `arena-sector ${positions[index % positions.length]}`;
        sectorElement.dataset.sector = sector.name;

        const heading = document.createElement("strong");
        heading.textContent = sector.name;
        sectorElement.appendChild(heading);

        const price = document.createElement("small");
        price.textContent = formatPrice(sector.price_cents);
        sectorElement.appendChild(price);

        const seats = document.createElement("div");
        seats.className = "arena-sector-seats";
        (sector.rows || []).forEach(row => {
            (row.seats || []).forEach(seat => {
                seats.appendChild(createSeatButton(seat, row.row, sector, true));
            });
        });
        sectorElement.appendChild(seats);
        canvas.appendChild(sectorElement);
    });

    arena.appendChild(canvas);

    const hint = document.createElement("p");
    hint.className = "map-hint";
    hint.textContent = "Selecciona um sector ou assento disponível para continuar.";
    arena.appendChild(hint);
    seatingMap.appendChild(arena);
}


function renderTemplateMapV2() {
    const templateKey = currentEvent?.template_key || "basketball-arena";
    const isBasketball = templateKey === "basketball-arena" || isBasketballEvent();
    const focusedSector = currentSectors.find(
        sector => String(sector.id) === String(focusedSectorId)
    );
    const showSeats = Boolean(focusedSector) || arenaZoom >= 1.2;
    const arena = document.createElement("div");
    arena.className = `basketball-arena ${templateKey} ${isBasketball ? "is-basketball" : "is-stadium"}`;
    arena.setAttribute("aria-label", "Mapa de setores da arena");

    const toolbar = document.createElement("div");
    toolbar.className = "map-toolbar";
    toolbar.innerHTML = `
        <span class="map-filter map-filter-active">${selectedSeats.size || 1} bilhete${selectedSeats.size === 1 ? "" : "s"}</span>
        <span class="map-filter">Preco</span>
        <span class="map-filter">Tipo de bilhete</span>
        <span class="map-zoom" aria-label="Controlo de zoom">
            <button type="button" data-zoom="out" aria-label="Diminuir zoom">-</button>
            <strong>${Math.round(arenaZoom * 100)}%</strong>
            <button type="button" data-zoom="in" aria-label="Aumentar zoom">+</button>
        </span>`;
    arena.appendChild(toolbar);

    toolbar.querySelector('[data-zoom="out"]').addEventListener("click", () => {
        arenaZoom = Math.max(.8, Number((arenaZoom - .1).toFixed(1)));
        renderSeatMap();
    });
    toolbar.querySelector('[data-zoom="in"]').addEventListener("click", () => {
        arenaZoom = Math.min(1.5, Number((arenaZoom + .1).toFixed(1)));
        renderSeatMap();
    });

    const canvas = document.createElement("div");
    canvas.className = `arena-canvas ${focusedSector ? "has-focus" : "is-overview"}`;
    canvas.style.setProperty("--arena-scale", arenaZoom);
    canvas.addEventListener("wheel", event => {
        event.preventDefault();
        arenaZoom = Math.max(.8, Math.min(1.5, Number((arenaZoom + (event.deltaY < 0 ? .1 : -.1)).toFixed(1))));
        renderSeatMap();
    }, { passive: false });

    const court = document.createElement("div");
    court.className = `basketball-court ${isBasketball ? "" : "stadium-field"}`;
    court.innerHTML = `<div class="court-key">${escapeHTML(currentEvent?.venue || "ARENA")}</div>
        <div class="court-half court-half-left"></div><div class="court-half court-half-right"></div>
        <div class="court-center-circle"></div><div class="court-center-line"></div>
        <div class="court-hoop court-hoop-left"></div><div class="court-hoop court-hoop-right"></div>`;
    canvas.appendChild(court);

    const svgNs = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNs, "svg");
    svg.classList.add("arena-seating-svg");
    svg.setAttribute("viewBox", "0 0 1200 900");
    const tierConfig = {
        lower: { count: 16, inner: 255, outer: 318, color: "#87a2e9" },
        middle: { count: 16, inner: 335, outer: 410, color: "#708cdb" },
        upper: { count: 16, inner: 428, outer: 505, color: "#5874c6" },
        vip: { count: 8, inner: 525, outer: 590, color: "#344d99" },
    };
    const tierSeen = { lower: 0, middle: 0, upper: 0, vip: 0 };
    const point = (radius, angle) => {
        const radians = angle * Math.PI / 180;
        return [600 + Math.cos(radians) * radius, 450 + Math.sin(radians) * radius * .72];
    };
    const sectorPath = (inner, outer, start, end) => {
        const a = point(inner, start), b = point(outer, start), c = point(outer, end), d = point(inner, end);
        return `M ${a[0]} ${a[1]} L ${b[0]} ${b[1]} L ${c[0]} ${c[1]} L ${d[0]} ${d[1]} Z`;
    };
    currentSectors.forEach((sector, index) => {
        const ring = sector.tier || "lower";
        const config = tierConfig[ring] || tierConfig.lower;
        const ringIndex = tierSeen[ring]++;
        const sectorAngle = 360 / config.count;
        const start = -90 + ringIndex * sectorAngle + 1.5;
        const end = -90 + (ringIndex + 1) * sectorAngle - 1.5;
        const allSeats = (sector.rows || []).flatMap(row => row.seats || []);
        const freeSeats = allSeats.filter(seat => seat.status === "FREE").length;
        const isFocused = focusedSector && String(focusedSector.id) === String(sector.id);
        const group = document.createElementNS(svgNs, "g");
        group.classList.add("arena-svg-sector");
        if (isFocused) group.classList.add("is-focused");
        if (focusedSector && !isFocused) group.classList.add("is-dimmed");
        group.setAttribute("role", "button");
        group.setAttribute("tabindex", "0");
        group.setAttribute("aria-label", `Abrir sector ${index + 1}, ${sector.name}`);
        const path = document.createElementNS(svgNs, "path");
        path.setAttribute("d", sectorPath(config.inner, config.outer, start, end));
        path.setAttribute("fill", config.color);
        path.setAttribute("stroke", isFocused ? "#ffffff" : "#e7edff");
        path.setAttribute("stroke-width", isFocused ? "7" : "3");
        group.appendChild(path);
        const labelPoint = point((config.inner + config.outer) / 2, (start + end) / 2);
        const label = document.createElementNS(svgNs, "text");
        label.setAttribute("x", labelPoint[0]);
        label.setAttribute("y", labelPoint[1] + 5);
        label.setAttribute("text-anchor", "middle");
        label.classList.add("arena-svg-sector-label");
        label.textContent = sector.code || String(index + 1).padStart(2, "0");
        group.appendChild(label);
        const title = document.createElementNS(svgNs, "title");
        title.textContent = `${sector.name} · ${freeSeats}/${allSeats.length} livres · ${formatPrice(sector.price_cents)}`;
        group.appendChild(title);
        if (showSeats) {
            const rowCount = Math.max(1, (sector.rows || []).length);
            (sector.rows || []).forEach((row, rowIndex) => {
                const radius = config.inner + 10 + ((config.outer - config.inner - 20) * rowIndex / Math.max(1, rowCount - 1));
                (row.seats || []).forEach((seat, seatIndex) => {
                    const angle = start + (end - start) * ((seatIndex + .5) / Math.max(1, row.seats.length));
                    const seatPoint = point(radius, angle);
                    const dot = document.createElementNS(svgNs, "circle");
                    dot.setAttribute("cx", seatPoint[0]);
                    dot.setAttribute("cy", seatPoint[1]);
                    dot.setAttribute("r", isFocused ? "5" : "3.5");
                    dot.classList.add("arena-svg-seat", getSeatClass(seat.status, selectedSeats.has(seat.id)));
                    if (seat.status === "FREE" || selectedSeats.has(seat.id)) {
                        dot.addEventListener("click", event => { event.stopPropagation(); toggleSeat(seat, row.row, sector); });
                    }
                    group.appendChild(dot);
                });
            });
        }
        const openSector = () => {
            if (arenaWasDragged) { arenaWasDragged = false; return; }
            focusedSectorId = sector.id;
            arenaZoom = 1.6;
            const canvasWidth = canvas.clientWidth || 760;
            const canvasHeight = canvas.clientHeight || 650;
            if (sector.geometry?.cx !== undefined) {
                arenaPan = {
                    x: canvasWidth / 2 - ((sector.geometry.cx / 1200) * canvasWidth * arenaZoom),
                    y: canvasHeight / 2 - ((sector.geometry.cy / 900) * canvasHeight * arenaZoom),
                };
            }
            renderSeatMap();
        };
        group.addEventListener("click", openSector);
        group.addEventListener("keydown", event => {
            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openSector(); }
        });
        svg.appendChild(group);
    });
    canvas.appendChild(svg);

    const positions = ["sector-top", "sector-top-right", "sector-right", "sector-bottom-right", "sector-bottom", "sector-bottom-left", "sector-left", "sector-top-left", "sector-inner-top", "sector-inner-right", "sector-inner-bottom", "sector-inner-left"];
    currentSectors.forEach((sector, index) => {
        const allSeats = (sector.rows || []).flatMap(row => row.seats || []);
        const freeSeats = allSeats.filter(seat => seat.status === "FREE").length;
        const isFocused = focusedSector && String(focusedSector.id) === String(sector.id);
        const sectorElement = document.createElement("div");
        sectorElement.className = `arena-sector tier-${sector.tier || "lower"} ${positions[index % positions.length]} ${isFocused ? "is-focused" : ""} ${focusedSector && !isFocused ? "is-dimmed" : ""}`;
        if (sector.geometry?.cx !== undefined) {
            sectorElement.style.left = `${(sector.geometry.cx / 1200) * 100}%`;
            sectorElement.style.top = `${(sector.geometry.cy / 900) * 100}%`;
            sectorElement.style.right = "auto";
            sectorElement.style.bottom = "auto";
            sectorElement.style.width = `${(sector.geometry.width / 1200) * 100}%`;
            sectorElement.style.height = `${(sector.geometry.height / 900) * 100}%`;
            sectorElement.style.minHeight = "0";
            sectorElement.style.transform = "translate(-50%, -50%)";
        }
        if (sector.geometry?.cx !== undefined) {
            sectorElement.style.left = `${(sector.geometry.cx / 1200) * 100}%`;
            sectorElement.style.top = `${(sector.geometry.cy / 900) * 100}%`;
            sectorElement.style.right = "auto";
            sectorElement.style.bottom = "auto";
            sectorElement.style.width = `${(sector.geometry.width / 1200) * 100}%`;
            sectorElement.style.height = `${(sector.geometry.height / 900) * 100}%`;
            sectorElement.style.minHeight = "0";
            sectorElement.style.transform = `translate(-50%, -50%) rotate(${sector.geometry.rotation || 0}deg)`;
        }
        sectorElement.tabIndex = 0;
        sectorElement.setAttribute("role", "button");
        sectorElement.setAttribute("aria-label", `Abrir sector ${index + 1}, ${sector.name}`);
        const openSector = () => { focusedSectorId = sector.id; arenaZoom = 1; renderSeatMap(); };
        sectorElement.addEventListener("click", openSector);
        sectorElement.addEventListener("keydown", event => {
            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openSector(); }
        });
        sectorElement.innerHTML = `<strong>${String(index + 1).padStart(2, "0")}</strong>
            <span class="arena-sector-name"></span><small>${formatPrice(sector.price_cents)}</small>
            <em class="arena-sector-status">${freeSeats} disponiveis · ${allSeats.length} lugares</em>`;
        sectorElement.querySelector(".arena-sector-name").textContent = sector.name;
        canvas.appendChild(sectorElement);
    });

    arena.appendChild(canvas);

    if (false && focusedSector) {
        const detail = document.createElement("section");
        detail.className = "sector-detail-panel";
        const back = document.createElement("button");
        back.type = "button";
        back.className = "sector-detail-back";
        back.textContent = "Voltar a planta";
        back.addEventListener("click", () => { focusedSectorId = null; arenaZoom = 1; renderSeatMap(); });
        const title = document.createElement("h3");
        title.textContent = `${focusedSector.name} - Sector ${String(currentSectors.indexOf(focusedSector) + 1).padStart(2, "0")}`;
        detail.append(back, title);
        (focusedSector.rows || []).forEach(row => {
            const rowElement = document.createElement("div");
            rowElement.className = "detail-seat-row";
            const rowLabel = document.createElement("strong");
            rowLabel.textContent = `Fila ${row.row}`;
            rowElement.appendChild(rowLabel);
            (row.seats || []).forEach(seat => rowElement.appendChild(createSeatButton(seat, row.row, focusedSector)));
            detail.appendChild(rowElement);
        });
        arena.appendChild(detail);
    }

    const hint = document.createElement("p");
    hint.className = "map-hint";
    hint.textContent = focusedSector
        ? "Estados: disponivel, seleccionado, vendido ou bloqueado."
        : "Clique num sector numerado para ver as filas e os estados dos assentos. Use os controlos ou a roda do rato para zoom.";
    arena.appendChild(hint);
    seatingMap.appendChild(arena);
}


function appendArenaSvg(canvas, focusedSector, showSeats) {
    const svgNs = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNs, "svg");
    svg.classList.add("arena-seating-svg");
    svg.setAttribute("viewBox", "0 0 1200 900");
    const mapWidth = seatingMap.clientWidth || 760;
    const canvasWidth = canvas.clientWidth || Math.min(760, mapWidth);
    const canvasHeight = canvas.clientHeight || (canvasWidth < 700
        ? Math.max(360, Math.min(520, canvasWidth * 1.42))
        : 650);
    const svgScale = Math.min(canvasWidth / 1200, canvasHeight / 900);
    const maxSeatScreenRadius = Math.min(7, 2.15 * arenaZoom);
    const tierLayouts = {
        lower: [245, 335, "#87a2e9"],
        middle: [325, 425, "#708cdb"],
        upper: [415, 515, "#5874c6"],
        vip: [525, 600, "#344d99"],
    };
    const tierCounts = currentSectors.reduce((counts, sector) => {
        const tier = sector.tier || "lower";
        counts[tier] = (counts[tier] || 0) + 1;
        return counts;
    }, {});
    const tiers = Object.fromEntries(Object.entries(tierLayouts).map(([tier, layout]) => [
        tier,
        [tierCounts[tier] || 1, ...layout],
    ]));
    const seen = { lower: 0, middle: 0, upper: 0, vip: 0 };
    const point = (radius, angle) => {
        const radians = angle * Math.PI / 180;
        return [600 + Math.cos(radians) * radius, 450 + Math.sin(radians) * radius * .72];
    };
    currentSectors.forEach((sector, index) => {
        const ring = sector.tier || "lower";
        const [count, inner, outer, color] = tiers[ring] || tiers.lower;
        const ringIndex = seen[ring]++;
        const step = 360 / count;
        const start = -90 + ringIndex * step + 1.5;
        const end = -90 + (ringIndex + 1) * step - 1.5;
        const allSeats = (sector.rows || []).flatMap(row => row.seats || []);
        const isFocused = focusedSector && String(focusedSector.id) === String(sector.id);
        const group = document.createElementNS(svgNs, "g");
        group.classList.add("arena-svg-sector");
        if (isFocused) group.classList.add("is-focused");
        if (focusedSector && !isFocused) group.classList.add("is-dimmed");
        if (!focusedSector) {
            group.setAttribute("role", "button");
            group.setAttribute("tabindex", "0");
            group.setAttribute("aria-label", `Abrir sector ${index + 1}, ${sector.name}`);
        }
        const p1 = point(inner, start), p2 = point(outer, start), p3 = point(outer, end), p4 = point(inner, end);
        const path = document.createElementNS(svgNs, "path");
        path.setAttribute("d", `M ${p1[0]} ${p1[1]} L ${p2[0]} ${p2[1]} L ${p3[0]} ${p3[1]} L ${p4[0]} ${p4[1]} Z`);
        path.setAttribute("fill", color);
        path.setAttribute("stroke", isFocused ? "#ffffff" : "#e7edff");
        path.setAttribute("stroke-width", isFocused ? "7" : "3");
        group.appendChild(path);
        const labelPoint = point((inner + outer) / 2, (start + end) / 2);
        const label = document.createElementNS(svgNs, "text");
        label.setAttribute("x", labelPoint[0]);
        label.setAttribute("y", labelPoint[1] + 5);
        label.setAttribute("text-anchor", "middle");
        label.classList.add("arena-svg-sector-label");
        label.textContent = sector.code || String(index + 1).padStart(2, "0");
        group.appendChild(label);
        const title = document.createElementNS(svgNs, "title");
        title.textContent = `${sector.name} · ${formatPrice(sector.price_cents)}`;
        group.appendChild(title);
        if (showSeats && (!focusedSector || isFocused)) {
            const rows = sector.rows || [];
            const rowInset = Math.min(7, (outer - inner) / Math.max(rows.length, 1) * 0.55);
            const rowDepth = Math.max(0, outer - inner - rowInset * 2);
            const middleAngle = (start + end) / 2 * Math.PI / 180;
            const tangentX = -Math.sin(middleAngle);
            const tangentY = Math.cos(middleAngle) * .72;
            const halfSectorAngle = (end - start) / 2 * Math.PI / 180;
            rows.forEach((row, rowIndex) => {
                const radius = inner + rowInset + rowDepth * ((rowIndex + .5) / Math.max(rows.length, 1));
                const seats = row.seats || [];
                const halfRowWidth = radius * Math.tan(halfSectorAngle) * .94;
                const seatSpacing = seats.length
                    ? (halfRowWidth * 2 / seats.length) * svgScale * arenaZoom
                    : maxSeatScreenRadius * 2;
                const seatRadius = Math.min(maxSeatScreenRadius, seatSpacing * .4) / (svgScale * arenaZoom);
                seats.forEach((seat, seatIndex) => {
                    const alongRow = seats.length
                        ? -halfRowWidth + ((seatIndex + .5) / seats.length) * halfRowWidth * 2
                        : 0;
                    const seatPoint = [
                        600 + Math.cos(middleAngle) * radius + tangentX * alongRow,
                        450 + Math.sin(middleAngle) * radius * .72 + tangentY * alongRow,
                    ];
                    const dot = document.createElementNS(svgNs, "circle");
                    dot.setAttribute("cx", seatPoint[0]);
                    dot.setAttribute("cy", seatPoint[1]);
                    dot.setAttribute("r", seatRadius.toFixed(2));
                    dot.classList.add("arena-svg-seat", getSeatClass(seat.status, selectedSeats.has(seat.id)));
                    dot.setAttribute("role", "button");
                    dot.setAttribute("tabindex", "0");
                    dot.setAttribute("aria-label", `Sector ${sector.name}, fila ${row.row}, assento ${seat.number}`);
                    if (seat.status === "FREE" || selectedSeats.has(seat.id)) {
                        dot.addEventListener("click", event => { event.stopPropagation(); toggleSeat(seat, row.row, sector); });
                        dot.addEventListener("keydown", event => {
                            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggleSeat(seat, row.row, sector); }
                        });
                    }
                    group.appendChild(dot);
                });
            });
        }
        const openSector = () => {
            if (arenaWasDragged) { arenaWasDragged = false; return; }
            focusedSectorId = sector.id;
            const sectorPoints = [p1, p2, p3, p4];
            const bounds = {
                width: Math.max(...sectorPoints.map(value => value[0])) - Math.min(...sectorPoints.map(value => value[0])),
                height: Math.max(...sectorPoints.map(value => value[1])) - Math.min(...sectorPoints.map(value => value[1])),
            };
            const displayScale = Math.min(canvasWidth / 1200, canvasHeight / 900);
            const fitX = (canvasWidth * .68) / Math.max(1, bounds.width * displayScale);
            const fitY = (canvasHeight * .68) / Math.max(1, bounds.height * displayScale);
            arenaZoom = Math.max(1.5, Math.min(6.5, fitX, fitY));
            const targetX = (canvasWidth - 1200 * displayScale) / 2 + labelPoint[0] * displayScale;
            const targetY = (canvasHeight - 900 * displayScale) / 2 + labelPoint[1] * displayScale;
            arenaPan = {
                x: -arenaZoom * (targetX - canvasWidth / 2),
                y: -arenaZoom * (targetY - canvasHeight / 2),
            };
            renderSeatMap();
        };
        if (!focusedSector) {
            group.addEventListener("click", openSector);
            group.addEventListener("keydown", event => {
                if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openSector(); }
            });
        }
        svg.appendChild(group);
    });
    canvas.appendChild(svg);
}

function renderTemplateMapV3() {
    const templateKey = currentEvent?.template_key || "basketball-arena";
    const isBasketball = currentEvent?.map_type?.includes("basketball") || templateKey === "basketball-arena" || isBasketballEvent();
    const isConference = currentEvent?.map_type?.includes("conference");
    const focusedSector = currentSectors.find(
        sector => String(sector.id) === String(focusedSectorId)
    );
    const showSeats = Boolean(focusedSector) || arenaZoom >= 1.2;
    const arena = document.createElement("div");
    arena.className = `basketball-arena ${templateKey} ${isBasketball ? "is-basketball" : "is-stadium"}`;
    arena.setAttribute("aria-label", "Mapa interativo da arena");

    const toolbar = document.createElement("div");
    toolbar.className = "map-toolbar";
    toolbar.innerHTML = `
        <span class="map-filter map-filter-active">${selectedSeats.size || 1} bilhete${selectedSeats.size === 1 ? "" : "s"}</span>
        <span class="map-filter">Preco</span>
        <span class="map-filter">Tipo de bilhete</span>
        <span class="map-state"><i class="map-state-dot free"></i>Livre</span>
        <span class="map-state"><i class="map-state-dot selected"></i>Selecionado</span>
        <span class="map-state"><i class="map-state-dot sold"></i>Vendido</span>
        <span class="map-state"><i class="map-state-dot blocked"></i>Bloqueado</span>
        <span class="map-zoom" aria-label="Controlo de zoom">
            <button type="button" data-zoom="out" aria-label="Diminuir zoom">-</button>
            <strong>${Math.round(arenaZoom * 100)}%</strong>
            <button type="button" data-zoom="in" aria-label="Aumentar zoom">+</button>
        </span>`;
    arena.appendChild(toolbar);

    const changeZoom = (amount) => {
        const previousZoom = arenaZoom;
        arenaZoom = Math.max(.8, Math.min(6.5, Number((arenaZoom + amount).toFixed(1))));
        if (focusedSector && previousZoom > 0) {
            arenaPan.x *= arenaZoom / previousZoom;
            arenaPan.y *= arenaZoom / previousZoom;
        }
        renderSeatMap();
    };
    toolbar.querySelector('[data-zoom="out"]').addEventListener("click", () => changeZoom(-.1));
    toolbar.querySelector('[data-zoom="in"]').addEventListener("click", () => changeZoom(.1));

    if (focusedSector) {
        const backToArena = document.createElement("button");
        backToArena.type = "button";
        backToArena.className = "map-focus-back";
        backToArena.textContent = "← Voltar à arena";
        backToArena.addEventListener("click", () => {
            focusedSectorId = null;
            arenaZoom = 1;
            arenaPan = { x: 0, y: 0 };
            renderSeatMap();
        });
        arena.insertBefore(backToArena, arena.firstChild);
    }

    if (false && focusedSector) {
        const detailView = document.createElement("section");
        detailView.className = "sector-focus-view";
        const header = document.createElement("div");
        header.className = "sector-focus-header";
        const back = document.createElement("button");
        back.type = "button";
        back.className = "sector-detail-back";
        back.textContent = "← Voltar à arena";
        back.addEventListener("click", () => {
            focusedSectorId = null;
            arenaZoom = 1;
            arenaPan = { x: 0, y: 0 };
            renderSeatMap();
        });
        const title = document.createElement("h3");
        title.textContent = `${focusedSector.code || "Sector"} · ${focusedSector.name}`;
        const seats = (focusedSector.rows || []).flatMap(row => row.seats || []);
        const free = seats.filter(seat => seat.status === "FREE").length;
        const meta = document.createElement("p");
        meta.textContent = `${free} livres de ${seats.length} lugares · ${formatPrice(focusedSector.price_cents)}`;
        header.append(back, title, meta);
        detailView.appendChild(header);

        const board = document.createElement("div");
        board.className = "sector-seat-board";
        (focusedSector.rows || []).forEach(row => {
            const rowElement = document.createElement("div");
            rowElement.className = "focus-seat-row";
            const rowLabel = document.createElement("span");
            rowLabel.className = "focus-row-label";
            rowLabel.textContent = row.row;
            rowElement.appendChild(rowLabel);
            const seatLine = document.createElement("div");
            seatLine.className = "focus-seat-line";
            (row.seats || []).forEach(seat => seatLine.appendChild(createSeatButton(seat, row.row, focusedSector)));
            rowElement.appendChild(seatLine);
            board.appendChild(rowElement);
        });
        detailView.appendChild(board);
        const focusHint = document.createElement("p");
        focusHint.className = "map-hint";
        focusHint.textContent = "Escolhe diretamente um assento. Verde livre · amarelo seleccionado · vermelho vendido · cinza bloqueado.";
        detailView.appendChild(focusHint);
        arena.appendChild(detailView);
        seatingMap.appendChild(arena);
        return;
    }

    const viewport = document.createElement("div");
    viewport.className = "arena-viewport";
    viewport.setAttribute("aria-label", "Planta navegavel do recinto");

    const canvas = document.createElement("div");
    canvas.className = `arena-canvas ${focusedSector ? "has-focus" : "is-overview"} ${showSeats ? "show-seat-detail" : ""}`;
    canvas.style.transform = `translate(${arenaPan.x}px, ${arenaPan.y}px) scale(${arenaZoom})`;

    const updatePan = (event) => {
        arenaPan.x += event.clientX - canvas._dragStartX;
        arenaPan.y += event.clientY - canvas._dragStartY;
        canvas._dragStartX = event.clientX;
        canvas._dragStartY = event.clientY;
        canvas.style.transform = `translate(${arenaPan.x}px, ${arenaPan.y}px) scale(${arenaZoom})`;
    };
    canvas.addEventListener("pointerdown", event => {
        if (event.target.closest?.(".arena-svg-seat")) return;
        if (event.button !== 0) return;
        arenaWasDragged = false;
        canvas._pointerDown = true;
        canvas._dragStartX = event.clientX;
        canvas._dragStartY = event.clientY;
        canvas._dragOriginX = event.clientX;
        canvas._dragOriginY = event.clientY;
        canvas.classList.add("is-panning");
    });
    canvas.addEventListener("pointermove", event => {
        if (!canvas._pointerDown || !(event.buttons & 1)) return;
        if (Math.abs(event.clientX - canvas._dragOriginX) > 4 || Math.abs(event.clientY - canvas._dragOriginY) > 4) {
            arenaWasDragged = true;
            if (!canvas.hasPointerCapture(event.pointerId)) canvas.setPointerCapture(event.pointerId);
            updatePan(event);
        }
    });
    canvas.addEventListener("pointerup", event => {
        canvas._pointerDown = false;
        if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
        canvas.classList.remove("is-panning");
    });
    canvas.addEventListener("pointercancel", event => {
        canvas._pointerDown = false;
        if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
        canvas.classList.remove("is-panning");
    });
    canvas.addEventListener("wheel", event => {
        event.preventDefault();
        changeZoom(event.deltaY < 0 ? .1 : -.1);
    }, { passive: false });

    const court = document.createElement("div");
    court.className = `basketball-court ${isBasketball ? "" : isConference ? "conference-hall" : "stadium-field"}`;
    const courtName = escapeHTML(currentEvent?.venue || "ARENA");
    court.innerHTML = isConference
        ? `<div class="court-key">${courtName}</div><div class="conference-stage"><span>PALCO / ECRÃ</span></div>`
        : `<div class="court-key">${courtName}</div>
            <div class="court-half court-half-left"></div><div class="court-half court-half-right"></div>
            <div class="court-center-circle"></div><div class="court-center-line"></div>
            <div class="court-hoop court-hoop-left"></div><div class="court-hoop court-hoop-right"></div>`;
    canvas.appendChild(court);

    appendArenaSvg(canvas, focusedSector, showSeats);

    const positions = ["sector-top", "sector-top-right", "sector-right", "sector-bottom-right", "sector-bottom", "sector-bottom-left", "sector-left", "sector-top-left", "sector-inner-top", "sector-inner-right", "sector-inner-bottom", "sector-inner-left"];
    currentSectors.forEach((sector, index) => {
        const allSeats = (sector.rows || []).flatMap(row => row.seats || []);
        const freeSeats = allSeats.filter(seat => seat.status === "FREE").length;
        const isFocused = focusedSector && String(focusedSector.id) === String(sector.id);
        const sectorElement = document.createElement("div");
        sectorElement.className = `arena-sector ${positions[index % positions.length]} ${isFocused ? "is-focused" : ""} ${focusedSector && !isFocused ? "is-dimmed" : ""}`;
        if (sector.geometry?.cx !== undefined) {
            sectorElement.style.left = `${(sector.geometry.cx / 1200) * 100}%`;
            sectorElement.style.top = `${(sector.geometry.cy / 900) * 100}%`;
            sectorElement.style.right = "auto";
            sectorElement.style.bottom = "auto";
            sectorElement.style.width = `${(sector.geometry.width / 1200) * 100}%`;
            sectorElement.style.height = `${(sector.geometry.height / 900) * 100}%`;
            sectorElement.style.minHeight = "0";
            sectorElement.style.transform = `translate(-50%, -50%) rotate(${sector.geometry.rotation || 0}deg)`;
        }
        sectorElement.tabIndex = 0;
        sectorElement.setAttribute("role", "button");
        sectorElement.setAttribute("aria-label", `Abrir sector ${index + 1}, ${sector.name}`);
        const openSector = () => {
            if (arenaWasDragged) { arenaWasDragged = false; return; }
            focusedSectorId = sector.id;
            arenaZoom = Math.max(arenaZoom, 1.2);
            renderSeatMap();
        };
        sectorElement.addEventListener("click", openSector);
        sectorElement.addEventListener("keydown", event => {
            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openSector(); }
        });
        sectorElement.innerHTML = `<strong>${String(index + 1).padStart(2, "0")}</strong>
            <span class="arena-sector-name"></span><small>${formatPrice(sector.price_cents)}</small>
            <em class="arena-sector-status">${freeSeats} disponiveis · ${allSeats.length} lugares</em>`;
        sectorElement.querySelector(".arena-sector-name").textContent = sector.name;

        const seatRows = document.createElement("div");
        seatRows.className = "arena-sector-seat-rows";
        (sector.rows || []).forEach(row => {
            const rowElement = document.createElement("div");
            rowElement.className = "arena-seat-row";
            (row.seats || []).forEach(seat => rowElement.appendChild(createSeatButton(seat, row.row, sector, true)));
            seatRows.appendChild(rowElement);
        });
        sectorElement.appendChild(seatRows);
        canvas.appendChild(sectorElement);
    });
    viewport.appendChild(canvas);
    arena.appendChild(viewport);

    if (false && focusedSector) {
        const detail = document.createElement("section");
        detail.className = "sector-detail-panel";
        const back = document.createElement("button");
        back.type = "button";
        back.className = "sector-detail-back";
        back.textContent = "Voltar a planta";
        back.addEventListener("click", () => { focusedSectorId = null; arenaZoom = 1; arenaPan = { x: 0, y: 0 }; renderSeatMap(); });
        const title = document.createElement("h3");
        title.textContent = `${focusedSector.name} - Sector ${String(currentSectors.indexOf(focusedSector) + 1).padStart(2, "0")}`;
        detail.append(back, title);
        (focusedSector.rows || []).forEach(row => {
            const rowElement = document.createElement("div");
            rowElement.className = "detail-seat-row";
            const rowLabel = document.createElement("strong");
            rowLabel.textContent = `Fila ${row.row}`;
            rowElement.appendChild(rowLabel);
            (row.seats || []).forEach(seat => rowElement.appendChild(createSeatButton(seat, row.row, focusedSector)));
            detail.appendChild(rowElement);
        });
        arena.appendChild(detail);
    }

    const hint = document.createElement("p");
    hint.className = "map-hint";
    hint.textContent = focusedSector
        ? "Estados: disponivel, seleccionado, vendido ou bloqueado."
        : "Aproxime para ver os assentos. Arraste para navegar e clique num sector para abrir os detalhes.";
    arena.appendChild(hint);
    seatingMap.appendChild(arena);
}


function getSeatPrice(seat, sector) {
    if (Number.isInteger(seat.price_cents)) {
        return seat.price_cents;
    }

    return Number.isInteger(sector.price_cents)
        ? sector.price_cents
        : 0;
}


function getSectorPriceLabel(sector) {
    const minimum = sector.price_min_cents ?? sector.price_cents;
    const maximum = sector.price_max_cents ?? sector.price_cents;

    if (!Number.isInteger(minimum)) {
        return "Preço indisponível";
    }

    if (minimum === maximum) {
        return formatPrice(minimum);
    }

    return `${formatPrice(minimum)}–${formatPrice(maximum)}`;
}


function getMapPriceBounds() {
    const prices = currentSectors.flatMap(sector =>
        (sector.rows || []).flatMap(row =>
            (row.seats || [])
                .filter(seat => seat.status === "FREE")
                .map(seat => getSeatPrice(seat, sector))
        )
    );

    if (prices.length === 0) {
        return { min: 0, max: 0 };
    }

    return {
        min: Math.min(...prices),
        max: Math.max(...prices),
    };
}


function isSeatFilteredOut(seat, sector) {
    return (
        seat.status === "FREE" &&
        !selectedSeats.has(seat.id) &&
        priceFilterMaxCents !== null &&
        getSeatPrice(seat, sector) > priceFilterMaxCents
    );
}


function normalizedPoint(point, width, height) {
    const x = Number(point?.x);
    const y = Number(point?.y);
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
        return null;
    }

    return { x: x * width, y: y * height };
}


function rectanglePoints(centerX, centerY, width, height, rotationDegrees) {
    const radians = rotationDegrees * Math.PI / 180;
    const cosine = Math.cos(radians);
    const sine = Math.sin(radians);

    return [
        [-width / 2, -height / 2],
        [width / 2, -height / 2],
        [width / 2, height / 2],
        [-width / 2, height / 2],
    ].map(([x, y]) => ({
        x: centerX + x * cosine - y * sine,
        y: centerY + x * sine + y * cosine,
    }));
}


function pointsPath(points, close = true) {
    if (points.length < (close ? 3 : 2)) {
        return null;
    }

    const path = `M ${points.map(point => `${point.x} ${point.y}`).join(" L ")}`;
    return close ? `${path} Z` : path;
}


function getGeometryPoints(geometry, width, height) {
    if (!geometry) {
        return null;
    }

    if (
        Number.isFinite(Number(geometry.cx)) &&
        Number.isFinite(Number(geometry.cy)) &&
        Number.isFinite(Number(geometry.width)) &&
        Number.isFinite(Number(geometry.height))
    ) {
        return rectanglePoints(
            Number(geometry.cx),
            Number(geometry.cy),
            Number(geometry.width),
            Number(geometry.height),
            Number(geometry.rotation) || 0,
        );
    }

    if (geometry.shape === "rectangle") {
        const center = normalizedPoint(geometry.center, width, height);
        if (!center) return null;
        return rectanglePoints(
            center.x,
            center.y,
            Number(geometry.width) * width,
            Number(geometry.height) * height,
            Number(geometry.rotation_deg) || 0,
        );
    }

    if (geometry.shape === "polygon" && Array.isArray(geometry.points)) {
        const points = geometry.points.map(point =>
            normalizedPoint(point, width, height)
        );
        return points.every(Boolean) ? points : null;
    }

    return null;
}


function geometryPath(geometry, width, height) {
    if (!geometry) {
        return null;
    }

    const points = getGeometryPoints(geometry, width, height);
    if (points) {
        return pointsPath(points);
    }

    if (geometry.shape === "circle") {
        const center = normalizedPoint(geometry.center, width, height);
        const radius = Number(geometry.radius) * Math.min(width, height);
        if (!center || !Number.isFinite(radius) || radius <= 0) return null;
        return [
            `M ${center.x - radius} ${center.y}`,
            `a ${radius} ${radius} 0 1 0 ${radius * 2} 0`,
            `a ${radius} ${radius} 0 1 0 ${-radius * 2} 0 Z`,
        ].join(" ");
    }

    if (geometry.shape === "arc") {
        const center = normalizedPoint(geometry.center, width, height);
        const outerRadius = Number(geometry.outer_radius) * Math.min(width, height);
        const innerRadius = Number(geometry.inner_radius || 0) * Math.min(width, height);
        const start = Number(geometry.start_angle_deg);
        const end = Number(geometry.end_angle_deg);
        if (
            !center ||
            !Number.isFinite(outerRadius) ||
            outerRadius <= 0 ||
            !Number.isFinite(start) ||
            !Number.isFinite(end)
        ) {
            return null;
        }

        const clockwise = geometry.clockwise !== false;
        const sweep = clockwise
            ? (end - start + 360) % 360
            : (start - end + 360) % 360;
        const largeArc = sweep > 180 ? 1 : 0;
        const sweepFlag = clockwise ? 1 : 0;
        const pointAt = (radius, angle) => ({
            x: center.x + Math.cos(angle * Math.PI / 180) * radius,
            y: center.y + Math.sin(angle * Math.PI / 180) * radius,
        });
        const outerStart = pointAt(outerRadius, start);
        const outerEnd = pointAt(outerRadius, end);
        const arcPath = [
            `M ${outerStart.x} ${outerStart.y}`,
            `A ${outerRadius} ${outerRadius} 0 ${largeArc} ${sweepFlag} ${outerEnd.x} ${outerEnd.y}`,
        ];

        if (innerRadius > 0) {
            const innerEnd = pointAt(innerRadius, end);
            const innerStart = pointAt(innerRadius, start);
            arcPath.push(
                `L ${innerEnd.x} ${innerEnd.y}`,
                `A ${innerRadius} ${innerRadius} 0 ${largeArc} ${sweepFlag ? 0 : 1} ${innerStart.x} ${innerStart.y}`,
                "Z",
            );
        } else {
            arcPath.push(`L ${center.x} ${center.y}`, "Z");
        }
        return arcPath.join(" ");
    }

    return null;
}


function geometryCenter(geometry, width, height) {
    if (
        Number.isFinite(Number(geometry?.cx)) &&
        Number.isFinite(Number(geometry?.cy))
    ) {
        return { x: Number(geometry.cx), y: Number(geometry.cy) };
    }

    if (geometry?.shape === "arc") {
        const center = normalizedPoint(geometry.center, width, height);
        const innerRadius = Number(geometry.inner_radius || 0) *
            Math.min(width, height);
        const outerRadius = Number(geometry.outer_radius) *
            Math.min(width, height);
        const start = Number(geometry.start_angle_deg);
        const end = Number(geometry.end_angle_deg);
        if (
            !center ||
            !Number.isFinite(innerRadius) ||
            !Number.isFinite(outerRadius) ||
            !Number.isFinite(start) ||
            !Number.isFinite(end)
        ) {
            return null;
        }
        const clockwise = geometry.clockwise !== false;
        const sweep = clockwise
            ? (end - start + 360) % 360
            : (start - end + 360) % 360;
        const middleAngle = (
            start + (clockwise ? sweep / 2 : -sweep / 2)
        ) * Math.PI / 180;
        const radius = (innerRadius + outerRadius) / 2;
        return {
            x: center.x + Math.cos(middleAngle) * radius,
            y: center.y + Math.sin(middleAngle) * radius,
        };
    }

    if (geometry?.center) {
        return normalizedPoint(geometry.center, width, height);
    }

    if (geometry?.shape === "polygon" && Array.isArray(geometry.points)) {
        const points = geometry.points.map(point =>
            normalizedPoint(point, width, height)
        );
        if (!points.every(Boolean)) return null;
        return {
            x: points.reduce((sum, point) => sum + point.x, 0) / points.length,
            y: points.reduce((sum, point) => sum + point.y, 0) / points.length,
        };
    }

    return null;
}


function geometryBounds(geometry, width, height) {
    const points = getGeometryPoints(geometry, width, height);
    if (points) {
        return {
            left: Math.min(...points.map(point => point.x)),
            right: Math.max(...points.map(point => point.x)),
            top: Math.min(...points.map(point => point.y)),
            bottom: Math.max(...points.map(point => point.y)),
        };
    }

    if (geometry?.shape === "arc") {
        const center = normalizedPoint(geometry.center, width, height);
        const outerRadius = Number(geometry.outer_radius) *
            Math.min(width, height);
        const innerRadius = Number(geometry.inner_radius || 0) *
            Math.min(width, height);
        const start = Number(geometry.start_angle_deg);
        const end = Number(geometry.end_angle_deg);
        if (
            !center ||
            !Number.isFinite(outerRadius) ||
            outerRadius <= 0 ||
            !Number.isFinite(innerRadius) ||
            !Number.isFinite(start) ||
            !Number.isFinite(end)
        ) {
            return null;
        }

        const clockwise = geometry.clockwise !== false;
        const sweep = clockwise
            ? (end - start + 360) % 360
            : (start - end + 360) % 360;
        const angles = [start, end];
        [0, 90, 180, 270].forEach(angle => {
            const distance = clockwise
                ? (angle - start + 360) % 360
                : (start - angle + 360) % 360;
            if (distance <= sweep) angles.push(angle);
        });
        const radii = innerRadius > 0
            ? [innerRadius, outerRadius]
            : [0, outerRadius];
        const arcPoints = angles.flatMap(angle =>
            radii.map(radius => ({
                x: center.x + Math.cos(angle * Math.PI / 180) * radius,
                y: center.y + Math.sin(angle * Math.PI / 180) * radius,
            }))
        );
        return {
            left: Math.min(...arcPoints.map(point => point.x)),
            right: Math.max(...arcPoints.map(point => point.x)),
            top: Math.min(...arcPoints.map(point => point.y)),
            bottom: Math.max(...arcPoints.map(point => point.y)),
        };
    }

    const center = geometryCenter(geometry, width, height);
    if (!center) return null;

    const radius = geometry.shape === "circle"
        ? Number(geometry.radius) * Math.min(width, height)
        : geometry.shape === "arc"
            ? Number(geometry.outer_radius) * Math.min(width, height)
            : null;
    if (!Number.isFinite(radius)) {
        return { left: center.x, right: center.x, top: center.y, bottom: center.y };
    }

    return {
        left: center.x - radius,
        right: center.x + radius,
        top: center.y - radius,
        bottom: center.y + radius,
    };
}


function rowPolylinePoints(row, width, height) {
    if (row.geometry?.shape !== "polyline" || !Array.isArray(row.geometry.points)) {
        return null;
    }
    const points = row.geometry.points.map(point =>
        normalizedPoint(point, width, height)
    );
    return points.length >= 2 && points.every(Boolean) ? points : null;
}


function interpolatePolyline(points, fraction) {
    const lengths = [];
    let totalLength = 0;
    for (let index = 1; index < points.length; index += 1) {
        const length = Math.hypot(
            points[index].x - points[index - 1].x,
            points[index].y - points[index - 1].y,
        );
        lengths.push(length);
        totalLength += length;
    }
    if (totalLength === 0) return points[0];

    let remaining = totalLength * fraction;
    for (let index = 0; index < lengths.length; index += 1) {
        if (remaining <= lengths[index] || index === lengths.length - 1) {
            const segmentLength = lengths[index] || 1;
            const progress = Math.min(1, remaining / segmentLength);
            return {
                x: points[index].x + (points[index + 1].x - points[index].x) * progress,
                y: points[index].y + (points[index + 1].y - points[index].y) * progress,
            };
        }
        remaining -= lengths[index];
    }
    return points[points.length - 1];
}


function seatGeometryPosition(seat, row, sector, seatIndex, width, height) {
    const seatGeometry = seat.geometry || {};
    const position = seatGeometry.position || (
        Number.isFinite(Number(seatGeometry.x)) &&
        Number.isFinite(Number(seatGeometry.y))
            ? seatGeometry
            : null
    );
    if (position) {
        const normalized = normalizedPoint(position, width, height);
        if (normalized) return normalized;
    }

    const rowPoints = rowPolylinePoints(row, width, height);
    if (rowPoints) {
        const fraction = row.seats.length <= 1
            ? 0.5
            : seatIndex / (row.seats.length - 1);
        return interpolatePolyline(rowPoints, fraction);
    }

    const geometry = sector.geometry;
    const radius = Number(seatGeometry.radius);
    const angle = Number(seatGeometry.angle);
    if (
        Number.isFinite(Number(geometry?.cx)) &&
        Number.isFinite(Number(geometry?.cy)) &&
        Number.isFinite(Number(geometry?.width)) &&
        Number.isFinite(Number(geometry?.height)) &&
        Number.isFinite(radius) &&
        Number.isFinite(angle)
    ) {
        const radialAngle = ((Number(geometry.rotation) || 0) - 90) * Math.PI / 180;
        const radialOffset = (radius - 0.5) * Number(geometry.height);
        const tangentOffset = angle * Number(geometry.width);
        return {
            x: Number(geometry.cx) +
                Math.cos(radialAngle) * radialOffset -
                Math.sin(radialAngle) * tangentOffset,
            y: Number(geometry.cy) +
                Math.sin(radialAngle) * radialOffset +
                Math.cos(radialAngle) * tangentOffset,
        };
    }

    return null;
}


function updateTicketQuantityControls(container = seatingMap) {
    const quantity = container.querySelector("[data-ticket-quantity]");
    if (!quantity) return;
    quantity.textContent = String(ticketQuantity);

    const decrease = container.querySelector("[data-quantity-decrease]");
    const increase = container.querySelector("[data-quantity-increase]");
    if (decrease) {
        decrease.disabled = ticketQuantity <= Math.max(1, selectedSeats.size);
    }
    if (increase) {
        increase.disabled = ticketQuantity >= MAX_SEATS_PER_ORDER;
    }
}


function addSeatListFallback(container, sectors) {
    if (sectors.length === 0) return;

    const section = document.createElement("section");
    section.className = "map-seat-fallback";
    const title = document.createElement("h3");
    title.textContent = "Lugares sem posição de mapa";
    const description = document.createElement("p");
    description.textContent =
        "Estes lugares continuam disponíveis para selecção pela lista.";
    section.append(title, description);

    sectors.forEach(sector => {
        const sectorHeading = document.createElement("h4");
        sectorHeading.textContent =
            `${sector.name} · ${getSectorPriceLabel(sector)}`;
        section.appendChild(sectorHeading);
        (sector.rows || []).forEach(row => {
            const rowSection = document.createElement("div");
            rowSection.className = "map-seat-fallback-row";
            const rowLabel = document.createElement("strong");
            rowLabel.textContent = `Fila ${row.row}`;
            rowSection.appendChild(rowLabel);
            (row.seats || []).forEach(seat => {
                rowSection.appendChild(
                    createSeatButton(seat, row.row, sector)
                );
            });
            section.appendChild(rowSection);
        });
    });

    container.appendChild(section);
}


function createSeatMapToolbar(
    includeZoom = false,
    onZoomChange = null,
    onResetView = null,
) {
    const toolbar = document.createElement("div");
    toolbar.className = "map-toolbar";
    toolbar.innerHTML = `
        <div class="ticket-quantity-control" role="group" aria-label="Quantidade de bilhetes">
            <span>Bilhetes</span>
            <button type="button" data-quantity-decrease aria-label="Diminuir quantidade">−</button>
            <output data-ticket-quantity aria-live="polite">${ticketQuantity}</output>
            <button type="button" data-quantity-increase aria-label="Aumentar quantidade">+</button>
        </div>
        <label class="price-filter">
            <span>Preço máximo: <output data-price-output></output></span>
            <input data-price-filter type="range" aria-label="Preço máximo dos lugares">
        </label>
        <button type="button" class="map-filter-reset" data-price-reset>Limpar preço</button>
        <span class="map-state"><i class="map-state-dot free" aria-hidden="true"></i>Livre</span>
        <span class="map-state"><i class="map-state-dot selected" aria-hidden="true"></i>Seleccionado</span>
        <span class="map-state"><i class="map-state-dot sold" aria-hidden="true"></i>Vendido</span>
        <span class="map-state"><i class="map-state-dot blocked" aria-hidden="true"></i>Bloqueado</span>`;

    if (includeZoom) {
        const zoom = document.createElement("span");
        zoom.className = "map-zoom";
        zoom.setAttribute("aria-label", "Controlo de zoom");
        zoom.innerHTML = `
            <button type="button" data-zoom="out" aria-label="Diminuir zoom">−</button>
            <strong>${Math.round(arenaZoom * 100)}%</strong>
            <button type="button" data-zoom="in" aria-label="Aumentar zoom">+</button>
            ${onResetView ? '<button type="button" data-zoom-reset aria-label="Repor vista geral">↺</button>' : ""}`;
        toolbar.appendChild(zoom);

        const changeZoom = amount => {
            if (onZoomChange) {
                onZoomChange(amount);
                return;
            }
            const previousZoom = arenaZoom;
            arenaZoom = Math.max(
                0.8,
                Math.min(6.5, Number((arenaZoom + amount).toFixed(1))),
            );
            if (focusedSectorId !== null && previousZoom > 0) {
                arenaPan.x *= arenaZoom / previousZoom;
                arenaPan.y *= arenaZoom / previousZoom;
            }
            renderSeatMap();
        };
        zoom.querySelector('[data-zoom="out"]').addEventListener(
            "click",
            () => changeZoom(-0.1),
        );
        zoom.querySelector('[data-zoom="in"]').addEventListener(
            "click",
            () => changeZoom(0.1),
        );
        zoom.querySelector("[data-zoom-reset]")?.addEventListener(
            "click",
            onResetView,
        );
    }

    const bounds = getMapPriceBounds();
    const priceInput = toolbar.querySelector("[data-price-filter]");
    const priceOutput = toolbar.querySelector("[data-price-output]");
    const priceReset = toolbar.querySelector("[data-price-reset]");
    if (priceFilterMaxCents !== null) {
        if (priceFilterMaxCents >= bounds.max) {
            priceFilterMaxCents = null;
        } else {
            priceFilterMaxCents = Math.max(bounds.min, priceFilterMaxCents);
        }
    }
    const effectiveLimit = priceFilterMaxCents === null
        ? bounds.max
        : priceFilterMaxCents;
    priceInput.min = String(bounds.min);
    priceInput.max = String(bounds.max);
    priceInput.step = "100";
    priceInput.value = String(effectiveLimit);
    priceInput.disabled = bounds.max <= bounds.min;
    priceOutput.textContent = priceFilterMaxCents === null ||
        effectiveLimit >= bounds.max
        ? "Todos"
        : formatPrice(effectiveLimit);
    priceInput.setAttribute("aria-valuetext", priceOutput.textContent);
    priceReset.disabled = priceFilterMaxCents === null ||
        effectiveLimit >= bounds.max;
    priceInput.addEventListener("input", () => {
        priceOutput.textContent = formatPrice(Number(priceInput.value));
        priceInput.setAttribute("aria-valuetext", priceOutput.textContent);
    });
    priceInput.addEventListener("change", () => {
        const selectedLimit = Number(priceInput.value);
        priceFilterMaxCents = selectedLimit >= bounds.max
            ? null
            : selectedLimit;
        renderSeatMap();
    });
    priceReset.addEventListener("click", () => {
        priceFilterMaxCents = null;
        renderSeatMap();
    });

    toolbar.querySelector("[data-quantity-decrease]").addEventListener(
        "click",
        () => {
            ticketQuantity = Math.max(
                Math.max(1, selectedSeats.size),
                ticketQuantity - 1,
            );
            updateTicketQuantityControls();
            updateSelectionSummary();
        },
    );
    toolbar.querySelector("[data-quantity-increase]").addEventListener(
        "click",
        () => {
            ticketQuantity = Math.min(MAX_SEATS_PER_ORDER, ticketQuantity + 1);
            updateTicketQuantityControls();
            updateSelectionSummary();
        },
    );

    return toolbar;
}


function renderVenueGeometryMap() {
    const width = Number(currentVenue?.canvas_width) || 1200;
    const height = Number(currentVenue?.canvas_height) || 900;
    const focusedSector = currentSectors.find(
        sector => String(sector.id) === String(focusedSectorId)
    );
    const showSeats = Boolean(focusedSector) || arenaZoom >= 1.2;
    const arena = document.createElement("div");
    arena.className = "basketball-arena geometry-map";
    arena.setAttribute("aria-label", `Mapa de ${currentVenue?.name || "recinto"}`);

    const viewport = document.createElement("div");
    viewport.className = "arena-viewport";
    viewport.setAttribute("aria-label", "Planta navegável do recinto");
    const canvasWidth = Math.min(760, seatingMap.clientWidth || 760);
    viewport.style.height = `${Math.max(220, canvasWidth * height / width)}px`;

    const canvas = document.createElement("div");
    canvas.className = `arena-canvas ${focusedSector ? "has-focus" : "is-overview"}`;
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    canvas.style.transform = `translate3d(${arenaPan.x}px, ${arenaPan.y}px, 0) scale(${arenaZoom})`;

    let transformFrame = 0;
    const queueTransform = () => {
        if (transformFrame) return;
        transformFrame = requestAnimationFrame(() => {
            transformFrame = 0;
            canvas.style.transform =
                `translate3d(${arenaPan.x}px, ${arenaPan.y}px, 0) scale(${arenaZoom})`;
        });
    };
    const touchPointers = new Map();
    let pinchStart = null;
    let pinchSeatVisibilityStart = null;
    const getViewportPoint = event => {
        const bounds = viewport.getBoundingClientRect();
        return {
            x: event.clientX - bounds.left,
            y: event.clientY - bounds.top,
            clientX: event.clientX,
            clientY: event.clientY,
        };
    };
    const changeZoom = (amount, focalPoint = null) => {
        const previousZoom = arenaZoom;
        const nextZoom = Math.max(
            0.8,
            Math.min(6.5, Number((previousZoom + amount).toFixed(3))),
        );
        if (nextZoom === previousZoom) return;

        const zoomRatio = nextZoom / previousZoom;
        const focusX = focalPoint?.x ?? canvas.clientWidth / 2;
        const focusY = focalPoint?.y ?? canvas.clientHeight / 2;
        arenaPan.x = (focusX - canvas.clientWidth / 2) -
            zoomRatio * (focusX - canvas.clientWidth / 2 - arenaPan.x);
        arenaPan.y = (focusY - canvas.clientHeight / 2) -
            zoomRatio * (focusY - canvas.clientHeight / 2 - arenaPan.y);
        arenaZoom = nextZoom;

        if (!focusedSector && (previousZoom < 1.2) !== (nextZoom < 1.2)) {
            if (transformFrame) {
                cancelAnimationFrame(transformFrame);
                transformFrame = 0;
            }
            renderSeatMap();
            return;
        }

        const zoomLabel = seatingMap.querySelector(".map-zoom strong");
        if (zoomLabel) zoomLabel.textContent = `${Math.round(arenaZoom * 100)}%`;
        queueTransform();
    };

    const toolbar = createSeatMapToolbar(true, changeZoom, () => {
        focusedSectorId = null;
        arenaZoom = 1;
        arenaPan = { x: 0, y: 0 };
        renderSeatMap();
    });
    arena.appendChild(toolbar);
    updateTicketQuantityControls(arena);

    if (focusedSector) {
        const backToArena = document.createElement("button");
        backToArena.type = "button";
        backToArena.className = "map-focus-back";
        backToArena.textContent = "← Voltar à arena";
        backToArena.addEventListener("click", () => {
            focusedSectorId = null;
            arenaZoom = 1;
            arenaPan = { x: 0, y: 0 };
            renderSeatMap();
        });
        arena.appendChild(backToArena);
    }

    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.classList.add("arena-seating-svg");
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("role", "group");
    svg.setAttribute("aria-label", "Sectores e lugares do recinto");

    (currentVenue.surfaces || []).forEach(surface => {
        const pathData = geometryPath(surface.geometry, width, height);
        if (!pathData) return;
        const path = document.createElementNS(svg.namespaceURI, "path");
        path.setAttribute("d", pathData);
        path.classList.add("arena-svg-surface");
        path.setAttribute("aria-label", surface.name);
        svg.appendChild(path);
    });

    const courtGeometry = currentVenue.court_geometry || {};
    if (
        courtGeometry.shape === "basketball-court" ||
        currentVenue.map_type === "basketball-arena"
    ) {
        const courtWidth = Number(courtGeometry.width) > 0
            ? Number(courtGeometry.width)
            : Math.min(width * 0.32, height * 0.62);
        const courtHeight = Number(courtGeometry.height) > 0
            ? Number(courtGeometry.height)
            : courtWidth * 0.56;
        const left = Number.isFinite(Number(courtGeometry.x))
            ? Number(courtGeometry.x)
            : (width - courtWidth) / 2;
        const top = Number.isFinite(Number(courtGeometry.y))
            ? Number(courtGeometry.y)
            : (height - courtHeight) / 2;
        const court = document.createElementNS(svg.namespaceURI, "g");
        court.classList.add("arena-svg-court");
        court.setAttribute("role", "img");
        court.setAttribute("aria-label", "Campo de basquetebol");

        const floor = document.createElementNS(svg.namespaceURI, "rect");
        floor.setAttribute("x", String(left));
        floor.setAttribute("y", String(top));
        floor.setAttribute("width", String(courtWidth));
        floor.setAttribute("height", String(courtHeight));
        floor.setAttribute("rx", String(courtHeight * 0.035));
        floor.classList.add("arena-svg-court-floor");
        court.appendChild(floor);

        const marking = (tagName, attributes, className = "arena-svg-court-marking") => {
            const element = document.createElementNS(svg.namespaceURI, tagName);
            Object.entries(attributes).forEach(([name, value]) => {
                element.setAttribute(name, String(value));
            });
            element.classList.add(className);
            court.appendChild(element);
        };
        const keyWidth = courtWidth * 0.16;
        const keyHeight = courtHeight * 0.52;
        marking("line", {
            x1: width / 2,
            y1: top,
            x2: width / 2,
            y2: top + courtHeight,
        });
        marking("circle", {
            cx: width / 2,
            cy: top + courtHeight / 2,
            r: courtHeight * 0.14,
        });
        [left, left + courtWidth - keyWidth].forEach(keyLeft => {
            marking("rect", {
                x: keyLeft,
                y: top + (courtHeight - keyHeight) / 2,
                width: keyWidth,
                height: keyHeight,
            }, "arena-svg-court-key");
        });
        [left + courtWidth * 0.11, left + courtWidth * 0.89].forEach(hoopX => {
            marking("circle", {
                cx: hoopX,
                cy: top + courtHeight / 2,
                r: courtHeight * 0.025,
            }, "arena-svg-court-hoop");
        });
        svg.appendChild(court);
    }

    const unplacedSectors = [];
    const sectorColors = {
        lower: "#87a2e9",
        middle: "#708cdb",
        upper: "#5874c6",
        vip: "#344d99",
    };
    currentSectors.forEach(sector => {
        const sectorPath = geometryPath(sector.geometry, width, height);
        const sectorCenter = geometryCenter(sector.geometry, width, height);
        if (!sectorPath || !sectorCenter) {
            unplacedSectors.push(sector);
            return;
        }

        const group = document.createElementNS(svg.namespaceURI, "g");
        group.classList.add("arena-svg-sector");
        if (focusedSector && String(focusedSector.id) === String(sector.id)) {
            group.classList.add("is-focused");
        } else if (focusedSector) {
            group.classList.add("is-dimmed");
        }
        if (!focusedSector) {
            group.setAttribute("role", "button");
            group.setAttribute("tabindex", "0");
            group.setAttribute(
                "aria-label",
                `Abrir sector ${sector.name}. ${getSectorPriceLabel(sector)}`,
            );
        }

        const path = document.createElementNS(svg.namespaceURI, "path");
        path.setAttribute("d", sectorPath);
        path.setAttribute(
            "fill",
            sectorColors[sector.tier] || "#718096",
        );
        path.classList.add("arena-svg-sector-shape");
        group.appendChild(path);

        const title = document.createElementNS(svg.namespaceURI, "title");
        title.textContent = `${sector.name} · ${getSectorPriceLabel(sector)}`;
        group.appendChild(title);

        const label = document.createElementNS(svg.namespaceURI, "text");
        label.setAttribute("x", String(sectorCenter.x));
        label.setAttribute("y", String(sectorCenter.y));
        label.setAttribute("text-anchor", "middle");
        label.classList.add("arena-svg-sector-label");
        label.textContent = sector.code || sector.name;
        group.appendChild(label);

        const isFocused = focusedSector &&
            String(focusedSector.id) === String(sector.id);
        const unplacedSeatIds = new Set();
        if (showSeats && (!focusedSector || isFocused)) {
            (sector.rows || []).forEach(row => {
                const rowPoints = rowPolylinePoints(row, width, height);
                if (rowPoints) {
                    const rowPath = document.createElementNS(svg.namespaceURI, "path");
                    rowPath.setAttribute("d", pointsPath(rowPoints, false));
                    rowPath.classList.add("arena-svg-row");
                    group.appendChild(rowPath);
                }

                (row.seats || []).forEach((seat, seatIndex) => {
                    const position = seatGeometryPosition(
                        seat,
                        row,
                        sector,
                        seatIndex,
                        width,
                        height,
                    );
                    if (!position) {
                        unplacedSeatIds.add(seat.id);
                        return;
                    }

                    const selected = selectedSeats.has(seat.id);
                    const filtered = isSeatFilteredOut(seat, sector);
                    const interactive = (
                        seat.status === "FREE" &&
                        !filtered &&
                        (selected || selectedSeats.size < ticketQuantity)
                    ) || selected;
                    const dot = document.createElementNS(svg.namespaceURI, "circle");
                    dot.setAttribute("cx", String(position.x));
                    dot.setAttribute("cy", String(position.y));
                    dot.setAttribute(
                        "r",
                        String(Math.max(1.6, Math.min(8, 4 / arenaZoom))),
                    );
                    dot.classList.add(
                        "arena-svg-seat",
                        getSeatClass(seat.status, selected),
                    );
                    if (filtered) dot.classList.add("price-filtered");
                    dot.setAttribute("role", "button");
                    dot.setAttribute("tabindex", interactive ? "0" : "-1");
                    dot.setAttribute("aria-disabled", String(!interactive));
                    dot.setAttribute("aria-pressed", String(selected));
                    const seatPrice = getSeatPrice(seat, sector);
                    const seatLabel =
                        `${sector.name}, fila ${row.row}, lugar ${seat.number}, ` +
                        `${seat.status === "FREE" ? "livre" : seat.status.toLowerCase()}, ` +
                        `${formatPrice(seatPrice)}`;
                    dot.setAttribute("aria-label", seatLabel);
                    dot.setAttribute("title", seatLabel);
                    if (interactive) {
                        dot.addEventListener("click", event => {
                            event.stopPropagation();
                            toggleSeat(seat, row.row, sector);
                        });
                        dot.addEventListener("keydown", event => {
                            if (event.key === "Enter" || event.key === " ") {
                                event.preventDefault();
                                toggleSeat(seat, row.row, sector);
                            }
                        });
                    }
                    group.appendChild(dot);
                });
            });
        }

        if (unplacedSeatIds.size > 0) {
            const fallbackRows = (sector.rows || [])
                .map(row => ({
                    ...row,
                    seats: (row.seats || []).filter(seat =>
                        unplacedSeatIds.has(seat.id)
                    ),
                }))
                .filter(row => row.seats.length > 0);
            unplacedSectors.push({ ...sector, rows: fallbackRows });
        }

        const openSector = () => {
            if (arenaWasDragged) {
                arenaWasDragged = false;
                return;
            }
            focusedSectorId = sector.id;
            const bounds = geometryBounds(sector.geometry, width, height);
            const mapScale = Math.min(canvasWidth / width, viewport.clientHeight / height);
            if (bounds && bounds.right > bounds.left && bounds.bottom > bounds.top) {
                const fitX = (canvasWidth * 0.68) /
                    ((bounds.right - bounds.left) * mapScale);
                const fitY = (viewport.clientHeight * 0.68) /
                    ((bounds.bottom - bounds.top) * mapScale);
                arenaZoom = Math.max(1.5, Math.min(6.5, fitX, fitY));
                const centerX = (bounds.left + bounds.right) / 2;
                const centerY = (bounds.top + bounds.bottom) / 2;
                const targetX = centerX * mapScale;
                const targetY = centerY * mapScale;
                arenaPan = {
                    x: -arenaZoom * (targetX - canvasWidth / 2),
                    y: -arenaZoom * (targetY - viewport.clientHeight / 2),
                };
            } else {
                arenaZoom = 2;
            }
            renderSeatMap();
        };
        if (!focusedSector) {
            group.addEventListener("click", openSector);
            group.addEventListener("keydown", event => {
                if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    openSector();
                }
            });
        }

        svg.appendChild(group);
    });

    canvas.addEventListener("pointerdown", event => {
        if (event.target.closest?.(".arena-svg-seat")) return;
        if (event.pointerType === "touch") {
            const point = getViewportPoint(event);
            touchPointers.set(event.pointerId, point);
            canvas.setPointerCapture(event.pointerId);
            if (touchPointers.size === 1) {
                arenaWasDragged = false;
                canvas._pointerDown = true;
                canvas._dragStartX = event.clientX;
                canvas._dragStartY = event.clientY;
                canvas._dragOriginX = event.clientX;
                canvas._dragOriginY = event.clientY;
                canvas.classList.add("is-panning");
            } else if (touchPointers.size === 2) {
                const [first, second] = [...touchPointers.values()];
                const dx = second.x - first.x;
                const dy = second.y - first.y;
                pinchStart = {
                    distance: Math.max(1, Math.hypot(dx, dy)),
                    midpoint: {
                        x: (first.x + second.x) / 2,
                        y: (first.y + second.y) / 2,
                    },
                    zoom: arenaZoom,
                    pan: { ...arenaPan },
                };
                pinchSeatVisibilityStart = Boolean(focusedSector) || arenaZoom >= 1.2;
                canvas._pointerDown = false;
                arenaWasDragged = true;
                touchPointers.forEach((_point, pointerId) => {
                    if (!canvas.hasPointerCapture(pointerId)) {
                        canvas.setPointerCapture(pointerId);
                    }
                });
            }
            return;
        }
        if (event.button !== 0) return;
        arenaWasDragged = false;
        canvas._pointerDown = true;
        canvas._dragStartX = event.clientX;
        canvas._dragStartY = event.clientY;
        canvas._dragOriginX = event.clientX;
        canvas._dragOriginY = event.clientY;
        canvas.classList.add("is-panning");
    });
    canvas.addEventListener("pointermove", event => {
        if (
            event.pointerType === "touch" &&
            touchPointers.has(event.pointerId)
        ) {
            const point = getViewportPoint(event);
            touchPointers.set(event.pointerId, point);
            if (touchPointers.size >= 2 && pinchStart) {
                const [first, second] = [...touchPointers.values()];
                const dx = second.x - first.x;
                const dy = second.y - first.y;
                const midpoint = {
                    x: (first.x + second.x) / 2,
                    y: (first.y + second.y) / 2,
                };
                const nextZoom = Math.max(
                    0.8,
                    Math.min(
                        6.5,
                        pinchStart.zoom *
                            Math.hypot(dx, dy) / pinchStart.distance,
                    ),
                );
                const zoomRatio = nextZoom / pinchStart.zoom;
                arenaPan = {
                    x: (pinchStart.midpoint.x - canvas.clientWidth / 2) -
                        zoomRatio *
                            (pinchStart.midpoint.x - canvas.clientWidth / 2 - pinchStart.pan.x) +
                        midpoint.x - pinchStart.midpoint.x,
                    y: (pinchStart.midpoint.y - canvas.clientHeight / 2) -
                        zoomRatio *
                            (pinchStart.midpoint.y - canvas.clientHeight / 2 - pinchStart.pan.y) +
                        midpoint.y - pinchStart.midpoint.y,
                };
                arenaZoom = nextZoom;
                const zoomLabel = seatingMap.querySelector(".map-zoom strong");
                if (zoomLabel) zoomLabel.textContent = `${Math.round(arenaZoom * 100)}%`;
                queueTransform();
                return;
            }
        }
        if (
            !canvas._pointerDown ||
            (event.pointerType !== "touch" && !(event.buttons & 1))
        ) return;
        if (
            Math.abs(event.clientX - canvas._dragOriginX) > 4 ||
            Math.abs(event.clientY - canvas._dragOriginY) > 4
        ) {
            arenaWasDragged = true;
            if (!canvas.hasPointerCapture(event.pointerId)) {
                canvas.setPointerCapture(event.pointerId);
            }
            arenaPan.x += event.clientX - canvas._dragStartX;
            arenaPan.y += event.clientY - canvas._dragStartY;
            canvas._dragStartX = event.clientX;
            canvas._dragStartY = event.clientY;
            queueTransform();
        }
    });
    ["pointerup", "pointercancel"].forEach(eventName => {
        canvas.addEventListener(eventName, event => {
            if (
                event.pointerType === "touch" &&
                touchPointers.has(event.pointerId)
            ) {
                touchPointers.delete(event.pointerId);
                if (canvas.hasPointerCapture(event.pointerId)) {
                    canvas.releasePointerCapture(event.pointerId);
                }
                pinchStart = null;
                if (touchPointers.size === 1) {
                    const point = [...touchPointers.values()][0];
                    canvas._pointerDown = true;
                    canvas._dragStartX = point.clientX;
                    canvas._dragStartY = point.clientY;
                    canvas._dragOriginX = point.clientX;
                    canvas._dragOriginY = point.clientY;
                } else {
                    canvas._pointerDown = false;
                    canvas.classList.remove("is-panning");
                    if (touchPointers.size === 0) {
                        const shouldRenderSeats =
                            pinchSeatVisibilityStart !== null &&
                            pinchSeatVisibilityStart !==
                                (Boolean(focusedSector) || arenaZoom >= 1.2);
                        pinchSeatVisibilityStart = null;
                        setTimeout(() => {
                            arenaWasDragged = false;
                        }, 0);
                        if (shouldRenderSeats) {
                            if (transformFrame) {
                                cancelAnimationFrame(transformFrame);
                                transformFrame = 0;
                            }
                            renderSeatMap();
                            return;
                        }
                    }
                }
                return;
            }
            canvas._pointerDown = false;
            if (canvas.hasPointerCapture(event.pointerId)) {
                canvas.releasePointerCapture(event.pointerId);
            }
            canvas.classList.remove("is-panning");
            if (arenaWasDragged) {
                setTimeout(() => {
                    arenaWasDragged = false;
                }, 0);
            }
        });
    });
    canvas.addEventListener("wheel", event => {
        event.preventDefault();
        const wheelUnit = event.deltaMode === WheelEvent.DOM_DELTA_LINE
            ? 16
            : event.deltaMode === WheelEvent.DOM_DELTA_PAGE
                ? viewport.clientHeight
                : 1;
        const bounds = viewport.getBoundingClientRect();
        changeZoom(-event.deltaY * wheelUnit * 0.0012, {
            x: event.clientX - bounds.left,
            y: event.clientY - bounds.top,
        });
    }, { passive: false });

    canvas.appendChild(svg);
    viewport.appendChild(canvas);
    arena.appendChild(viewport);
    addSeatListFallback(arena, [...new Set(unplacedSectors)]);

    const hint = document.createElement("p");
    hint.className = "map-hint";
    hint.textContent = focusedSector
        ? "Os lugares mostram fila, número, estado e preço."
        : "Selecciona um sector para ver os lugares. Arrasta ou usa dois dedos para navegar; aproxima com a roda ou os controlos.";
    arena.appendChild(hint);

    seatingMap.appendChild(arena);
}


function createSeatButton(seat, row, sector, compact = false) {
    const button = document.createElement("button");
    const isSelected = selectedSeats.has(seat.id);
    const isAvailable = seat.status === "FREE";
    const isFiltered = isSeatFilteredOut(seat, sector);
    const exceedsQuantity = !isSelected && selectedSeats.size >= ticketQuantity;
    let statusLabel = "indisponível";

    if (isSelected) statusLabel = "seleccionado";
    else if (seat.status === "FREE") statusLabel = "livre";
    else if (seat.status === "SOLD") statusLabel = "vendido";
    else if (seat.status === "BLOCKED") statusLabel = "bloqueado";
    if (isFiltered) statusLabel = "acima do preço máximo";
    else if (exceedsQuantity && isAvailable) statusLabel = "aumenta a quantidade para seleccionar";

    button.type = "button";
    button.className = `${compact ? "arena-seat" : "seat-button"} ${getSeatClass(seat.status, isSelected)}`;
    button.textContent = compact ? "" : seat.number;
    button.dataset.status = isSelected ? "selected" : seat.status.toLowerCase();
    const seatLabel =
        `Sector ${sector.name}, fila ${row}, assento ${seat.number}: ` +
        `${statusLabel}, ${formatPrice(getSeatPrice(seat, sector))}`;
    button.setAttribute("aria-label", seatLabel);
    button.setAttribute("aria-pressed", String(isSelected));
    button.title = seatLabel;
    button.disabled = (!isAvailable && !isSelected) || isFiltered || exceedsQuantity;

    if (!button.disabled) {
        button.addEventListener("click", event => {
            event.stopPropagation();
            toggleSeat(seat, row, sector);
        });
    }
    return button;
}


// ========================================
// CLASSE VISUAL DOS ASSENTOS
// ========================================

function getSeatClass(status, isSelected) {

    if (isSelected) return "selected";

    if (status === "FREE") return "free";

    if (status === "SOLD") return "sold";

    if (status === "BLOCKED") return "blocked";

    return "blocked";
}


// ========================================
// SELECCIONAR / DESSELECCIONAR ASSENTOS
// ========================================

function toggleSeat(seat, row, sector) {

    if (seat.status !== "FREE" && !selectedSeats.has(seat.id)) {
        return;
    }

    if (isSeatFilteredOut(seat, sector)) {
        return;
    }

    if (selectedSeats.has(seat.id)) {

        selectedSeats.delete(seat.id);

    } else {
        if (selectedSeats.size >= ticketQuantity) {
            showMessage(
                `Aumenta a quantidade de bilhetes antes de seleccionar mais lugares.`,
                "warning",
            );
            return;
        }

        selectedSeats.set(seat.id, {

            id: seat.id,
            number: seat.number,
            row,
            sectorId: sector.id,
            sectorName: sector.name,
            priceCents: getSeatPrice(seat, sector),
        });
    }

    renderSeatMap();

    updateSelectionSummary();

    showMessage("");
}


// ========================================
// RESUMO DA SELECÇÃO
// ========================================

function updateSelectionSummary() {

    const seats = [...selectedSeats.values()];

    const total = seats.reduce(
        (sum, seat) => sum + seat.priceCents,
        0
    );

    selectionSummary.replaceChildren();

    if (seats.length === 0) {
        const emptyMessage = document.createElement("p");
        emptyMessage.className = "selection-empty";
        emptyMessage.textContent = "Ainda não seleccionaste lugares.";
        selectionSummary.appendChild(emptyMessage);
    } else {
        const heading = document.createElement("div");
        heading.className = "selection-total";
        const count = document.createElement("span");
        count.textContent = `${seats.length} de ${ticketQuantity} bilhetes seleccionados`;
        const totalLabel = document.createElement("strong");
        totalLabel.textContent = formatPrice(total);
        heading.append(count, totalLabel);

        const seatList = document.createElement("ul");
        seatList.className = "selection-seat-list";
        seats.forEach(seat => {
            const item = document.createElement("li");
            const description = document.createElement("span");
            description.textContent = `${seat.sectorName} · Fila ${seat.row} · Lugar ${seat.number}`;
            const price = document.createElement("strong");
            price.textContent = formatPrice(seat.priceCents);
            item.append(description, price);
            seatList.appendChild(item);
        });
        selectionSummary.append(heading, seatList);
    }

    bookingButton.disabled =
        seats.length !== ticketQuantity ||
        seats.length > MAX_SEATS_PER_ORDER ||
        !currentEvent;
}


// ========================================
// RESERVAR ASSENTOS
// ========================================

async function submitBooking(event) {

    event.preventDefault();

    if (!currentEvent || selectedSeats.size === 0) {

        showMessage(
            "Selecciona pelo menos um assento.",
            "warning"
        );

        return;
    }

    const selectedSeatIds = [...selectedSeats.keys()];

    const eventId = currentEvent.id;

    const buyerName =
        document.getElementById("buyer-name").value.trim();

    const buyerEmail =
        document.getElementById("buyer-email").value.trim();

    bookingButton.disabled = true;

    bookingButton.textContent =
        "A verificar disponibilidade...";

    try {

        // Consulta novamente o estado real dos assentos.
        const mapUpdated = await refreshSeatMap();

        if (!mapUpdated) {

            showMessage(
                "Não foi possível confirmar a disponibilidade. Tenta novamente.",
                "error"
            );

            return;
        }

        // Verifica se algum assento seleccionado foi
        // bloqueado ou vendido entretanto.
        const unavailableSeats = selectedSeatIds.filter(
            seatId => !selectedSeats.has(seatId)
        );

        if (
            unavailableSeats.length > 0 ||
            selectedSeats.size !== selectedSeatIds.length
        ) {

            showMessage(
                "Um ou mais assentos foram bloqueados ou vendidos entretanto. O mapa foi actualizado. Selecciona outros assentos.",
                "warning"
            );

            return;
        }

        if (
            !currentEvent ||
            Number(currentEvent.id) !== Number(eventId)
        ) {

            showMessage(
                "O evento seleccionado mudou. Confirma a tua selecção.",
                "warning"
            );

            return;
        }

        const seats = [...selectedSeats.values()];

        bookingButton.textContent =
            "A processar reserva...";

        const result = await apiRequest("/orders/", {

            method: "POST",

            body: JSON.stringify({

                event_id: eventId,

                seat_ids: seats.map(seat => seat.id),

                buyer_name: buyerName,

                buyer_email: buyerEmail
            })
        });

        selectedSeats.clear();

        updateSelectionSummary();

        renderConfirmation(result);

        bookingForm.reset();

        await refreshSeatMap();

        showMessage(
            "Reserva efectuada com sucesso!",
            "success"
        );

    } catch (error) {

        if (error.status === 409) {

            showMessage(
                `${error.message} O mapa será actualizado. Selecciona outros assentos.`,
                "warning"
            );

            selectedSeats.clear();

            await refreshSeatMap();

        } else {

            showMessage(
                `Não foi possível concluir a reserva: ${error.message}`,
                "error"
            );
        }

    } finally {

        bookingButton.textContent =
            "Reservar assentos";

        updateSelectionSummary();
    }
}


// ========================================
// CONFIRMAÇÃO DA RESERVA
// ========================================

function renderConfirmation(result) {

    const order = result.order;

    const tickets = result.tickets || [];

    confirmationSection.hidden = false;

    confirmationSection.innerHTML = `
        <h2>Reserva confirmada!</h2>

        <p>
            <strong>Código da reserva:</strong>
            ${escapeHTML(order.code)}
        </p>

        <p>
            <strong>Comprador:</strong>
            ${escapeHTML(order.buyer_name)}
        </p>

        <p>
            <strong>Email:</strong>
            ${escapeHTML(order.buyer_email)}
        </p>

        <p>
            <strong>Total:</strong>
            ${formatPrice(order.total_cents)}
        </p>

        <h3>Os teus bilhetes</h3>

        <div id="ticket-list"></div>
    `;

    const ticketList =
        confirmationSection.querySelector("#ticket-list");

    const downloadAll = document.createElement("a");

    downloadAll.href =
        `${API_URL}/tickets/orders/${encodeURIComponent(order.code)}/pdf?email=${encodeURIComponent(order.buyer_email)}`;

    downloadAll.textContent =
        "Descarregar todos os bilhetes (PDF)";

    downloadAll.className = "download-button";

    ticketList.appendChild(downloadAll);

    tickets.forEach(ticket => {

        const ticketElement = document.createElement("article");

        ticketElement.className = "ticket-confirmation";

        const title = document.createElement("h4");

        title.textContent =
            `${ticket.sector} — Fila ${ticket.row}, assento ${ticket.seat_number}`;

        const code = document.createElement("p");

        code.textContent =
            `Código: ${ticket.code}`;

        const price = document.createElement("p");

        price.textContent =
            `Preço: ${formatPrice(ticket.price_cents)}`;

        ticketElement.append(title, code, price);

        if (ticket.qr_code) {

            const qr = document.createElement("img");

            qr.src = ticket.qr_code;

            qr.alt =
                `QR Code do bilhete ${ticket.code}`;

            qr.width = 180;
            qr.height = 180;

            ticketElement.appendChild(qr);
        }

        const downloadOne = document.createElement("a");

        downloadOne.href =
            `${API_URL}/tickets/orders/${encodeURIComponent(order.code)}/${encodeURIComponent(ticket.id)}/pdf?email=${encodeURIComponent(order.buyer_email)}`;

        downloadOne.textContent =
            "Descarregar este bilhete (PDF)";

        downloadOne.className = "download-button";

        ticketElement.appendChild(downloadOne);

        ticketList.appendChild(ticketElement);
    });

    confirmationSection.scrollIntoView({
        behavior: "smooth"
    });
}


// ========================================
// EVENT LISTENERS
// ========================================

eventSelect.addEventListener("change", event => {

    selectEvent(event.target.value);
});


bookingForm.addEventListener(
    "submit",
    submitBooking
);

window.addEventListener("pageshow", handlePageShow);


// ========================================
// INICIAR A APLICAÇÃO
// ========================================

loadEvents();
