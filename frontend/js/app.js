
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

const eventSelect = document.getElementById("event-select");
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

async function loadEvents() {

    try {

        const events = await apiRequest("/events/");

        eventSelect.innerHTML =
            '<option value="">Selecciona um evento</option>';

        const upcomingEvents = events.filter(
            event => new Date(event.starts_at) > new Date()
        );

        upcomingEvents.forEach(event => {

            const option = document.createElement("option");

            option.value = event.id;
            option.textContent = event.name;

            eventSelect.appendChild(option);
        });

        if (upcomingEvents.length === 0) {

            eventSelect.innerHTML =
                '<option value="">Não existem eventos futuros</option>';

            return;
        }

        eventSelect.value = upcomingEvents[0].id;

        await selectEvent(upcomingEvents[0].id);

    } catch (error) {

        eventSelect.innerHTML =
            '<option value="">Erro ao carregar eventos</option>';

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

        currentSectors = await apiRequest(
            `/sectors/event/${eventId}`
        );

        if (selectionVersion !== eventSelectionVersion) {
            return;
        }

        // Liga o cliente ao WebSocket do evento.
        connectEventSocket(eventId);

        // Carrega os estados actuais directamente da API.
        const mapUpdated = await refreshSeatMap();

        if (selectionVersion !== eventSelectionVersion) {
            return;
        }

        if (!mapUpdated) {
            return;
        }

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

        await refreshPromise;

        return true;
    }

    refreshInProgress = true;

    refreshPromise = (async () => {

        let success = true;

        try {

            do {

                refreshPending = false;

                const eventId = currentEvent?.id;

                if (!eventId) {
                    return false;
                }

                const updatedSectors = [];

                // Consulta o estado actual de cada sector.
                for (const sector of currentSectors) {

                    const seatsPath = currentEvent.venue_id
                        ? `/seats/event/${eventId}/sector/${sector.id}`
                        : `/seats/sector/${sector.id}`;
                    const seatData = await apiRequest(seatsPath);

                    // Se o evento mudou durante a consulta,
                    // não utiliza os dados antigos.
                    if (
                        !currentEvent ||
                        Number(currentEvent.id) !== Number(eventId)
                    ) {
                        return false;
                    }

                    updatedSectors.push({
                        ...sector,
                        rows: seatData.rows
                    });
                }

                const unavailableSeats = [];

                // Remove da selecção os assentos que
                // já não estão livres.
                for (const sector of updatedSectors) {

                    for (const row of sector.rows || []) {

                        for (const seat of row.seats || []) {

                            const selected = selectedSeats.get(seat.id);

                            if (
                                selected &&
                                seat.status !== "FREE"
                            ) {

                                unavailableSeats.push(
                                    `${row.row}${String(seat.number).padStart(2, "0")}`
                                );

                                selectedSeats.delete(seat.id);
                            }
                        }
                    }
                }

                // Guarda os dados actualizados.
                currentSectors = updatedSectors;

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

            return success;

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
        renderTemplateMapV3();
        return;
    }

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

                const button = document.createElement("button");

                const isSelected = selectedSeats.has(seat.id);

                const isAvailable = seat.status === "FREE";

                let statusLabel = "indisponível";

                if (isSelected) {

                    statusLabel = "seleccionado";

                } else if (seat.status === "FREE") {

                    statusLabel = "livre";

                } else if (seat.status === "SOLD") {

                    statusLabel = "vendido";

                } else if (seat.status === "BLOCKED") {

                    statusLabel = "bloqueado";
                }

                button.type = "button";

                button.className =
                    `seat-button ${getSeatClass(seat.status, isSelected)}`;

                button.textContent = seat.number;

                button.setAttribute(
                    "aria-label",
                    `Sector ${sector.name}, fila ${row.row}, assento ${seat.number}: ${statusLabel}`
                );

                button.setAttribute(
                    "aria-pressed",
                    String(isSelected)
                );

                button.title =
                    `Sector ${sector.name}, fila ${row.row}, assento ${seat.number}: ${statusLabel}`;

                // BLOCKED e SOLD nunca podem ser seleccionados.
                button.disabled = !isAvailable && !isSelected;

                if (isAvailable || isSelected) {

                    button.addEventListener("click", () => {

                        toggleSeat(
                            seat,
                            row.row,
                            sector
                        );
                    });
                }

                rowElement.appendChild(button);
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
    return Boolean(currentEvent?.venue_id) || isBasketballEvent();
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


function createSeatButton(seat, row, sector, compact = false) {
    const button = document.createElement("button");
    const isSelected = selectedSeats.has(seat.id);
    const isAvailable = seat.status === "FREE";
    let statusLabel = "indisponível";

    if (isSelected) statusLabel = "seleccionado";
    else if (seat.status === "FREE") statusLabel = "livre";
    else if (seat.status === "SOLD") statusLabel = "vendido";
    else if (seat.status === "BLOCKED") statusLabel = "bloqueado";

    button.type = "button";
    button.className = `${compact ? "arena-seat" : "seat-button"} ${getSeatClass(seat.status, isSelected)}`;
    button.textContent = compact ? "" : seat.number;
    button.dataset.status = isSelected ? "selected" : seat.status.toLowerCase();
    button.setAttribute("aria-label", `Sector ${sector.name}, fila ${row}, assento ${seat.number}: ${statusLabel}`);
    button.setAttribute("aria-pressed", String(isSelected));
    button.title = `Sector ${sector.name}, fila ${row}, assento ${seat.number}: ${statusLabel}`;
    button.disabled = !isAvailable && !isSelected;

    if (isAvailable || isSelected) {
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

    if (selectedSeats.has(seat.id)) {

        selectedSeats.delete(seat.id);

    } else {
        if (selectedSeats.size >= MAX_SEATS_PER_ORDER) {
            showMessage(`Podes seleccionar até ${MAX_SEATS_PER_ORDER} lugares por encomenda.`, "warning");
            return;
        }

        selectedSeats.set(seat.id, {

            id: seat.id,
            number: seat.number,
            row,
            sectorId: sector.id,
            sectorName: sector.name,
            priceCents: sector.price_cents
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
        count.textContent = `${seats.length} de ${MAX_SEATS_PER_ORDER} lugares seleccionados`;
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
        seats.length === 0 || seats.length > MAX_SEATS_PER_ORDER || !currentEvent;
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
