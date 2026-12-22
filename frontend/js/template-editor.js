/* ============================================================
   TEMPLATE EDITOR — Editor gráfico de templates de assentos
   ------------------------------------------------------------
   Permite ao administrador:
   - criar um template novo ou editar um existente (catálogo ou
     personalizado);
   - escolher a categoria/tipo de recinto (muda a vista de cima);
   - adicionar/editar/remover sectores (filas × assentos);
   - arrastar os sectores sobre o mapa;
   - rodar os sectores (±15°);
   - fazer zoom in/out e ajustar a vista;
   - guardar o template (base de dados ou catálogo) e aplicá-lo
     a um evento.
   ============================================================ */

(function (global) {
  "use strict";

  const { normalizeCategory, SECTOR_COLORS, render, computeSeatPositions } =
    global.VenueMap;

  const editorMap = document.getElementById("editor-map");
  const editorTemplateSelect = document.getElementById("editor-template");
  const editorNameInput = document.getElementById("editor-name");
  const editorCategorySelect = document.getElementById("editor-category");
  const editorSectorForm = document.getElementById("editor-sector-form");
  const editorSectorName = document.getElementById("editor-sector-name");
  const editorSectorPrice = document.getElementById("editor-sector-price");
  const editorSectorRows = document.getElementById("editor-sector-rows");
  const editorSectorSeats = document.getElementById("editor-sector-seats");
  const editorSectorSubmit = document.getElementById("editor-sector-submit");
  const editorSectorCancel = document.getElementById("editor-sector-cancel");
  const editorSectorFormTitle = document.getElementById("editor-sector-form-title");
  const editorSectorList = document.getElementById("editor-sector-list");
  const editorSectorCount = document.getElementById("editor-sector-count");
  const editorMessage = document.getElementById("editor-message");
  const editorSaveButton = document.getElementById("editor-save");
  const editorSaveAsButton = document.getElementById("editor-save-as");
  const editorApplyButton = document.getElementById("editor-apply");
  const editorNewButton = document.getElementById("editor-new");
  const editorDeleteButton = document.getElementById("editor-delete");
  const editorRotateLeft = document.getElementById("editor-rotate-left");
  const editorRotateRight = document.getElementById("editor-rotate-right");
  const editorZoomIn = document.getElementById("editor-zoom-in");
  const editorZoomOut = document.getElementById("editor-zoom-out");
  const editorZoomFit = document.getElementById("editor-zoom-fit");
  const editorZoomLabel = document.getElementById("editor-zoom-label");
  const editorStatePill = document.getElementById("editor-state-pill");
  const editorVersionPill = document.getElementById("editor-version-pill");
  const editorStatSectors = document.getElementById("editor-stat-sectors");
  const editorStatRows = document.getElementById("editor-stat-rows");
  const editorStatSeats = document.getElementById("editor-stat-seats");
  const editorStatState = document.getElementById("editor-stat-state");

  const ROW_LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

  // Estado do zoom (viewBox do SVG).
  const BASE_VIEW = { x: 0, y: 0, width: 1000, height: 700 };

  const state = {
    templates: [], // templates do catálogo
    customTemplates: [], // templates personalizados (BD)
    current: null, // template em edição (cópia de trabalho)
    currentSource: null, // { type: "custom", id } | { type: "catalog", venueId, layoutId }
    selectedSectorKey: null,
    editingSectorKey: null,
    keyCounter: 0,
    dragging: null,
    events: [],
    zoom: null, // { x, y, width, height } | null
    version: 1,
    dirty: false,
  };

  let apiRequest = null;

  /* ============================================================
     HELPERS
     ============================================================ */

  function nextKey() {
    state.keyCounter += 1;
    return `s-${state.keyCounter}`;
  }

  function normalizeRowsInput(value) {
    return value
      .split(",")
      .map((row) =>
        row
          .trim()
          .replace(/^["']|["']$/g, "")
          .trim()
          .toUpperCase(),
      )
      .filter(Boolean);
  }

  function buildRows(labels, seatsPerRow) {
    return labels.map((label, rowIndex) => ({
      row: label,
      label,
      seats: Array.from({ length: seatsPerRow }, (_, index) => ({
        number: index + 1,
        id: `tmpl-${rowIndex}-${index}`,
        status: "FREE",
      })),
    }));
  }

  function countSectorSeats(sector) {
    return (sector.rows || []).reduce(
      (total, row) => total + (row.seats || []).length,
      0,
    );
  }

  function countTemplateSeats(template) {
    return (template.sectors || []).reduce(
      (total, sector) => total + countSectorSeats(sector),
      0,
    );
  }

  function countTemplateRows(template) {
    return (template.sectors || []).reduce(
      (total, sector) => total + (sector.rows || []).length,
      0,
    );
  }

  // Posições em anel por categoria (coerentes com o fundo desenhado).
  const RING_POSITIONS = {
    football: [
      { x: 500, y: 128, rotation: 0 }, // norte
      { x: 838, y: 350, rotation: 90 }, // leste
      { x: 500, y: 572, rotation: 180 }, // sul
      { x: 162, y: 350, rotation: 270 }, // oeste
    ],
    basketball: [
      { x: 500, y: 118, rotation: 0 },
      { x: 848, y: 350, rotation: 90 },
      { x: 500, y: 582, rotation: 180 },
      { x: 152, y: 350, rotation: 270 },
    ],
    concert: [
      { x: 500, y: 160, rotation: 0 },
      { x: 170, y: 350, rotation: 270 },
      { x: 830, y: 350, rotation: 90 },
      { x: 500, y: 560, rotation: 180 },
    ],
    theatre: [
      { x: 500, y: 260, rotation: 0 },
      { x: 500, y: 120, rotation: 0 },
    ],
    other: [
      { x: 500, y: 128, rotation: 0 },
      { x: 838, y: 350, rotation: 90 },
      { x: 500, y: 572, rotation: 180 },
      { x: 162, y: 350, rotation: 270 },
    ],
  };

  function ringPositionForCategory(category, index) {
    const ring =
      RING_POSITIONS[normalizeCategory(category)] || RING_POSITIONS.other;
    const base = ring[index % ring.length];
    const layer = Math.floor(index / ring.length);
    if (layer === 0) {
      return { x: base.x, y: base.y, rotation: base.rotation };
    }
    // Camadas extra: afasta o bloco do campo o suficiente para não
    // sobrepor o sector da mesma posição no anel.
    const sideways =
      (base.rotation > 45 && base.rotation < 135) ||
      (base.rotation > 225 && base.rotation < 315);
    const offset = layer * 70;
    return {
      x: sideways
        ? Math.max(120, Math.min(880, base.x + (base.x > 500 ? offset : -offset)))
        : base.x,
      y: sideways
        ? base.y
        : Math.max(110, Math.min(590, base.y + (base.y > 350 ? offset : -offset))),
      rotation: base.rotation,
    };
  }

  function normalizeTemplateFromLayout(layout, venueId) {
    return {
      name: layout.name || "Configuração",
      category: normalizeCategory(layout.category || "other"),
      venueId: venueId || null,
      sectors: (layout.sectors || []).map((sector, index) => ({
        key: nextKey(),
        name: sector.name,
        price_cents: sector.price_cents || 0,
        x: sector.x !== null && sector.x !== undefined ? Number(sector.x) : 500,
        y: sector.y !== null && sector.y !== undefined ? Number(sector.y) : 120,
        rotation: Number(sector.rotation || 0),
        rows: (sector.rows || []).map((row) => ({
          row: row.label,
          label: row.label,
          seats: (row.seats || []).map((seat) => ({
            number: seat.number,
            x: seat.x,
            y: seat.y,
            status: "FREE",
          })),
        })),
        _index: index,
      })),
    };
  }

  function serializeTemplate(template, overrides = {}) {
    return {
      name: (overrides.name || template.name || "").trim(),
      category: normalizeCategory(overrides.category || template.category),
      venue_id:
        overrides.venue_id !== undefined
          ? overrides.venue_id
          : template.venueId || null,
      sectors: (template.sectors || []).map((sector) => ({
        name: sector.name,
        price_cents: Math.round(Number(sector.price_cents) || 0),
        x: Number(sector.x),
        y: Number(sector.y),
        rotation: Number(sector.rotation || 0),
        rows: (sector.rows || []).map((row, rowIndex) => ({
          label: String(
            row.label || row.row || ROW_LABELS[rowIndex] || "A",
          ).toUpperCase(),
          seats: (row.seats || []).map((seat) => ({
            number: seat.number,
            x: seat.x !== null && seat.x !== undefined ? Number(seat.x) : null,
            y: seat.y !== null && seat.y !== undefined ? Number(seat.y) : null,
          })),
        })),
      })),
    };
  }

  /* ============================================================
     MENSAGENS E ESTADOS
     ============================================================ */

  function setEditorMessage(message, type = "info") {
    editorMessage.textContent = message;
    editorMessage.dataset.type = type;
  }

  function markDirty() {
    state.dirty = true;
    updateStatus();
  }

  function markClean() {
    state.dirty = false;
    updateStatus();
  }

  function updateStatus() {
    const template = state.current;

    // Pills do cabeçalho.
    if (editorVersionPill) {
      editorVersionPill.textContent = `v${state.version}`;
    }

    if (editorStatePill) {
      if (!template) {
        editorStatePill.textContent = "Sem template";
        editorStatePill.dataset.state = "empty";
      } else if (state.currentSource && state.currentSource.type === "custom") {
        editorStatePill.textContent = state.dirty
          ? "Em edição · por guardar"
          : "Guardado";
        editorStatePill.dataset.state = state.dirty ? "dirty" : "saved";
      } else if (state.currentSource && state.currentSource.type === "catalog") {
        editorStatePill.textContent = "Catálogo · edição local";
        editorStatePill.dataset.state = "dirty";
      } else {
        editorStatePill.textContent = state.dirty
          ? "Novo template · por guardar"
          : "Novo template";
        editorStatePill.dataset.state = "new";
      }
    }

    // Barra de estado.
    const sectors = template ? template.sectors || [] : [];
    if (editorStatSectors) editorStatSectors.textContent = sectors.length;
    if (editorStatRows) editorStatRows.textContent = countTemplateRows(template || {});
    if (editorStatSeats) editorStatSeats.textContent = countTemplateSeats(template || {});
    if (editorStatState) {
      editorStatState.textContent = state.dirty
        ? "Alterações por guardar"
        : template
          ? "Sincronizado"
          : "Sem alterações";
    }
    if (editorSectorCount) editorSectorCount.textContent = sectors.length;
  }

  /* ============================================================
     ZOOM
     ============================================================ */

  function currentViewBox() {
    return state.zoom || { ...BASE_VIEW };
  }

  function applyZoom() {
    const svg = editorMap.querySelector("svg.venue-map");
    const vb = currentViewBox();
    if (svg) {
      svg.setAttribute(
        "viewBox",
        `${vb.x} ${vb.y} ${vb.width} ${vb.height}`,
      );
    }
    if (editorZoomLabel) {
      const percent = Math.round((BASE_VIEW.width / vb.width) * 100);
      editorZoomLabel.textContent = `${percent}%`;
    }
  }

  function setZoom(factor) {
    const vb = currentViewBox();
    const nextWidth = BASE_VIEW.width / factor;
    const nextHeight = BASE_VIEW.height / factor;

    // Mantém o centro.
    const centerX = vb.x + vb.width / 2;
    const centerY = vb.y + vb.height / 2;

    state.zoom = {
      x: Math.max(0, Math.min(BASE_VIEW.width - nextWidth, centerX - nextWidth / 2)),
      y: Math.max(0, Math.min(BASE_VIEW.height - nextHeight, centerY - nextHeight / 2)),
      width: nextWidth,
      height: nextHeight,
    };
    applyZoom();
  }

  function zoomBy(delta) {
    const vb = currentViewBox();
    const factor = BASE_VIEW.width / vb.width;
    const next = Math.max(1, Math.min(4, factor * delta));
    setZoom(next);
  }

  function resetZoom() {
    state.zoom = null;
    applyZoom();
  }

  if (editorZoomIn) editorZoomIn.addEventListener("click", () => zoomBy(1.25));
  if (editorZoomOut) editorZoomOut.addEventListener("click", () => zoomBy(0.8));
  if (editorZoomFit) editorZoomFit.addEventListener("click", resetZoom);

  /* ============================================================
     RENDER DO MAPA
     ============================================================ */

  function renderEditorMap() {
    if (!state.current) {
      editorMap.replaceChildren();
      return;
    }

    const category = normalizeCategory(state.current.category);
    const sectors = (state.current.sectors || []).map((sector, index) => {
      // Os assentos são sempre derivados da fila/rotação — nunca das
      // coordenadas gravadas no template — para que filas e colunas
      // fiquem sempre alinhadas e uniformes.
      const normRows = (sector.rows || []).map((row) => ({
        row: row.row || row.label,
        seats: (row.seats || []).map((seat) => ({
          id: `${sector.key}-${row.row || row.label}-${seat.number}`,
          number: seat.number,
          status: "FREE",
        })),
      }));

      return {
        id: sector.key,
        name: sector.name,
        price_cents: sector.price_cents,
        x: sector.x,
        y: sector.y,
        rotation: sector.rotation,
        rows: normRows,
        _index: index,
      };
    });

    const svg = render(editorMap, {
      category,
      sectors,
      interactive: false,
      showSectorLabels: true,
      showCategoryBadge: true,
      sectorHitArea: true,
      selectedSectorId: state.selectedSectorKey,
      editingSectorId: state.editingSectorKey,
      viewBox: currentViewBox(),
      onSectorClick: (sector) => {
        state.selectedSectorKey = sector.id;
        renderEditorMap();
        renderSectorList();
      },
    });

    attachDragHandlers(svg);
    updateStatus();
  }

  function clientToSvg(svg, clientX, clientY) {
    const point = svg.createSVGPoint();
    point.x = clientX;
    point.y = clientY;
    const matrix = svg.getScreenCTM();
    if (!matrix) {
      return { x: 0, y: 0 };
    }
    const result = point.matrixTransform(matrix.inverse());
    return { x: result.x, y: result.y };
  }

  function attachDragHandlers(svg) {
    const groups = svg.querySelectorAll(".venue-sector");

    groups.forEach((group) => {
      const key = group.getAttribute("data-sector-id");

      group.addEventListener("pointerdown", (event) => {
        if (event.button !== undefined && event.button !== 0) return;
        event.preventDefault();

        const sector = state.current.sectors.find((item) => item.key === key);
        if (!sector) return;

        state.selectedSectorKey = key;
        renderSectorList();

        const start = clientToSvg(svg, event.clientX, event.clientY);

        state.dragging = {
          key,
          svg,
          group,
          offsetX: start.x - Number(sector.x),
          offsetY: start.y - Number(sector.y),
          moved: false,
        };

        group.classList.add("is-dragging");

        try {
          group.setPointerCapture(event.pointerId);
        } catch {
          // Ignorado.
        }

        svg.querySelectorAll(".venue-sector").forEach((item) => {
          item.classList.toggle(
            "is-selected",
            item.getAttribute("data-sector-id") === key,
          );
        });
      });

      group.addEventListener("pointermove", (event) => {
        if (!state.dragging || state.dragging.key !== key) return;

        const position = clientToSvg(svg, event.clientX, event.clientY);
        const sector = state.current.sectors.find((item) => item.key === key);
        if (!sector) return;

        const nextX = Math.max(
          30,
          Math.min(
            global.VenueMap.VIEW_W - 30,
            position.x - state.dragging.offsetX,
          ),
        );
        const nextY = Math.max(
          30,
          Math.min(
            global.VenueMap.VIEW_H - 30,
            position.y - state.dragging.offsetY,
          ),
        );

        sector.x = Math.round(nextX);
        sector.y = Math.round(nextY);
        state.dragging.moved = true;

        positionSeatsForSector(sector);

        // Re-render suave do grupo sem perder o arrasto: actualiza os
        // atributos de transformação dos assentos e a base do sector.
        positionSeatsInGroup(group, sector);

        const base = group.querySelector("[data-sector-base]");
        const bounds = global.VenueMap.sectorBounds(sector, sector.rows || []);
        if (base && bounds) {
          const padX = 9;
          const padY = 8;
          base.setAttribute("x", Math.round(bounds.minX - padX));
          base.setAttribute("y", Math.round(bounds.minY - padY));
          base.setAttribute("width", Math.round(bounds.width + padX * 2));
          base.setAttribute("height", Math.round(bounds.height + padY * 2));
        }

        const hit = group.querySelector(".venue-sector-hit");
        if (hit && bounds) {
          const pad = 14;
          hit.setAttribute("x", Math.round(bounds.minX - pad));
          hit.setAttribute("y", Math.round(bounds.minY - pad));
          hit.setAttribute("width", Math.round(bounds.width + pad * 2));
          hit.setAttribute("height", Math.round(bounds.height + pad * 2));
        }

        const label = group.querySelector("[data-sector-label]");
        if (label) {
          const pos = global.VenueMap.computeLabelPosition(
            sector,
            sector.rows || [],
          );
          const lx = Math.round(pos.x);
          const ly = Math.round(pos.y);
          label.setAttribute("x", lx);
          label.setAttribute("y", ly);
          if (pos.angle) {
            label.setAttribute(
              "transform",
              `rotate(${pos.angle} ${lx} ${ly})`,
            );
          }
        }
      });

      const endDrag = (event) => {
        if (!state.dragging || state.dragging.key !== key) return;

        const wasMoved = state.dragging.moved;
        const draggedGroup = state.dragging.group;
        state.dragging = null;

        draggedGroup.classList.remove("is-dragging");

        try {
          draggedGroup.releasePointerCapture(event.pointerId);
        } catch {
          // Ignorado.
        }

        if (wasMoved) {
          markDirty();
          renderEditorMap();
          renderSectorList();
        } else {
          renderSectorList();
        }
      };

      group.addEventListener("pointerup", endDrag);
      group.addEventListener("pointercancel", endDrag);
    });
  }

  /* ============================================================
     POSICIONAR ASSENTOS (drag / rotação)
     ============================================================ */

  function positionSeatsForSector(sector) {
    const rows = sector.rows || [];
    if (!rows.length) return;

    // Usa exactamente a mesma geometria do VenueMap (incluindo a
    // transposição das bancadas laterais) para editor e público
    // produzirem a mesma disposição.
    const positions = computeSeatPositions(sector, rows);

    rows.forEach((row) => {
      (row.seats || []).forEach((seat) => {
        const id = `${sector.key}-${row.row || row.label}-${seat.number}`;
        const pos = positions.get(id);
        if (!pos) return;
        seat.x = Math.round(pos.x * 100) / 100;
        seat.y = Math.round(pos.y * 100) / 100;
      });
    });
  }

  function positionSeatsInGroup(group, sector) {
    const positions = computeSeatPositions(sector, sector.rows || []);
    const seatNodes = group.querySelectorAll(".venue-seat");

    seatNodes.forEach((node) => {
      const seatId = node.getAttribute("data-seat-id");
      if (!seatId) return;
      const pos = positions.get(seatId);
      if (!pos) return;
      node.setAttribute("transform", `translate(${pos.x} ${pos.y})`);
    });
  }

  /* ============================================================
     LISTA DE SECTORES + PROPRIEDADES
     ============================================================ */

  function renderSectorList() {
    editorSectorList.replaceChildren();

    if (!state.current || !state.current.sectors.length) {
      const empty = document.createElement("p");
      empty.className = "editor-empty";
      empty.textContent = "Ainda não existem sectores. Adiciona o primeiro.";
      editorSectorList.appendChild(empty);
      updateStatus();
      return;
    }

    state.current.sectors.forEach((sector, index) => {
      const item = document.createElement("div");
      item.className = "editor-sector-item";
      item.dataset.key = sector.key;

      if (state.selectedSectorKey === sector.key) {
        item.classList.add("is-selected");
      }
      if (state.editingSectorKey === sector.key) {
        item.classList.add("is-editing");
      }

      const swatch = document.createElement("i");
      swatch.style.background = SECTOR_COLORS[index % SECTOR_COLORS.length];

      const info = document.createElement("div");
      info.className = "editor-sector-info";

      const title = document.createElement("strong");
      title.textContent = sector.name;

      const meta = document.createElement("span");
      meta.textContent = `${(sector.rows || []).length} filas · ${countSectorSeats(
        sector,
      )} assentos · ${(Number(sector.price_cents) / 100).toLocaleString(
        "pt-PT",
      )} Kz`;

      info.append(title, meta);

      const actions = document.createElement("div");
      actions.className = "editor-sector-actions";

      const edit = document.createElement("button");
      edit.type = "button";
      edit.textContent = "Editar";
      edit.className = "editor-icon-btn";
      edit.title = "Editar propriedades do sector";
      edit.addEventListener("click", (event) => {
        event.stopPropagation();
        startEditingSector(sector.key);
      });

      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "✕";
      remove.className = "editor-icon-btn editor-icon-danger";
      remove.title = "Remover sector";
      remove.setAttribute("aria-label", `Remover ${sector.name}`);
      remove.addEventListener("click", (event) => {
        event.stopPropagation();
        removeSector(sector.key);
      });

      actions.append(edit, remove);

      item.append(swatch, info, actions);

      item.addEventListener("click", (event) => {
        if (event.target.closest("button")) return;
        state.selectedSectorKey = sector.key;
        renderEditorMap();
        renderSectorList();
      });

      editorSectorList.appendChild(item);
    });

    updateStatus();
    updateApplyButton();
  }

  function removeSector(key) {
    if (!state.current) return;
    const index = state.current.sectors.findIndex((item) => item.key === key);
    if (index === -1) return;

    state.current.sectors.splice(index, 1);

    if (state.selectedSectorKey === key) {
      state.selectedSectorKey = null;
    }
    if (state.editingSectorKey === key) {
      resetSectorForm();
    }

    markDirty();
    renderEditorMap();
    renderSectorList();
  }

  function startEditingSector(key) {
    const sector = state.current.sectors.find((item) => item.key === key);
    if (!sector) return;

    state.editingSectorKey = key;
    state.selectedSectorKey = key;

    editorSectorName.value = sector.name;
    editorSectorPrice.value = Number(sector.price_cents) / 100;
    editorSectorRows.value = (sector.rows || [])
      .map((row) => row.row || row.label)
      .join(",");
    editorSectorSeats.value = (sector.rows || [])[0]?.seats?.length || 10;

    editorSectorSubmit.textContent = "Guardar sector";
    if (editorSectorFormTitle) {
      editorSectorFormTitle.textContent = `Editar "${sector.name}"`;
    }
    if (editorSectorCancel) editorSectorCancel.hidden = false;

    renderEditorMap();
    renderSectorList();
  }

  function resetSectorForm() {
    state.editingSectorKey = null;
    editorSectorForm.reset();
    editorSectorSubmit.textContent = "Adicionar sector";
    if (editorSectorFormTitle) {
      editorSectorFormTitle.textContent = "Adicionar sector";
    }
    if (editorSectorCancel) editorSectorCancel.hidden = true;
  }

  /* ============================================================
     CRIAÇÃO / EDIÇÃO DE SECTORES
     ============================================================ */

  editorSectorForm.addEventListener("submit", (event) => {
    event.preventDefault();

    if (!state.current) {
      setEditorMessage("Cria primeiro um template.", "error");
      return;
    }

    const name = editorSectorName.value.trim();
    const price = Number(editorSectorPrice.value);
    const rowLabels = normalizeRowsInput(editorSectorRows.value);
    const seatsPerRow = Number(editorSectorSeats.value);

    if (!name) {
      setEditorMessage("Indica o nome do sector.", "error");
      return;
    }
    if (!Number.isFinite(price) || price < 0) {
      setEditorMessage("Indica um preço válido.", "error");
      return;
    }
    if (
      rowLabels.length === 0 ||
      rowLabels.some((label) => label.length > 5) ||
      new Set(rowLabels).size !== rowLabels.length
    ) {
      setEditorMessage(
        "As filas devem ser únicas, separadas por vírgula (máx. 5 caracteres).",
        "error",
      );
      return;
    }
    if (!Number.isInteger(seatsPerRow) || seatsPerRow < 1) {
      setEditorMessage("Indica quantos assentos terá cada fila.", "error");
      return;
    }

    const dup = state.current.sectors.find(
      (item) =>
        item.key !== state.editingSectorKey &&
        item.name.toLowerCase() === name.toLowerCase(),
    );
    if (dup) {
      setEditorMessage("Já existe um sector com esse nome.", "error");
      return;
    }

    if (state.editingSectorKey) {
      const sector = state.current.sectors.find(
        (item) => item.key === state.editingSectorKey,
      );
      if (sector) {
        sector.name = name;
        sector.price_cents = Math.round(price * 100);
        sector.rows = buildRows(rowLabels, seatsPerRow);
        positionSeatsForSector(sector);
      }
      setEditorMessage(`Sector "${name}" actualizado.`, "success");
    } else {
      const ring = ringPositionForCategory(
        state.current.category,
        state.current.sectors.length,
      );

      const sector = {
        key: nextKey(),
        name,
        price_cents: Math.round(price * 100),
        x: ring.x,
        y: ring.y,
        rotation: ring.rotation,
        rows: buildRows(rowLabels, seatsPerRow),
      };
      positionSeatsForSector(sector);
      state.current.sectors.push(sector);
      state.selectedSectorKey = sector.key;

      setEditorMessage(
        `Sector "${name}" adicionado (${rowLabels.length * seatsPerRow} assentos).`,
        "success",
      );
    }

    resetSectorForm();
    markDirty();
    renderEditorMap();
    renderSectorList();
  });

  if (editorSectorCancel) {
    editorSectorCancel.addEventListener("click", () => {
      resetSectorForm();
      renderEditorMap();
      renderSectorList();
    });
  }

  /* ============================================================
     ROTAÇÃO
     ============================================================ */

  function rotateSelected(delta) {
    if (!state.current || !state.selectedSectorKey) {
      setEditorMessage("Selecciona um sector no mapa.", "info");
      return;
    }

    const sector = state.current.sectors.find(
      (item) => item.key === state.selectedSectorKey,
    );
    if (!sector) return;

    sector.rotation = (Number(sector.rotation || 0) + delta) % 360;
    positionSeatsForSector(sector);

    markDirty();
    renderEditorMap();
    renderSectorList();
  }

  editorRotateLeft.addEventListener("click", () => rotateSelected(-15));
  editorRotateRight.addEventListener("click", () => rotateSelected(15));

  editorCategorySelect.addEventListener("change", () => {
    if (!state.current) {
      state.current = {
        name: editorNameInput.value.trim() || "Novo template",
        category: "football",
        venueId: null,
        sectors: [],
      };
    }
    state.current.category = editorCategorySelect.value;
    markDirty();
    renderEditorMap();
  });

  editorNameInput.addEventListener("input", () => {
    if (state.current) {
      state.current.name = editorNameInput.value;
      markDirty();
    }
  });

  /* ============================================================
     CARREGAR TEMPLATES
     ============================================================ */

  function updateApplyButton() {
    editorApplyButton.disabled = !(
      state.current &&
      state.current.sectors.length > 0 &&
      getActiveEventId()
    );
  }

  function getActiveEventId() {
    const editorEvent = document.getElementById("editor-event");
    if (editorEvent && editorEvent.value) return Number(editorEvent.value);
    return null;
  }

  async function refreshTemplateEditor() {
    await loadEditorTemplateSources();
    await loadEditorEventSelects();
    renderSectorList();
    updateApplyButton();
  }

  function loadTemplateIntoEditor(template, source, version) {
    state.current = template;
    state.currentSource = source || null;
    state.selectedSectorKey = null;
    state.editingSectorKey = null;
    state.dragging = null;
    state.zoom = null;

    resetSectorForm();

    editorNameInput.value = template.name || "";
    editorCategorySelect.value = normalizeCategory(
      template.category || "other",
    );

    editorDeleteButton.hidden = !(source && source.type === "custom");

    state.version = version || 1;

    markClean();
    renderEditorMap();
    renderSectorList();
    applyZoom();
  }

  function createBlankTemplate(category) {
    return {
      name: "",
      category: normalizeCategory(category || "football"),
      venueId: null,
      sectors: [],
    };
  }

  function resetEditorToNew(category) {
    state.current = createBlankTemplate(
      category || editorCategorySelect.value || "football",
    );
    state.currentSource = null;
    state.selectedSectorKey = null;
    state.editingSectorKey = null;
    state.dragging = null;
    state.zoom = null;
    state.version = 1;

    resetSectorForm();

    editorNameInput.value = "";
    editorCategorySelect.value = state.current.category;
    editorDeleteButton.hidden = true;

    editorTemplateSelect.value = "";

    markClean();
    renderEditorMap();
    renderSectorList();
    applyZoom();
  }

  function setupTemplateSelectors(templates, customTemplates) {
    editorTemplateSelect.replaceChildren();

    const newOption = document.createElement("option");
    newOption.value = "";
    newOption.textContent = "Novo template";
    editorTemplateSelect.appendChild(newOption);

    if (customTemplates.length) {
      const group = document.createElement("optgroup");
      group.label = "Personalizados (guardados)";

      customTemplates.forEach((template) => {
        const option = document.createElement("option");
        option.value = `custom|${template.id}`;
        option.textContent = `${template.name} (${template.category})`;
        group.appendChild(option);
      });
      editorTemplateSelect.appendChild(group);
    }

    if (templates.length) {
      const group = document.createElement("optgroup");
      group.label = "Catálogo de recintos";

      templates.forEach((layout) => {
        const option = document.createElement("option");
        option.value = `catalog|${layout.venue_id}|${layout.id}`;
        option.textContent = `${layout.name} — ${layout.venue_id} (${
          layout.category || "other"
        })`;
        group.appendChild(option);
      });
      editorTemplateSelect.appendChild(group);
    }
  }

  async function loadEditorTemplateSources() {
    try {
      const [layouts, customs] = await Promise.all([
        apiRequest("/api/templates/layouts"),
        apiRequest("/api/templates/custom"),
      ]);

      state.templates = layouts || [];
      state.customTemplates = customs || [];

      setupTemplateSelectors(state.templates, state.customTemplates);

      if (!state.current) {
        resetEditorToNew("football");
      }
    } catch (error) {
      setEditorMessage(error.message, "error");
    }
  }

  editorTemplateSelect.addEventListener("change", async () => {
    const value = editorTemplateSelect.value;
    if (!value) {
      resetEditorToNew(editorCategorySelect.value || "football");
      return;
    }

    try {
      setEditorMessage("A carregar template...");

      if (value.startsWith("custom|")) {
        const id = Number(value.split("|")[1]);
        const layout = await apiRequest(`/api/templates/custom/${id}`);
        const template = normalizeTemplateFromLayout(layout, layout.venue_id);
        template.venueId = layout.venue_id || null;
        const summary = state.customTemplates.find(
          (item) => Number(item.id) === id,
        );
        loadTemplateIntoEditor(
          template,
          { type: "custom", id },
          layout.version || 1,
        );
        if (summary) {
          // O template personalizado não tem versão; usa 1.
          state.version = 1;
        }
        setEditorMessage(`Template "${template.name}" carregado.`);
      } else {
        const [, venueId, layoutId] = value.split("|");
        const layout = await apiRequest(
          `/api/templates/${encodeURIComponent(venueId)}/layouts/${encodeURIComponent(
            layoutId,
          )}`,
        );
        const template = normalizeTemplateFromLayout(layout, venueId);
        template.venueId = venueId;
        loadTemplateIntoEditor(
          template,
          { type: "catalog", venueId, layoutId },
          layout.version || 1,
        );
        setEditorMessage(
          `Layout do catálogo "${template.name}" carregado para edição.`,
        );
      }
    } catch (error) {
      setEditorMessage(error.message, "error");
    }
  });

  /* ============================================================
     GUARDAR / APLICAR / ELIMINAR
     ============================================================ */

  editorNewButton.addEventListener("click", () => {
    resetEditorToNew(editorCategorySelect.value || "football");
    setEditorMessage("Novo template em branco.");
  });

  editorSaveButton.addEventListener("click", async () => {
    if (!state.current) return;

    const name = editorNameInput.value.trim();
    if (!name) {
      setEditorMessage("Dá um nome ao template antes de guardar.", "error");
      return;
    }
    if (!state.current.sectors.length) {
      setEditorMessage("Adiciona pelo menos um sector.", "error");
      return;
    }

    state.current.name = name;
    state.current.category = editorCategorySelect.value;

    const payload = serializeTemplate(state.current);

    try {
      editorSaveButton.disabled = true;

      let saved;

      if (state.currentSource && state.currentSource.type === "custom") {
        saved = await apiRequest(
          `/api/templates/custom/${state.currentSource.id}`,
          {
            method: "PUT",
            body: JSON.stringify(payload),
          },
        );
        setEditorMessage("Template actualizado com sucesso.", "success");
      } else {
        saved = await apiRequest("/api/templates/custom", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        state.currentSource = { type: "custom", id: saved.id };
        editorDeleteButton.hidden = false;
        setEditorMessage("Template guardado com sucesso.", "success");
      }

      await loadEditorTemplateSources();
      editorTemplateSelect.value = `custom|${saved.id}`;
      await loadEditorEventSelects();

      markClean();
    } catch (error) {
      setEditorMessage(error.message, "error");
    } finally {
      editorSaveButton.disabled = false;
      updateApplyButton();
    }
  });

  editorSaveAsButton.addEventListener("click", async () => {
    if (!state.current) return;

    const name = editorNameInput.value.trim();
    if (!name) {
      setEditorMessage("Dá um nome ao template antes de guardar.", "error");
      return;
    }
    if (!state.current.sectors.length) {
      setEditorMessage("Adiciona pelo menos um sector.", "error");
      return;
    }

    state.current.name = name;
    state.current.category = editorCategorySelect.value;

    const payload = serializeTemplate(state.current);

    try {
      editorSaveAsButton.disabled = true;
      const saved = await apiRequest("/api/templates/custom", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.currentSource = { type: "custom", id: saved.id };
      editorDeleteButton.hidden = false;
      await loadEditorTemplateSources();
      editorTemplateSelect.value = `custom|${saved.id}`;
      setEditorMessage("Template guardado como novo.", "success");
      markClean();
    } catch (error) {
      setEditorMessage(error.message, "error");
    } finally {
      editorSaveAsButton.disabled = false;
      updateApplyButton();
    }
  });

  editorDeleteButton.addEventListener("click", async () => {
    if (!state.currentSource || state.currentSource.type !== "custom") {
      return;
    }

    const confirmed = confirm(
      "Tens a certeza de que pretendes eliminar este template?",
    );
    if (!confirmed) return;

    try {
      await apiRequest(`/api/templates/custom/${state.currentSource.id}`, {
        method: "DELETE",
      });
      setEditorMessage("Template eliminado.", "success");
      resetEditorToNew(editorCategorySelect.value || "football");
      await loadEditorTemplateSources();
    } catch (error) {
      setEditorMessage(error.message, "error");
    }
  });

  editorApplyButton.addEventListener("click", async () => {
    const eventId = getActiveEventId();

    if (!eventId) {
      setEditorMessage(
        "Selecciona um evento (no editor) para aplicar o template.",
        "error",
      );
      return;
    }

    const name = editorNameInput.value.trim();
    if (!name || !state.current || !state.current.sectors.length) {
      setEditorMessage(
        "O template precisa de nome e pelo menos um sector guardado.",
        "error",
      );
      return;
    }

    try {
      editorApplyButton.disabled = true;

      state.current.name = name;
      state.current.category = editorCategorySelect.value;
      const payload = serializeTemplate(state.current);

      let templateId;

      if (state.currentSource && state.currentSource.type === "custom") {
        await apiRequest(`/api/templates/custom/${state.currentSource.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        templateId = state.currentSource.id;
      } else {
        const saved = await apiRequest("/api/templates/custom", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        state.currentSource = { type: "custom", id: saved.id };
        templateId = saved.id;
        editorDeleteButton.hidden = false;
      }

      const sectors = await apiRequest(
        `/api/templates/custom/${templateId}/apply`,
        {
          method: "POST",
          body: JSON.stringify({ event_id: eventId }),
        },
      );

      setEditorMessage(
        `Template aplicado ao evento: ${sectors.length} sectores criados.`,
        "success",
      );

      markClean();

      await loadEditorTemplateSources();

      if (typeof global.onTemplateApplied === "function") {
        global.onTemplateApplied(eventId);
      }
    } catch (error) {
      setEditorMessage(error.message, "error");
    } finally {
      updateApplyButton();
    }
  });

  /* ============================================================
     EVENTOS DISPONÍVEIS NO EDITOR
     ============================================================ */

  async function loadEditorEventSelects() {
    try {
      const events = await apiRequest("/events/");
      state.events = events || [];

      let select = document.getElementById("editor-event");

      if (!select) {
        select = document.createElement("select");
        select.id = "editor-event";
        select.className = "editor-event-select";

        const label = document.createElement("label");
        label.setAttribute("for", "editor-event");
        label.textContent = "Evento para aplicar o template";

        const wrapper = document.createElement("div");
        wrapper.className = "editor-field editor-event-field";
        wrapper.append(label, select);

        const actions = document.querySelector(".editor-actions");
        if (actions) {
          actions.parentNode.insertBefore(wrapper, actions);
        }
      }

      const previous = select.value;
      select.replaceChildren();

      const empty = document.createElement("option");
      empty.value = "";
      empty.textContent = "Seleccionar evento";
      select.appendChild(empty);

      state.events.forEach((event) => {
        const option = document.createElement("option");
        option.value = event.id;
        option.textContent = `${event.name} — ${event.venue}`;
        select.appendChild(option);
      });

      if (state.events.some((event) => String(event.id) === previous)) {
        select.value = previous;
      }

      select.onchange = () => {
        updateApplyButton();
      };
    } catch (error) {
      setEditorMessage(error.message, "error");
    }
  }

  /* ============================================================
     ABERTURA PARA O ADMIN
     ============================================================ */

  async function openEditor(api, messageFn, options = {}) {
    apiRequest = api;
    // Compatibilidade: o admin passa a função de mensagem, mas o editor
    // escreve sempre no seu próprio elemento (#editor-message).
    void messageFn;

    await loadEditorTemplateSources();
    await loadEditorEventSelects();

    if (options.category) {
      editorCategorySelect.value = normalizeCategory(options.category);
      if (!state.current) {
        resetEditorToNew(options.category);
      }
    }

    if (!state.current) {
      resetEditorToNew(editorCategorySelect.value || "football");
    }

    renderEditorMap();
    renderSectorList();
    updateApplyButton();
    applyZoom();
  }

  global.TemplateEditor = {
    open: openEditor,
    refresh: refreshTemplateEditor,
    loadCatalogAndCustom: loadEditorTemplateSources,
    getState: () => state,
  };
})(window);
