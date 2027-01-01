
const API_URL = "http://127.0.0.1:8000";

const loginSection = document.getElementById("login-section");
const dashboardSection = document.getElementById("dashboard-section");
const loginForm = document.getElementById("login-form");
const eventForm = document.getElementById("event-form");
const logoutButton = document.getElementById("logout-button");
const adminMessage = document.getElementById("admin-message");
const adminEvents = document.getElementById("admin-events");
const eventTemplateSelect = document.getElementById("event-template");
const templateForm = document.getElementById("template-form");
const templateSectorGroups = document.getElementById("template-sector-groups");
const templateMessage = document.getElementById("template-message");
const venueTemplateList = document.getElementById("venue-template-list");
const venueTemplateSearch = document.getElementById("venue-template-search");
const venueTemplateCount = document.getElementById("venue-template-count");
const templateCapacitySummary = document.getElementById("template-capacity-summary");
const versionedTemplateIdentityForm = document.getElementById("versioned-template-identity-form");
const versionedTemplateKeyInput = document.getElementById("versioned-template-key");
const versionedTemplateSelect = document.getElementById("versioned-template-select");
const versionedTemplateVersions = document.getElementById("versioned-template-versions");
const versionedTemplateSchema = document.getElementById("versioned-template-schema");
const versionedTemplateDocument = document.getElementById("versioned-template-document");
const versionedTemplateMessage = document.getElementById("versioned-template-message");
const versionedTemplateVersionState = document.getElementById("versioned-template-version-state");
const createVersionedTemplateDraftButton = document.getElementById("create-versioned-template-draft");
const saveVersionedTemplateDraftButton = document.getElementById("save-versioned-template-draft");
const validateVersionedTemplateButton = document.getElementById("validate-versioned-template");
const publishVersionedTemplateButton = document.getElementById("publish-versioned-template");
const retireVersionedTemplateButton = document.getElementById("retire-versioned-template");

const sectorForm = document.getElementById("sector-form");
const sectorEventSelect = document.getElementById("sector-event");
const viewSectorEventSelect = document.getElementById("view-sector-event");
const sectorMessage = document.getElementById("sector-message");
const adminSectors = document.getElementById("admin-sectors");
const adminSeats = document.getElementById("admin-seats");

const statisticsEventSelect = document.getElementById("statistics-event");
const statisticsMessage = document.getElementById("statistics-message");
const eventStatistics = document.getElementById("event-statistics");

let accessToken = null;

let adminSocket = null;
let activeSectorId = null;
let activeSectorName = null;
let activeEventId = null;
let activeEventUsesTemplate = false;
let eventTemplates = [];
let venueTemplates = [];
let editingVenueTemplateId = null;
let selectedVersionedTemplateId = null;
let selectedVersionedTemplateVersion = null;
let versionedTemplateActionInProgress = false;

// Controlo da reconexão WebSocket
let reconnectTimer = null;
let reconnectAttempts = 0;
let sectorLoadSequence = 0;
let templatePreviewZoom = 1;
let templatePreviewPan = { x: 0, y: 0 };
let templatePreviewRenderFrame = 0;
let templatePreviewTransformFrame = 0;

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

async function loadEventTemplates() {
    eventTemplates = await apiRequest("/events/templates");
    eventTemplateSelect.replaceChildren();

    eventTemplates.forEach((template) => {
        const option = document.createElement("option");
        option.value = template.key;
        option.textContent = `${template.name} — ${template.description}`;
        eventTemplateSelect.appendChild(option);
    });
}


function addTemplateSectorGroup(defaults = {}) {
    const group = document.createElement("fieldset");
    group.className = "template-sector-group";
    group.innerHTML = `
        <legend><span class="template-group-title"></span></legend>
        <div class="template-group-grid">
            <label>Prefixo do código<input data-template-field="code_prefix" maxlength="8" value="${defaults.code_prefix || "L"}" required /></label>
            <label>Nome do sector<input data-template-field="name_prefix" maxlength="80" value="${defaults.name_prefix || "Anel inferior"}" required /></label>
            <label>Anel / nível<select data-template-field="tier" required>
                <option value="lower">Inferior</option><option value="middle">Intermédio</option><option value="upper">Superior</option><option value="vip">VIP / Camarote</option>
            </select></label>
            <label>N.º de sectores<input data-template-field="count" type="number" min="1" max="32" value="${defaults.count ?? 16}" required /></label>
            <label>Filas por sector<input data-template-field="row_count" type="number" min="1" max="26" value="${defaults.row_count ?? 6}" required /></label>
            <label>Lugares por fila<input data-template-field="seats_per_row" type="number" min="1" max="64" value="${defaults.seats_per_row ?? 12}" required /></label>
            <label>Preço inicial por lugar (Kz)<input data-template-field="price_kz" type="number" min="0" step="0.01" value="${defaults.price_kz ?? 850}" required /></label>
        </div>
        <button type="button" class="button-secondary remove-template-group">Remover grupo</button>`;
    group.querySelector('[data-template-field="tier"]').value = defaults.tier || "lower";
    group.querySelector(".remove-template-group").addEventListener("click", () => {
        if (templateSectorGroups.querySelectorAll(".template-sector-group").length <= 1) return;
        group.remove();
        updateTemplateCapacitySummary();
    });
    group.querySelectorAll("input, select").forEach(input => {
        input.addEventListener("input", updateTemplateCapacitySummary);
        input.addEventListener("change", updateTemplateCapacitySummary);
    });
    templateSectorGroups.appendChild(group);
    group.querySelector('[data-template-field="name_prefix"]').addEventListener("input", updateTemplateGroupControls);
    updateTemplateGroupControls();
    updateTemplateCapacitySummary();
}


function updateTemplateGroupControls() {
    const groups = [...templateSectorGroups.querySelectorAll(".template-sector-group")];
    groups.forEach((group, index) => {
        const title = group.querySelector(".template-group-title");
        const name = group.querySelector('[data-template-field="name_prefix"]').value.trim();
        const removeButton = group.querySelector(".remove-template-group");
        title.textContent = `Grupo ${index + 1}${name ? ` · ${name}` : ""}`;
        removeButton.disabled = groups.length === 1;
        removeButton.setAttribute("aria-label", `Remover grupo ${index + 1}${name ? `, ${name}` : ""}`);
    });
}


function updateTemplateCapacitySummary() {
    let sectorCount = 0;
    let capacity = 0;
    templateSectorGroups.querySelectorAll(".template-sector-group").forEach(group => {
        const value = name => Number(group.querySelector(`[data-template-field="${name}"]`).value) || 0;
        const count = value("count");
        sectorCount += count;
        capacity += count * value("row_count") * value("seats_per_row");
    });
    updateTemplateGroupControls();
    templateCapacitySummary.replaceChildren();
    const count = document.createElement("strong");
    count.textContent = `${sectorCount.toLocaleString("pt-PT")} sectores`;
    const separator = document.createElement("span");
    separator.textContent = " · ";
    const seats = document.createElement("span");
    seats.textContent = `${capacity.toLocaleString("pt-PT")} lugares no total`;
    templateCapacitySummary.append(count, separator, seats);
    scheduleTemplatePreview();
}


function scheduleTemplatePreview() {
    if (templatePreviewRenderFrame) return;
    templatePreviewRenderFrame = requestAnimationFrame(() => {
        templatePreviewRenderFrame = 0;
        renderTemplatePreview();
    });
}


function scheduleTemplatePreviewTransform() {
    if (templatePreviewTransformFrame) return;
    templatePreviewTransformFrame = requestAnimationFrame(() => {
        templatePreviewTransformFrame = 0;
        const preview = document.getElementById("template-preview");
        const svg = preview?.querySelector("svg");
        if (!svg) return;
        svg.style.transform =
            `translate3d(${templatePreviewPan.x}px, ${templatePreviewPan.y}px, 0) scale(${templatePreviewZoom})`;
        document.getElementById("template-preview-zoom").textContent =
            `${Math.round(templatePreviewZoom * 100)}%`;
    });
}


function initializeTemplatePreviewNavigation() {
    const preview = document.getElementById("template-preview");
    if (!preview) return;

    const pointers = new Map();
    let dragStart = null;
    let pinchStart = null;
    const getPoint = event => {
        const bounds = preview.getBoundingClientRect();
        return {
            x: event.clientX - bounds.left,
            y: event.clientY - bounds.top,
        };
    };
    const changeZoom = (amount, focalPoint = null) => {
        const nextZoom = Math.max(
            0.75,
            Math.min(4, Number((templatePreviewZoom + amount).toFixed(3))),
        );
        if (nextZoom === templatePreviewZoom) return;

        const zoomRatio = nextZoom / templatePreviewZoom;
        const focusX = focalPoint?.x ?? preview.clientWidth / 2;
        const focusY = focalPoint?.y ?? preview.clientHeight / 2;
        templatePreviewPan.x = (focusX - preview.clientWidth / 2) -
            zoomRatio * (focusX - preview.clientWidth / 2 - templatePreviewPan.x);
        templatePreviewPan.y = (focusY - preview.clientHeight / 2) -
            zoomRatio * (focusY - preview.clientHeight / 2 - templatePreviewPan.y);
        templatePreviewZoom = nextZoom;
        scheduleTemplatePreviewTransform();
    };
    const resetView = () => {
        templatePreviewZoom = 1;
        templatePreviewPan = { x: 0, y: 0 };
        scheduleTemplatePreviewTransform();
    };
    const startPinch = () => {
        const [first, second] = [...pointers.values()];
        const dx = second.x - first.x;
        const dy = second.y - first.y;
        pinchStart = {
            distance: Math.max(1, Math.hypot(dx, dy)),
            midpoint: { x: (first.x + second.x) / 2, y: (first.y + second.y) / 2 },
            zoom: templatePreviewZoom,
            pan: { ...templatePreviewPan },
        };
        dragStart = null;
        preview.classList.add("is-panning");
    };

    document.querySelectorAll("[data-template-preview-zoom]").forEach(button => {
        button.addEventListener("click", () => {
            changeZoom(Number(button.dataset.templatePreviewZoom));
        });
    });
    document.querySelector("[data-template-preview-reset]")?.addEventListener(
        "click",
        resetView,
    );

    preview.addEventListener("wheel", event => {
        event.preventDefault();
        const wheelUnit = event.deltaMode === WheelEvent.DOM_DELTA_LINE
            ? 16
            : event.deltaMode === WheelEvent.DOM_DELTA_PAGE
                ? preview.clientHeight
                : 1;
        changeZoom(-event.deltaY * wheelUnit * 0.0012, getPoint(event));
    }, { passive: false });
    preview.addEventListener("pointerdown", event => {
        if (event.pointerType === "mouse" && event.button !== 0) return;
        pointers.set(event.pointerId, getPoint(event));
        preview.setPointerCapture(event.pointerId);
        if (pointers.size === 1) {
            const point = pointers.get(event.pointerId);
            dragStart = { pointerId: event.pointerId, ...point, moved: false };
        } else if (pointers.size === 2) {
            startPinch();
        }
    });
    preview.addEventListener("pointermove", event => {
        if (!pointers.has(event.pointerId)) return;
        const point = getPoint(event);
        pointers.set(event.pointerId, point);

        if (pointers.size >= 2 && pinchStart) {
            const [first, second] = [...pointers.values()];
            const dx = second.x - first.x;
            const dy = second.y - first.y;
            const midpoint = {
                x: (first.x + second.x) / 2,
                y: (first.y + second.y) / 2,
            };
            const nextZoom = Math.max(
                0.75,
                Math.min(
                    4,
                    pinchStart.zoom *
                        Math.hypot(dx, dy) / pinchStart.distance,
                ),
            );
            const zoomRatio = nextZoom / pinchStart.zoom;
            templatePreviewPan = {
                x: (pinchStart.midpoint.x - preview.clientWidth / 2) -
                    zoomRatio *
                        (pinchStart.midpoint.x - preview.clientWidth / 2 - pinchStart.pan.x) +
                    midpoint.x - pinchStart.midpoint.x,
                y: (pinchStart.midpoint.y - preview.clientHeight / 2) -
                    zoomRatio *
                        (pinchStart.midpoint.y - preview.clientHeight / 2 - pinchStart.pan.y) +
                    midpoint.y - pinchStart.midpoint.y,
            };
            templatePreviewZoom = nextZoom;
            scheduleTemplatePreviewTransform();
            return;
        }

        if (!dragStart || dragStart.pointerId !== event.pointerId) return;
        const deltaX = point.x - dragStart.x;
        const deltaY = point.y - dragStart.y;
        if (!dragStart.moved && Math.hypot(deltaX, deltaY) <= 4) return;
        dragStart.moved = true;
        templatePreviewPan.x += deltaX;
        templatePreviewPan.y += deltaY;
        dragStart.x = point.x;
        dragStart.y = point.y;
        preview.classList.add("is-panning");
        scheduleTemplatePreviewTransform();
    });
    ["pointerup", "pointercancel"].forEach(eventName => {
        preview.addEventListener(eventName, event => {
            if (!pointers.has(event.pointerId)) return;
            pointers.delete(event.pointerId);
            if (preview.hasPointerCapture(event.pointerId)) {
                preview.releasePointerCapture(event.pointerId);
            }
            pinchStart = null;
            if (pointers.size === 1) {
                const [pointerId, point] = [...pointers.entries()][0];
                dragStart = { pointerId, ...point, moved: false };
            } else {
                dragStart = null;
            }
            if (pointers.size === 0) preview.classList.remove("is-panning");
        });
    });
}


function renderTemplatePreview() {
    const preview = document.getElementById("template-preview");
    const previewSummary = document.getElementById("template-preview-summary");
    if (!preview || !templateSectorGroups) return;

    const svgNs = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNs, "svg");
    svg.setAttribute("viewBox", "0 0 1200 900");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Representação esquemática dos sectores; não é o mapa funcional do evento");
    svg.style.transform =
        `translate3d(${templatePreviewPan.x}px, ${templatePreviewPan.y}px, 0) scale(${templatePreviewZoom})`;
    const groupConfigs = [...templateSectorGroups.querySelectorAll(".template-sector-group")].map(group => {
        const value = field => group.querySelector(`[data-template-field="${field}"]`).value;
        return {
            code: value("code_prefix").trim() || "S",
            name: value("name_prefix").trim() || "Sector",
            tier: value("tier") || "lower",
            count: Math.max(0, Math.min(32, Number(value("count")) || 0)),
            rows: Math.max(0, Math.min(26, Number(value("row_count")) || 0)),
            seatsPerRow: Math.max(0, Math.min(64, Number(value("seats_per_row")) || 0)),
            priceKz: Number(value("price_kz")) || 0,
        };
    }).filter(group => group.count > 0);
    const layout = {
        lower: [245, 335, "#87a2e9"],
        middle: [325, 425, "#708cdb"],
        upper: [415, 515, "#5874c6"],
        vip: [525, 600, "#344d99"],
    };
    const tierCounts = groupConfigs.reduce((counts, group) => {
        counts[group.tier] = (counts[group.tier] || 0) + group.count;
        return counts;
    }, {});
    const tierSeen = {};
    let totalSeats = 0;
    groupConfigs.forEach(group => { totalSeats += group.count * group.rows * group.seatsPerRow; });
    const sampleEvery = Math.max(1, Math.ceil(totalSeats / 3500));
    let seatIndex = 0;
    const mapPoint = (radius, angle) => {
        const radians = angle * Math.PI / 180;
        return [600 + Math.cos(radians) * radius, 450 + Math.sin(radians) * radius * .72];
    };
    const addSvg = (parent, tag, attrs) => {
        const element = document.createElementNS(svgNs, tag);
        Object.entries(attrs).forEach(([name, value]) => element.setAttribute(name, value));
        parent.appendChild(element);
        return element;
    };

    addSvg(svg, "ellipse", { cx: 600, cy: 450, rx: 602, ry: 434, fill: "#f1f5f9", stroke: "#ffffff", "stroke-width": 24 });
    for (const group of groupConfigs) {
        const ringLayout = layout[group.tier] || layout.lower;
        const [inner, outer, color] = ringLayout;
        const tierCount = tierCounts[group.tier] || group.count;
        for (let localIndex = 0; localIndex < group.count; localIndex += 1) {
            const ringIndex = tierSeen[group.tier] || 0;
            tierSeen[group.tier] = ringIndex + 1;
            const step = 360 / tierCount;
            const start = -90 + ringIndex * step + 1.5;
            const end = -90 + (ringIndex + 1) * step - 1.5;
            const points = [mapPoint(inner, start), mapPoint(outer, start), mapPoint(outer, end), mapPoint(inner, end)];
            const path = addSvg(svg, "path", {
                d: `M ${points.map(point => point.join(" ")).join(" L ")} Z`,
                fill: color,
                stroke: "#f8fafc",
                "stroke-width": 4,
            });
            const title = addSvg(path, "title", {});
            title.textContent = `${group.name} ${group.code}${String(localIndex + 1).padStart(2, "0")} · ${group.priceKz.toLocaleString("pt-PT")} Kz por lugar`;
            const middleAngle = (start + end) / 2;
            const labelPoint = mapPoint((inner + outer) / 2, middleAngle);
            const label = addSvg(svg, "text", {
                x: labelPoint[0],
                y: labelPoint[1] + 5,
                "text-anchor": "middle",
                fill: "#ffffff",
                "font-size": 17,
                "font-weight": 700,
                "pointer-events": "none",
            });
            label.textContent = `${group.code}${String(localIndex + 1).padStart(2, "0")}`;

            const halfSpan = (end - start) / 2 * Math.PI / 180;
            const tangentX = -Math.sin(middleAngle * Math.PI / 180);
            const tangentY = Math.cos(middleAngle * Math.PI / 180) * .72;
            for (let rowIndex = 0; rowIndex < group.rows; rowIndex += 1) {
                const rowInset = Math.min(7, (outer - inner) / Math.max(group.rows, 1) * .55);
                const radius = inner + rowInset + Math.max(0, outer - inner - rowInset * 2) * ((rowIndex + .5) / Math.max(group.rows, 1));
                for (let number = 0; number < group.seatsPerRow; number += 1) {
                    seatIndex += 1;
                    if (seatIndex % sampleEvery !== 0) continue;
                    const width = radius * Math.tan(halfSpan) * .94;
                    const tangent = width * (2 * ((number + .5) / group.seatsPerRow) - 1);
                    addSvg(svg, "circle", {
                        cx: 600 + Math.cos(middleAngle * Math.PI / 180) * radius + tangentX * tangent,
                        cy: 450 + Math.sin(middleAngle * Math.PI / 180) * radius * .72 + tangentY * tangent,
                        r: 4,
                        fill: "#22c55e",
                        stroke: "#ffffff",
                        "stroke-width": 1.2,
                    });
                }
            }
        }
    }

    const mapType = document.getElementById("template-map-type").value;
    const isBasketball = mapType === "basketball-arena";
    const isConference = mapType === "conference-hall";
    addSvg(svg, "rect", {
        x: 390, y: 325, width: 420, height: 250, rx: 12,
        fill: isBasketball ? "#d89b61" : isConference ? "#4c3867" : "#4b8b63",
        stroke: "#ffffff", "stroke-width": 7,
    });
    if (isBasketball) {
        addSvg(svg, "line", { x1: 600, y1: 325, x2: 600, y2: 575, stroke: "#ffffff", "stroke-width": 5 });
        addSvg(svg, "circle", { cx: 600, cy: 450, r: 45, fill: "none", stroke: "#ffffff", "stroke-width": 4 });
        addSvg(svg, "circle", { cx: 430, cy: 450, r: 55, fill: "none", stroke: "#ffffff", "stroke-width": 4 });
        addSvg(svg, "circle", { cx: 770, cy: 450, r: 55, fill: "none", stroke: "#ffffff", "stroke-width": 4 });
    } else if (isConference) {
        addSvg(svg, "rect", { x: 475, y: 365, width: 250, height: 170, rx: 10, fill: "#785b92", stroke: "#f8fafc", "stroke-width": 5 });
        const stageLabel = addSvg(svg, "text", { x: 600, y: 455, "text-anchor": "middle", fill: "#ffffff", "font-size": 25, "font-weight": 800 });
        stageLabel.textContent = "PALCO";
    } else {
        addSvg(svg, "line", { x1: 600, y1: 325, x2: 600, y2: 575, stroke: "#ffffff", "stroke-width": 5 });
        addSvg(svg, "circle", { cx: 600, cy: 450, r: 45, fill: "none", stroke: "#ffffff", "stroke-width": 4 });
        addSvg(svg, "rect", { x: 390, y: 385, width: 62, height: 130, fill: "none", stroke: "#ffffff", "stroke-width": 4 });
        addSvg(svg, "rect", { x: 748, y: 385, width: 62, height: 130, fill: "none", stroke: "#ffffff", "stroke-width": 4 });
    }
    preview.replaceChildren(svg);
    document.getElementById("template-preview-zoom").textContent =
        `${Math.round(templatePreviewZoom * 100)}%`;
    const mapTypeLabels = {
        "basketball-arena": "Arena de basquetebol",
        "stadium-bowl": "Estádio",
        "arena-bowl": "Arena",
        "conference-hall": "Auditório",
    };
    const totalSectors = groupConfigs.reduce((total, group) => total + group.count, 0);
    previewSummary.textContent = `${mapTypeLabels[mapType] || "Recinto"} · ${totalSectors.toLocaleString("pt-PT")} sectores · ${totalSeats.toLocaleString("pt-PT")} lugares · distribuição esquemática`;
}


function resetTemplateBuilder() {
    templateForm.reset();
    editingVenueTemplateId = null;
    document.getElementById("template-key").dataset.edited = "false";
    templateKeyInput.disabled = false;
    document.getElementById("save-template-button").textContent = "Guardar template";
    document.getElementById("reset-template-form").textContent = "Limpar";
    templateSectorGroups.replaceChildren();
    addTemplateSectorGroup({
        code_prefix: "L", name_prefix: "Anel inferior", tier: "lower",
        count: 16, row_count: 6, seats_per_row: 12, price_kz: 850,
    });
    templateMessage.textContent = "";
    templateMessage.removeAttribute("data-type");
}


function editVenueTemplate(template) {
    editingVenueTemplateId = template.id;
    templateNameInput.value = template.name;
    templateKeyInput.value = template.key;
    templateKeyInput.dataset.edited = "true";
    templateKeyInput.disabled = true;
    document.getElementById("template-category").value = template.category;
    document.getElementById("template-map-type").value = template.map_type;
    document.getElementById("template-description").value = template.description || "";
    document.getElementById("save-template-button").textContent = "Guardar alterações";
    document.getElementById("reset-template-form").textContent = "Cancelar edição";
    templateSectorGroups.replaceChildren();

    const groups = new Map();
    template.sectors.forEach(sector => {
        const codePrefix = sector.code.replace(/\d+$/, "") || sector.code;
        const namePrefix = sector.name.replace(/\s+\d+$/, "") || sector.name;
        const signature = [codePrefix, namePrefix, sector.tier, sector.row_count, sector.seats_per_row, sector.price_cents].join("|");
        const group = groups.get(signature) || {
            code_prefix: codePrefix,
            name_prefix: namePrefix,
            tier: sector.tier,
            count: 0,
            row_count: sector.row_count,
            seats_per_row: sector.seats_per_row,
            price_kz: sector.price_cents / 100,
        };
        group.count += 1;
        groups.set(signature, group);
    });
    [...groups.values()].forEach(addTemplateSectorGroup);
    updateTemplateCapacitySummary();
    templateMessage.textContent = `A editar “${template.name}”. Os preços alterados passam a ser o padrão para eventos futuros.`;
    templateMessage.dataset.type = "info";
    document.getElementById("template-management").scrollIntoView({ behavior: "smooth", block: "start" });
    templateNameInput.focus();
}


function duplicateVenueTemplate(template) {
    editVenueTemplate(template);
    editingVenueTemplateId = null;
    templateNameInput.value = `${template.name} (cópia)`.slice(0, 150);
    templateKeyInput.disabled = false;
    templateKeyInput.value = templateNameInput.value
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
        .slice(0, 80);
    templateKeyInput.dataset.edited = "true";
    document.getElementById("save-template-button").textContent = "Guardar template";
    document.getElementById("reset-template-form").textContent = "Limpar";
    templateMessage.textContent = `Cópia de “${template.name}”. Podes alterar sectores, filas, lugares e preços antes de guardar.`;
    templateMessage.dataset.type = "info";
}


async function loadVenueTemplates() {
    venueTemplates = await apiRequest("/venues/templates");
    renderVenueTemplateList();
}


function setVersionedTemplateMessage(message, type = "info") {
    versionedTemplateMessage.textContent = message;
    versionedTemplateMessage.dataset.type = type;
}


function getVersionedTemplateStatusLabel(status) {
    return {
        DRAFT: "Rascunho",
        VALIDATED: "Validada",
        PUBLISHED: "Publicada",
        RETIRED: "Retirada",
    }[status] || status;
}


function updateVersionedTemplateControls() {
    const hasIdentity = selectedVersionedTemplateId !== null;
    const status = selectedVersionedTemplateVersion?.status;
    const busy = versionedTemplateActionInProgress;

    versionedTemplateSchema.disabled = !hasIdentity || busy;
    versionedTemplateDocument.disabled = !hasIdentity || busy;
    createVersionedTemplateDraftButton.disabled = !hasIdentity || busy;
    saveVersionedTemplateDraftButton.disabled = status !== "DRAFT" || busy;
    validateVersionedTemplateButton.disabled = status !== "DRAFT" || busy;
    publishVersionedTemplateButton.disabled = status !== "VALIDATED" || busy;
    retireVersionedTemplateButton.disabled = status !== "PUBLISHED" || busy;
}


function renderVersionedTemplateVersionState(version) {
    selectedVersionedTemplateVersion = version;
    if (!version) {
        versionedTemplateVersionState.textContent =
            selectedVersionedTemplateId === null
                ? "Selecciona uma versão ou cria uma identidade."
                : "Esta identidade ainda não tem versões.";
        versionedTemplateSchema.value = "1.0";
        versionedTemplateDocument.value = "";
    } else {
        versionedTemplateVersionState.textContent =
            `v${version.version_number} · ${getVersionedTemplateStatusLabel(version.status)} · ` +
            new Date(version.created_at).toLocaleString("pt-PT");
        versionedTemplateSchema.value = version.schema_version;
        versionedTemplateDocument.value = JSON.stringify(version.document, null, 2);
    }
    updateVersionedTemplateControls();
}


async function loadVersionedTemplateVersion(templateId, versionId) {
    try {
        const version = await apiRequest(
            `/venues/templates/versioned/${templateId}/versions/${versionId}`
        );
        renderVersionedTemplateVersionState(version);
        [...versionedTemplateVersions.querySelectorAll("[data-version-id]")].forEach(button => {
            button.setAttribute(
                "aria-pressed",
                String(Number(button.dataset.versionId) === Number(versionId)),
            );
        });
    } catch (error) {
        setVersionedTemplateMessage(error.message, "error");
    }
}


async function loadVersionedTemplateHistory(templateId, selectedVersionId = null) {
    selectedVersionedTemplateId = Number(templateId);
    const versions = await apiRequest(
        `/venues/templates/versioned/${templateId}/versions`
    );
    versionedTemplateVersions.replaceChildren();

    if (versions.length === 0) {
        const empty = document.createElement("p");
        empty.textContent = "Ainda não existem versões para esta identidade.";
        versionedTemplateVersions.appendChild(empty);
        renderVersionedTemplateVersionState(null);
        return;
    }

    versions.forEach(version => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "versioned-template-version";
        button.dataset.versionId = String(version.id);
        button.setAttribute("aria-pressed", "false");

        const title = document.createElement("strong");
        title.textContent = `v${version.version_number}`;
        const status = document.createElement("span");
        status.className = `versioned-template-status status-${version.status.toLowerCase()}`;
        status.textContent = getVersionedTemplateStatusLabel(version.status);
        const created = document.createElement("small");
        created.textContent = new Date(version.created_at).toLocaleString("pt-PT");
        button.append(title, status, created);
        button.addEventListener("click", () => {
            loadVersionedTemplateVersion(templateId, version.id);
        });
        versionedTemplateVersions.appendChild(button);
    });

    const targetVersionId = selectedVersionId === null
        ? versions[versions.length - 1].id
        : selectedVersionId;
    await loadVersionedTemplateVersion(templateId, targetVersionId);
}


async function loadVersionedTemplates(selectedTemplateId = null, selectedVersionId = null) {
    const templates = await apiRequest("/venues/templates/versioned");
    const previousValue = selectedTemplateId === null
        ? versionedTemplateSelect.value
        : String(selectedTemplateId);
    versionedTemplateSelect.replaceChildren();

    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Selecciona uma identidade";
    versionedTemplateSelect.appendChild(placeholder);

    templates.forEach(template => {
        const option = document.createElement("option");
        option.value = String(template.id);
        option.textContent = template.latest_version
            ? `${template.key} · v${template.latest_version.version_number} · ${getVersionedTemplateStatusLabel(template.latest_version.status)}`
            : `${template.key} · sem versões`;
        versionedTemplateSelect.appendChild(option);
    });

    const exists = templates.some(template => String(template.id) === previousValue);
    selectedVersionedTemplateId = exists ? Number(previousValue) : null;
    versionedTemplateSelect.value = exists ? previousValue : "";
    if (exists) {
        await loadVersionedTemplateHistory(previousValue, selectedVersionId);
    } else {
        versionedTemplateVersions.replaceChildren();
        const empty = document.createElement("p");
        empty.textContent = "Selecciona uma identidade para consultar o histórico.";
        versionedTemplateVersions.appendChild(empty);
        renderVersionedTemplateVersionState(null);
    }
}


function readVersionedTemplateWritePayload() {
    try {
        const document = JSON.parse(versionedTemplateDocument.value);
        if (!document || typeof document !== "object" || Array.isArray(document)) {
            throw new Error("O documento do template tem de ser um objecto JSON.");
        }
        return {
            schema_version: versionedTemplateSchema.value.trim(),
            document,
        };
    } catch (error) {
        setVersionedTemplateMessage(
            error instanceof SyntaxError
                ? `JSON inválido: ${error.message}`
                : error.message,
            "error",
        );
        return null;
    }
}


async function runVersionedTemplateAction(action, successMessage) {
    if (versionedTemplateActionInProgress) return;
    versionedTemplateActionInProgress = true;
    updateVersionedTemplateControls();
    setVersionedTemplateMessage("A processar a versão...");

    try {
        const version = await action();
        renderVersionedTemplateVersionState(version);
        setVersionedTemplateMessage(successMessage, "success");
        try {
            await loadVersionedTemplates(selectedVersionedTemplateId, version.id);
        } catch (refreshError) {
            setVersionedTemplateMessage(
                `${successMessage} Não foi possível actualizar o histórico: ${refreshError.message}`,
                "warning",
            );
        }
    } catch (error) {
        setVersionedTemplateMessage(error.message, "error");
    } finally {
        versionedTemplateActionInProgress = false;
        updateVersionedTemplateControls();
    }
}

function renderVenueTemplateList() {
    const searchTerm = venueTemplateSearch.value.trim().toLocaleLowerCase("pt-PT");
    const filteredTemplates = venueTemplates
        .filter(template => [
            template.name,
            template.key,
            template.category,
            template.description,
            template.map_type,
        ].some(value => String(value || "").toLocaleLowerCase("pt-PT").includes(searchTerm)))
        .sort((first, second) => first.name.localeCompare(second.name, "pt-PT"));

    venueTemplateList.replaceChildren();
    venueTemplateCount.textContent = venueTemplates.length === 0
        ? "0 templates"
        : `${filteredTemplates.length} de ${venueTemplates.length} templates`;

    if (venueTemplates.length === 0) {
        venueTemplateList.innerHTML = '<p class="template-list-empty">Ainda não existem templates. Cria o primeiro acima.</p>';
        return;
    }
    if (filteredTemplates.length === 0) {
        venueTemplateList.innerHTML = '<p class="template-list-empty">Nenhum template corresponde à pesquisa.</p>';
        return;
    }

    const mapTypeLabels = {
        "basketball-arena": "Arena de basquetebol",
        "stadium-bowl": "Estádio",
        "arena-bowl": "Arena",
        "conference-hall": "Auditório",
    };
    filteredTemplates.forEach(template => {
        const card = document.createElement("article");
        card.className = "venue-template-card";
        const cardHeader = document.createElement("div");
        cardHeader.className = "venue-template-card-header";
        const titleBlock = document.createElement("div");
        const title = document.createElement("h4");
        title.textContent = template.name;
        const key = document.createElement("code");
        key.textContent = template.key;
        titleBlock.append(title, key);
        const typeBadge = document.createElement("span");
        typeBadge.className = "template-type-badge";
        typeBadge.textContent = mapTypeLabels[template.map_type] || template.category;
        cardHeader.append(titleBlock, typeBadge);

        const description = document.createElement("p");
        description.className = "venue-template-description";
        description.textContent = template.description || "Sem descrição adicional.";

        const stats = document.createElement("dl");
        stats.className = "venue-template-stats";
        [
            ["Sectores", template.sector_count.toLocaleString("pt-PT")],
            ["Capacidade", `${template.capacity.toLocaleString("pt-PT")} lugares`],
        ].forEach(([label, value]) => {
            const item = document.createElement("div");
            const term = document.createElement("dt");
            term.textContent = label;
            const detail = document.createElement("dd");
            detail.textContent = value;
            item.append(term, detail);
            stats.appendChild(item);
        });

        const composition = document.createElement("details");
        composition.className = "venue-template-composition";
        const compositionSummary = document.createElement("summary");
        compositionSummary.textContent = `Ver composição (${template.sectors.length} sectores)`;
        const sectorList = document.createElement("ul");
        template.sectors.forEach(sector => {
            const item = document.createElement("li");
            const sectorName = document.createElement("strong");
            sectorName.textContent = `${sector.code} · ${sector.name}`;
            const sectorInfo = document.createElement("span");
            sectorInfo.textContent = `${sector.row_count} filas × ${sector.seats_per_row} lugares · ${(sector.price_cents / 100).toLocaleString("pt-PT")} Kz/lugar`;
            item.append(sectorName, sectorInfo);
            sectorList.appendChild(item);
        });
        composition.append(compositionSummary, sectorList);

        const actions = document.createElement("div");
        actions.className = "venue-template-actions";
        const useButton = document.createElement("button");
        useButton.type = "button";
        useButton.className = "button-secondary";
        useButton.textContent = "Usar num evento";
        useButton.addEventListener("click", () => {
            const eventTemplate = [...eventTemplateSelect.options].find(option =>
                option.value === template.key || (template.key === "basketball-arena-fedexforum" && option.value === "basketball-arena")
            );
            if (eventTemplate) eventTemplateSelect.value = eventTemplate.value;
            document.getElementById("event-management").scrollIntoView({ behavior: "smooth", block: "start" });
            eventTemplateSelect.focus();
        });
        const editButton = document.createElement("button");
        editButton.type = "button";
        editButton.className = "button-secondary";
        editButton.textContent = "Editar template";
        editButton.addEventListener("click", () => editVenueTemplate(template));
        const duplicateButton = document.createElement("button");
        duplicateButton.type = "button";
        duplicateButton.className = "button-secondary";
        duplicateButton.textContent = "Duplicar e configurar";
        duplicateButton.addEventListener("click", () => duplicateVenueTemplate(template));
        actions.append(useButton, editButton, duplicateButton);
        card.append(cardHeader, description, stats, composition, actions);
        venueTemplateList.appendChild(card);
    });
}

venueTemplateSearch.addEventListener("input", renderVenueTemplateList);

function getTemplateName(templateKey) {
    return eventTemplates.find((template) => template.key === templateKey)?.name
        || templateKey
        || "Auditório clássico";
}

function populateEventSelects(events) {
    const selects = [
        sectorEventSelect,
        viewSectorEventSelect,
        statisticsEventSelect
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
        const template = document.createElement("p");
        const editButton = document.createElement("button");
        const deleteButton = document.createElement("button");

        title.textContent = event.name;
        venue.textContent = `Local: ${event.venue}`;

        date.textContent =
            `Data: ${new Date(event.starts_at).toLocaleString("pt-PT")}`;

        template.textContent =
            `Infraestrutura: ${getTemplateName(event.template_key)}`;

        editButton.type = "button";
        editButton.textContent = "Editar";

        editButton.addEventListener("click", () => {
            document.getElementById("event-id").value = event.id;
            document.getElementById("event-name").value = event.name;
            document.getElementById("event-venue").value = event.venue;
            eventTemplateSelect.value = event.template_key || "classic-seating";
            document.getElementById("event-description").value =
                event.description || "";
            document.getElementById("event-image").value =
                event.image_url || "";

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
            template,
            editButton,
            deleteButton
        );

        adminEvents.appendChild(article);
    });
}


// ========================================
// SECTORES
// ========================================

async function loadSectors(eventId) {
    adminSectors.replaceChildren();
    adminSeats.replaceChildren();

    if (!eventId) {
        return;
    }

    try {
        const event = await apiRequest(`/events/${eventId}`);
        activeEventUsesTemplate = Boolean(event.venue_id);

        const sectors = await apiRequest(
            `/sectors/event/${eventId}`
        );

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

            const priceMinimum = sector.price_min_cents ?? sector.price_cents;
            const priceMaximum = sector.price_max_cents ?? sector.price_cents;
            const priceLabel = priceMinimum === priceMaximum
                ? `${(priceMinimum / 100).toLocaleString("pt-PT")} Kz`
                : `${(priceMinimum / 100).toLocaleString("pt-PT")}–${(priceMaximum / 100).toLocaleString("pt-PT")} Kz`;
            price.textContent = `Preço por assento: ${priceLabel}`;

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
// ASSENTOS
// ========================================

async function loadSectorSeats(sectorId, sectorName) {
    activeSectorId = sectorId;
    activeSectorName = sectorName;
    const loadSequence = ++sectorLoadSequence;

    adminSeats.replaceChildren();

    try {
        const data = await apiRequest(
            activeEventUsesTemplate
                ? `/seats/event/${activeEventId}/sector/${sectorId}`
                : `/seats/sector/${sectorId}`
        );

        if (
            loadSequence !== sectorLoadSequence ||
            activeSectorId !== sectorId ||
            activeSectorName !== sectorName
        ) {
            return;
        }

        const title = document.createElement("h3");
        title.textContent = `Assentos — ${sectorName}`;

        adminSeats.appendChild(title);

        if (!data.rows || data.rows.length === 0) {
            adminSeats.textContent =
                "Este sector ainda não tem assentos.";
            return;
        }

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

                            const actionPath = activeEventUsesTemplate
                                ? `/seats/event/${activeEventId}/seat/${seat.id}/${action}`
                                : `/seats/${seat.id}/${action}`;
                            await apiRequest(
                                actionPath,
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

    const apiUrl = new URL(API_URL);
    const socketProtocol = apiUrl.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(
        `${socketProtocol}//${apiUrl.host}/ws/events/${eventId}`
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
        const selectedEvent = await apiRequest(`/events/${eventId}`);
        if (selectedEvent.venue_id) {
            sectorMessage.textContent = "Este evento usa um template de recinto. Configura os sectores e preços na área Templates de infraestrutura antes de criar o evento.";
            sectorMessage.dataset.type = "error";
            return;
        }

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


document.getElementById("add-template-sector-group").addEventListener("click", () => {
    const nextIndex = templateSectorGroups.querySelectorAll(".template-sector-group").length + 1;
    const prefixes = ["M", "U", "V", "P", "C", "E", "S"];
    const prefix = prefixes[(nextIndex - 1) % prefixes.length];
    const defaultsByPrefix = {
        M: { name_prefix: "Anel intermédio", tier: "middle", price_kz: 550 },
        U: { name_prefix: "Anel superior", tier: "upper", price_kz: 300 },
        V: { name_prefix: "VIP / Camarote", tier: "vip", price_kz: 1800 },
    };
    addTemplateSectorGroup({
        code_prefix: prefix,
        name_prefix: defaultsByPrefix[prefix]?.name_prefix || "Sector",
        tier: defaultsByPrefix[prefix]?.tier || "lower",
        count: 8,
        row_count: 6,
        seats_per_row: 12,
        price_kz: defaultsByPrefix[prefix]?.price_kz ?? 850,
    });
});


const templateNameInput = document.getElementById("template-name");
const templateKeyInput = document.getElementById("template-key");
templateKeyInput.dataset.edited = "false";
templateNameInput.addEventListener("input", () => {
    if (templateKeyInput.dataset.edited === "true") return;
    templateKeyInput.value = templateNameInput.value
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
        .slice(0, 80);
});
templateKeyInput.addEventListener("input", () => {
    templateKeyInput.dataset.edited = "true";
});
document.getElementById("template-category").addEventListener("change", event => {
    document.getElementById("template-map-type").value = event.target.value === "basketball"
        ? "basketball-arena"
        : event.target.value === "stadium"
            ? "stadium-bowl"
            : event.target.value === "conference"
                ? "conference-hall"
            : "arena-bowl";
    scheduleTemplatePreview();
});
document.getElementById("template-map-type").addEventListener("change", scheduleTemplatePreview);
document.getElementById("open-template-manager").addEventListener("click", () => {
    document.getElementById("template-management").scrollIntoView({ behavior: "smooth", block: "start" });
    templateNameInput.focus();
});
document.getElementById("reset-template-form").addEventListener("click", resetTemplateBuilder);

templateForm.addEventListener("submit", async event => {
    event.preventDefault();
    const sectorGroups = [...templateSectorGroups.querySelectorAll(".template-sector-group")].map(group => {
        const value = name => group.querySelector(`[data-template-field="${name}"]`).value;
        return {
            code_prefix: value("code_prefix").trim(),
            name_prefix: value("name_prefix").trim(),
            tier: value("tier"),
            count: Number(value("count")),
            row_count: Number(value("row_count")),
            seats_per_row: Number(value("seats_per_row")),
            price_cents: Math.round(Number(value("price_kz")) * 100),
        };
    });
    const payload = {
        key: templateKeyInput.value.trim(),
        name: templateNameInput.value.trim(),
        category: document.getElementById("template-category").value,
        description: document.getElementById("template-description").value.trim() || null,
        map_type: document.getElementById("template-map-type").value,
        canvas_width: 1200,
        canvas_height: 900,
        sector_groups: sectorGroups,
    };

    try {
        document.getElementById("save-template-button").disabled = true;
        const isEditing = editingVenueTemplateId !== null;
        templateMessage.textContent = isEditing
            ? "A guardar configurações do template..."
            : "A gerar sectores e lugares do template...";
        templateMessage.removeAttribute("data-type");
        await apiRequest(isEditing ? `/venues/templates/${editingVenueTemplateId}` : "/venues/templates", {
            method: isEditing ? "PUT" : "POST",
            body: JSON.stringify(payload),
        });
        await loadEventTemplates();
        await loadVenueTemplates();
        eventTemplateSelect.value = payload.key === "basketball-arena-fedexforum"
            ? "basketball-arena"
            : payload.key;
        const capacity = payload.sector_groups.reduce(
            (total, group) => total + group.count * group.row_count * group.seats_per_row,
            0,
        );
        resetTemplateBuilder();
        templateMessage.textContent = isEditing
            ? `Template “${payload.name}” atualizado. Os eventos existentes mantêm a disponibilidade e os preços já configurados.`
            : `Template “${payload.name}” criado com ${capacity.toLocaleString("pt-PT")} lugares. Já está selecionado no formulário do evento.`;
        templateMessage.dataset.type = "success";
    } catch (error) {
        templateMessage.textContent = error.message;
        templateMessage.dataset.type = "error";
    } finally {
        document.getElementById("save-template-button").disabled = false;
    }
});

initializeTemplatePreviewNavigation();
resetTemplateBuilder();


versionedTemplateIdentityForm.addEventListener("submit", async event => {
    event.preventDefault();
    const key = versionedTemplateKeyInput.value.trim();
    try {
        const template = await apiRequest("/venues/templates/versioned", {
            method: "POST",
            body: JSON.stringify({ key }),
        });
        versionedTemplateIdentityForm.reset();
        setVersionedTemplateMessage(
            `Identidade “${template.key}” criada. Adiciona agora um documento geométrico para criar a primeira versão.`,
            "success",
        );
        try {
            await loadVersionedTemplates(template.id);
        } catch (refreshError) {
            setVersionedTemplateMessage(
                `Identidade criada, mas a lista não foi actualizada: ${refreshError.message}`,
                "warning",
            );
        }
    } catch (error) {
        setVersionedTemplateMessage(error.message, "error");
    }
});

document.getElementById("refresh-versioned-templates").addEventListener("click", async () => {
    try {
        await loadVersionedTemplates();
        setVersionedTemplateMessage("Lista e histórico actualizados.", "success");
    } catch (error) {
        setVersionedTemplateMessage(error.message, "error");
    }
});

versionedTemplateSelect.addEventListener("change", async () => {
    if (!versionedTemplateSelect.value) {
        selectedVersionedTemplateId = null;
        selectedVersionedTemplateVersion = null;
        versionedTemplateVersions.replaceChildren();
        const empty = document.createElement("p");
        empty.textContent = "Selecciona uma identidade para consultar o histórico.";
        versionedTemplateVersions.appendChild(empty);
        renderVersionedTemplateVersionState(null);
        return;
    }
    try {
        await loadVersionedTemplateHistory(versionedTemplateSelect.value);
        setVersionedTemplateMessage("");
    } catch (error) {
        setVersionedTemplateMessage(error.message, "error");
    }
});

createVersionedTemplateDraftButton.addEventListener("click", () => {
    const payload = readVersionedTemplateWritePayload();
    if (!payload || selectedVersionedTemplateId === null) return;
    const templateId = selectedVersionedTemplateId;
    runVersionedTemplateAction(
        () => apiRequest(
            `/venues/templates/versioned/${templateId}/versions`,
            { method: "POST", body: JSON.stringify(payload) },
        ),
        "Novo rascunho criado.",
    );
});

saveVersionedTemplateDraftButton.addEventListener("click", () => {
    const payload = readVersionedTemplateWritePayload();
    if (!payload || selectedVersionedTemplateId === null || !selectedVersionedTemplateVersion) return;
    const templateId = selectedVersionedTemplateId;
    const versionId = selectedVersionedTemplateVersion.id;
    runVersionedTemplateAction(
        () => apiRequest(
            `/venues/templates/versioned/${templateId}/versions/${versionId}`,
            { method: "PUT", body: JSON.stringify(payload) },
        ),
        "Rascunho guardado.",
    );
});

validateVersionedTemplateButton.addEventListener("click", () => {
    if (selectedVersionedTemplateId === null || !selectedVersionedTemplateVersion) return;
    const templateId = selectedVersionedTemplateId;
    const versionId = selectedVersionedTemplateVersion.id;
    runVersionedTemplateAction(
        () => apiRequest(
            `/venues/templates/versioned/${templateId}/versions/${versionId}/validate`,
            { method: "POST" },
        ),
        "Documento validado pelo backend.",
    );
});

publishVersionedTemplateButton.addEventListener("click", () => {
    if (selectedVersionedTemplateId === null || !selectedVersionedTemplateVersion) return;
    const templateId = selectedVersionedTemplateId;
    const versionId = selectedVersionedTemplateVersion.id;
    runVersionedTemplateAction(
        () => apiRequest(
            `/venues/templates/versioned/${templateId}/versions/${versionId}/publish`,
            { method: "POST" },
        ),
        "Versão publicada.",
    );
});

retireVersionedTemplateButton.addEventListener("click", () => {
    if (selectedVersionedTemplateId === null || !selectedVersionedTemplateVersion) return;
    const templateId = selectedVersionedTemplateId;
    const versionId = selectedVersionedTemplateVersion.id;
    runVersionedTemplateAction(
        () => apiRequest(
            `/venues/templates/versioned/${templateId}/versions/${versionId}/retire`,
            { method: "POST" },
        ),
        "Publicação retirada; o histórico foi preservado.",
    );
});

updateVersionedTemplateControls();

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

        await loadEventTemplates();
        await loadVenueTemplates();
        await loadVersionedTemplates();
        await loadEvents();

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

        template_key: eventTemplateSelect.value || "classic-seating"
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
    activeEventUsesTemplate = false;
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
    activeEventUsesTemplate = false;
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
    versionedTemplateSelect.replaceChildren();
    const versionedPlaceholder = document.createElement("option");
    versionedPlaceholder.value = "";
    versionedPlaceholder.textContent = "Selecciona uma identidade";
    versionedTemplateSelect.appendChild(versionedPlaceholder);
    versionedTemplateVersions.replaceChildren();
    versionedTemplateDocument.value = "";
    selectedVersionedTemplateId = null;
    renderVersionedTemplateVersionState(null);

    eventForm.reset();
    sectorForm.reset();
    loginForm.reset();

    showMessage("Sessão terminada.");
});
