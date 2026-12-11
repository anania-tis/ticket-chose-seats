
const API_URL = "http://127.0.0.1:8000";
const REFRESH_INTERVAL = 5000;

const eventSelect = document.getElementById("event-select");
const eventDetails = document.getElementById("event-details");
const seatingMap = document.getElementById("seating-map");
const availabilityMessage = document.getElementById("availability-message");
const bookingForm = document.getElementById("booking-form");
const bookingButton = document.getElementById("booking-button");
const selectionSummary = document.getElementById("selection-summary");

const selectedSeats = new Map();

let currentEvent = null;
let currentSectors = [];
let refreshInProgress = false;

const confirmationSection = document.createElement("section");
confirmationSection.id = "confirmation-section";
confirmationSection.hidden = true;
document.querySelector("main").appendChild(confirmationSection);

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

async function loadEvents() {
    try {
        const events = await apiRequest("/events/");

        eventSelect.innerHTML = '<option value="">Selecciona um evento</option>';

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

        // Selecciona automaticamente o primeiro evento futuro.
        eventSelect.value = upcomingEvents[0].id;
        await selectEvent(upcomingEvents[0].id);

    } catch (error) {
        eventSelect.innerHTML =
            '<option value="">Erro ao carregar eventos</option>';
        showMessage(`Não foi possível carregar eventos: ${error.message}`, "error");
    }
}

async function selectEvent(eventId) {
    if (!eventId) {
        currentEvent = null;
        currentSectors = [];
        selectedSeats.clear();
        eventDetails.innerHTML = "";
        seatingMap.innerHTML =
            "<p>Selecciona um evento para visualizar os assentos.</p>";
        updateSelectionSummary();
        return;
    }

    try {
        currentEvent = await apiRequest(`/events/${eventId}`);
        selectedSeats.clear();
        confirmationSection.hidden = true;

        eventDetails.innerHTML = `
            <h3>${escapeHTML(currentEvent.name)}</h3>
            <p><strong>Local:</strong> ${escapeHTML(currentEvent.venue)}</p>
            <p><strong>Data:</strong> ${formatDate(currentEvent.starts_at)}</p>
            <p>${escapeHTML(currentEvent.description || "")}</p>
        `;

        currentSectors = await apiRequest(`/sectors/event/${eventId}`);

        await refreshSeatMap();
        updateSelectionSummary();

    } catch (error) {
        showMessage(`Erro ao carregar o evento: ${error.message}`, "error");
    }
}

async function refreshSeatMap() {
    if (!currentEvent || refreshInProgress) {
        return;
    }

    refreshInProgress = true;

    try {
        const previousSelected = new Map(selectedSeats);
        const updatedSectors = [];

        for (const sector of currentSectors) {
            const seatData = await apiRequest(`/seats/sector/${sector.id}`);
            updatedSectors.push({
                ...sector,
                rows: seatData.rows
            });
        }

        const unavailableSeats = [];

        for (const sector of updatedSectors) {
            for (const row of sector.rows) {
                for (const seat of row.seats) {
                    const selected = selectedSeats.get(seat.id);

                    if (selected && seat.status !== "FREE") {
                        unavailableSeats.push(
                            `${row.row}${String(seat.number).padStart(2, "0")}`
                        );
                        selectedSeats.delete(seat.id);
                    }
                }
            }
        }

        currentSectors = updatedSectors;
        renderSeatMap();

        if (unavailableSeats.length > 0) {
            showMessage(
                `O assento ${unavailableSeats.join(", ")} deixou de estar disponível. O mapa foi actualizado.`,
                "warning"
            );
        } else if (previousSelected.size > 0) {
            showMessage("Disponibilidade dos assentos actualizada.", "success");
        }

        updateSelectionSummary();

    } catch (error) {
        showMessage(`Erro ao actualizar o mapa: ${error.message}`, "error");
    } finally {
        refreshInProgress = false;
    }
}


function renderSeatMap() {
    seatingMap.innerHTML = "";

    if (currentSectors.length === 0) {
        seatingMap.innerHTML = "<p>Este evento ainda não tem sectores.</p>";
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
            emptyMessage.textContent = "Não existem assentos neste sector.";
            sectorElement.appendChild(emptyMessage);
        }

        (sector.rows || []).forEach(row => {
            const rowElement = document.createElement("div");
            rowElement.className = "seat-row";

            const rowLabel = document.createElement("span");
            rowLabel.className = "row-label";
            rowLabel.textContent = row.row;
            rowElement.appendChild(rowLabel);

            row.seats.forEach(seat => {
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

                button.setAttribute("aria-pressed", String(isSelected));

                button.title = `Sector ${sector.name}, fila ${row.row}, assento ${seat.number}: ${statusLabel}`;

                

                

                button.disabled = !isAvailable && !isSelected;

                if (isAvailable) {
                    button.addEventListener("click", () => {
                        toggleSeat(seat, row.row, sector);
                    });
                }


                rowElement.appendChild(button);
            });

            sectorElement.appendChild(rowElement);
        });

        seatingMap.appendChild(sectorElement);
    });
}


function getSeatClass(status, isSelected) {
    if (isSelected) return "selected";
    if (status === "FREE") return "free";
    if (status === "SOLD") return "sold";
    if (status === "BLOCKED") return "blocked";
    return "blocked";
}

function toggleSeat(seat, row, sector) {
    if (selectedSeats.has(seat.id)) {
        selectedSeats.delete(seat.id);
    } else {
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

function updateSelectionSummary() {
    const seats = [...selectedSeats.values()];

    const total = seats.reduce(
        (sum, seat) => sum + seat.priceCents,
        0
    );

    selectionSummary.textContent = seats.length === 0
        ? "Nenhum assento seleccionado."
        : `${seats.length} assento(s) seleccionado(s) — Total: ${formatPrice(total)}`;

    bookingButton.disabled = seats.length === 0 || !currentEvent;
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

async function submitBooking(event) {
    event.preventDefault();

    const seats = [...selectedSeats.values()];

    if (!currentEvent || seats.length === 0) {
        showMessage("Selecciona pelo menos um assento.", "warning");
        return;
    }

    const buyerName = document.getElementById("buyer-name").value.trim();
    const buyerEmail = document.getElementById("buyer-email").value.trim();

    bookingButton.disabled = true;
    bookingButton.textContent = "A processar reserva...";

    try {
        const result = await apiRequest("/orders/", {
            method: "POST",
            body: JSON.stringify({
                event_id: currentEvent.id,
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
        showMessage("Reserva efectuada com sucesso!", "success");

    } catch (error) {
        if (error.status === 409) {
            showMessage(
                `${error.message} O mapa será actualizado. Selecciona outros assentos.`,
                "warning"
            );
            selectedSeats.clear();
            await refreshSeatMap();
        } else {
            showMessage(`Não foi possível concluir a reserva: ${error.message}`, "error");
        }
    } finally {
        bookingButton.textContent = "Reservar assentos";
        updateSelectionSummary();
    }
}



function renderConfirmation(result) {
    const order = result.order;
    const tickets = result.tickets || [];

    confirmationSection.hidden = false;

    confirmationSection.innerHTML = `
        <h2>Reserva confirmada!</h2>
        <p><strong>Código da reserva:</strong> ${escapeHTML(order.code)}</p>
        <p><strong>Comprador:</strong> ${escapeHTML(order.buyer_name)}</p>
        <p><strong>Email:</strong> ${escapeHTML(order.buyer_email)}</p>
        <p><strong>Total:</strong> ${formatPrice(order.total_cents)}</p>
        <h3>Os teus bilhetes</h3>
        <div id="ticket-list"></div>
    `;

    const ticketList = confirmationSection.querySelector("#ticket-list");

    // Download de todos os bilhetes num único PDF.
    const downloadAll = document.createElement("a");
    downloadAll.href =
        `${API_URL}/tickets/orders/${encodeURIComponent(order.code)}/pdf?email=${encodeURIComponent(order.buyer_email)}`;
    downloadAll.textContent = "Descarregar todos os bilhetes (PDF)";
    downloadAll.className = "download-button";

    ticketList.appendChild(downloadAll);

    tickets.forEach(ticket => {
        const ticketElement = document.createElement("article");
        ticketElement.className = "ticket-confirmation";

        const title = document.createElement("h4");
        title.textContent =
            `${ticket.sector} — Fila ${ticket.row}, assento ${ticket.seat_number}`;

        const code = document.createElement("p");
        code.textContent = `Código: ${ticket.code}`;

        const price = document.createElement("p");
        price.textContent = `Preço: ${formatPrice(ticket.price_cents)}`;

        ticketElement.append(title, code, price);

        if (ticket.qr_code) {
            const qr = document.createElement("img");
            qr.src = ticket.qr_code;
            qr.alt = `QR Code do bilhete ${ticket.code}`;
            qr.width = 180;
            qr.height = 180;
            ticketElement.appendChild(qr);
        }

        // Download individual: utiliza o ID interno do bilhete.
        const downloadOne = document.createElement("a");
        downloadOne.href =
            `${API_URL}/tickets/orders/${encodeURIComponent(order.code)}/${encodeURIComponent(ticket.id)}/pdf?email=${encodeURIComponent(order.buyer_email)}`;
        downloadOne.textContent = "Descarregar este bilhete (PDF)";
        downloadOne.className = "download-button";

        ticketElement.appendChild(downloadOne);
        ticketList.appendChild(ticketElement);
    });

    confirmationSection.scrollIntoView({ behavior: "smooth" });
}



eventSelect.addEventListener("change", event => {
    selectEvent(event.target.value);
});

bookingForm.addEventListener("submit", submitBooking);

loadEvents();

setInterval(() => {
    if (currentEvent) {
        refreshSeatMap();
    }
}, REFRESH_INTERVAL);
