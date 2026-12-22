/* ============================================================
   VENUE MAP — Vista de cima do recinto (SVG) por categoria
   ------------------------------------------------------------
   Módulo partilhado pelo painel de administração e pela área
   pública. Desenha o recinto (relvado / quadra / palco) e as
   bancadas com assentos individuais, organizados por fila e
   orientados segundo a rotação do sector.

   Geometria: viewBox 1000 x 700. As coordenadas dos sectores
   (x, y, rotation) e dos assentos (x, y) vêm do template; se um
   assento não tiver coordenadas, é posicionado a partir da fila.
   ============================================================ */

(function (global) {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const VIEW_W = 1000;
  const VIEW_H = 700;

  // Espaçamento entre assentos (e entre filas) no mapa.
  const SEAT_SPACING_X = 17;
  const ROW_SPACING_Y = 15;

  // Dimensões de um assento (cápsula), em unidades SVG.
  const SEAT_W = 12;
  const SEAT_H = 10;

  const CATEGORY_LABELS = {
    football: "Futebol",
    basketball: "Basquetebol",
    concert: "Concerto",
    theatre: "Teatro",
    other: "Outro",
  };

  const CATEGORY_ICONS = {
    football: "⚽",
    basketball: "🏀",
    concert: "🎤",
    theatre: "🎭",
    other: "🎟️",
  };

  // Paleta sóbria e consistente para os sectores (tons frios + acentos).
  const SECTOR_COLORS = [
    "#3b82f6", // azul
    "#0d9488", // verde-teal
    "#8b5cf6", // violeta
    "#c2410c", // laranja queimado
    "#be185d", // magenta escuro
    "#4d7c0f", // verde oliva
    "#0369a1", // azul profundo
    "#78716c", // pedra
  ];

  let uidCounter = 0;
  function uid(prefix) {
    uidCounter += 1;
    return `${prefix}-${uidCounter}`;
  }

  function svgEl(name, attrs, text) {
    const el = document.createElementNS(NS, name);
    if (attrs) {
      for (const [key, value] of Object.entries(attrs)) {
        if (value === null || value === undefined) continue;
        el.setAttribute(key, String(value));
      }
    }
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function normalizeCategory(category) {
    const value = String(category || "").toLowerCase();
    if (value === "soccer") return "football";
    if (value === "basket") return "basketball";
    if (value === "music" || value === "concerto") return "concert";
    if (value === "theater" || value === "teatro") return "theatre";
    return ["football", "basketball", "concert", "theatre"].includes(value)
      ? value
      : "other";
  }

  function inferCategoryFromText(text) {
    const value = String(text || "").toLowerCase();
    if (/(futebol|football|estádio|estadio|liga|jogo)/.test(value)) {
      return "football";
    }
    if (/(basquetebol|basketball|basket|nba)/.test(value)) return "basketball";
    if (/(concerto|concert|show|música|musica|festival)/.test(value)) {
      return "concert";
    }
    if (/(teatro|theatre|theater|ópera|opera)/.test(value)) return "theatre";
    return "other";
  }

  /* ============================================================
     FUNDO DO RECINTO (vista de cima) POR CATEGORIA
     ============================================================ */

  function buildBackground(defs, category) {
    const layer = svgEl("g", { class: "venue-bg" });

    // Base exterior (envolvente do recinto).
    layer.appendChild(
      svgEl("rect", {
        x: 0,
        y: 0,
        width: VIEW_W,
        height: VIEW_H,
        class: "venue-floor",
      })
    );

    // Grande anel das bancadas (concêntrico, com cantos arredondados).
    layer.appendChild(
      svgEl("rect", {
        x: 26,
        y: 26,
        width: VIEW_W - 52,
        height: VIEW_H - 52,
        rx: 76,
        class: "venue-stands",
      })
    );
    layer.appendChild(
      svgEl("rect", {
        x: 46,
        y: 46,
        width: VIEW_W - 92,
        height: VIEW_H - 92,
        rx: 64,
        class: "venue-stands-inner",
      })
    );

    // Corredor/margem interior em volta do recinto.
    layer.appendChild(
      svgEl("rect", {
        x: 88,
        y: 88,
        width: VIEW_W - 176,
        height: VIEW_H - 176,
        rx: 56,
        class: "venue-apron",
      })
    );

    if (category === "football") {
      layer.appendChild(buildFootball(defs));
    } else if (category === "basketball") {
      layer.appendChild(buildBasketball(defs));
    } else if (category === "concert") {
      layer.appendChild(buildConcert(defs));
    } else if (category === "theatre") {
      layer.appendChild(buildTheatre());
    } else {
      layer.appendChild(buildGeneric());
    }

    return layer;
  }

  /* ------------------------------------------------------------
     CAMPO DE FUTEBOL — proporções reais (105 x 68 m)
     ------------------------------------------------------------ */
  function buildFootball(defs) {
    const g = svgEl("g", { class: "field field-football" });

    // Escala: 1 m ≈ 2.85 unidades. 105 m → ~300, 68 m → ~194.
    const w = 300;
    const h = 194;
    const x = (VIEW_W - w) / 2;
    const y = (VIEW_H - h) / 2;

    // Relvado com riscas de corte (padrão).
    const pattern = svgEl("pattern", {
      id: defs.patternId,
      width: w,
      height: 18,
      patternUnits: "userSpaceOnUse",
    });
    pattern.appendChild(
      svgEl("rect", { x: 0, y: 0, width: w, height: 18, fill: "#2f8f52" })
    );
    pattern.appendChild(
      svgEl("rect", { x: 0, y: 0, width: w, height: 9, fill: "#2d8650" })
    );
    defs.node.appendChild(pattern);

    // Sombra suave do relvado.
    defs.node.appendChild(buildSoftShadow(defs, `${defs.gradientId}-turf`));

    g.appendChild(
      svgEl("rect", {
        x,
        y,
        width: w,
        height: h,
        fill: `url(#${defs.patternId})`,
        class: "turf",
      })
    );

    const line = {
      stroke: "rgba(255,255,255,0.82)",
      "stroke-width": 1.6,
      fill: "none",
      "stroke-linecap": "round",
    };

    // Bordo do campo (linha de jogo).
    g.appendChild(svgEl("rect", { x, y, width: w, height: h, ...line }));

    // Linha de meio-campo e círculo central.
    g.appendChild(
      svgEl("line", { x1: x + w / 2, y1: y, x2: x + w / 2, y2: y + h, ...line })
    );
    g.appendChild(
      svgEl("circle", { cx: x + w / 2, cy: y + h / 2, r: h * 0.145, ...line })
    );
    g.appendChild(
      svgEl("circle", { cx: x + w / 2, cy: y + h / 2, r: 2.4, fill: "rgba(255,255,255,0.9)" })
    );

    // Grandes áreas (16.5 m → ~47) e pequenas áreas (5.5 m → ~16).
    [y, y + h - h * 0.24].forEach((areaY, index) => {
      const areaW = h * 0.6;
      const areaH = h * 0.24;
      const areaX = x + w / 2 - areaW / 2;

      g.appendChild(
        svgEl("rect", {
          x: areaX,
          y: areaY,
          width: areaW,
          height: areaH,
          ...line,
        })
      );

      const smallW = h * 0.3;
      const smallH = h * 0.1;
      g.appendChild(
        svgEl("rect", {
          x: x + w / 2 - smallW / 2,
          y: index === 0 ? areaY : areaY + areaH - smallH,
          width: smallW,
          height: smallH,
          ...line,
        })
      );

      // Ponto de grande penalidade (11 m → ~31).
      g.appendChild(
        svgEl("circle", {
          cx: x + w / 2,
          cy: index === 0 ? areaY + h * 0.16 : areaY + h * 0.08,
          r: 2,
          fill: "rgba(255,255,255,0.9)",
        })
      );

      // Baliza (7.32 m → ~21 x 2.4).
      g.appendChild(
        svgEl("rect", {
          x: x + w / 2 - h * 0.055,
          y: index === 0 ? areaY - 8 : areaY + areaH + 2,
          width: h * 0.11,
          height: 6,
          rx: 1,
          fill: "rgba(255,255,255,0.72)",
        })
      );
    });

    // Arcos de canto (pequenos).
    const arc = 10;
    [
      [x, y, 0],
      [x + w, y, 90],
      [x + w, y + h, 180],
      [x, y + h, 270],
    ].forEach(([cx, cy, deg]) => {
      g.appendChild(
        svgEl("path", {
          d: `M ${cx} ${cy + (deg === 0 || deg === 90 ? arc : -arc)} ` +
            `A ${arc} ${arc} 0 0 0 ${cx + (deg === 0 || deg === 270 ? arc : -arc)} ${cy}`,
          ...line,
          "stroke-width": 1.2,
        })
      );
    });

    return g;
  }

  function buildSoftShadow(defs, id) {
    const gradient = svgEl("radialGradient", {
      id,
      cx: "50%",
      cy: "50%",
      r: "60%",
    });
    gradient.appendChild(
      svgEl("stop", { offset: "60%", "stop-color": "#000000", "stop-opacity": "0" })
    );
    gradient.appendChild(
      svgEl("stop", { offset: "100%", "stop-color": "#000000", "stop-opacity": "0.14" })
    );
    defs.node.appendChild(gradient);
    return svgEl("rect", {
      x: 0,
      y: 0,
      width: VIEW_W,
      height: VIEW_H,
      fill: `url(#${id})`,
    });
  }

  /* ------------------------------------------------------------
     QUADRA DE BASQUETEBOL — proporções reais (28 x 15 m)
     ------------------------------------------------------------ */
  function buildBasketball(defs) {
    const g = svgEl("g", { class: "field field-basketball" });

    // 28 m x 15 m, orientada na vertical (topo = fundo).
    const h = 300;
    const w = 160;
    const x = (VIEW_W - w) / 2;
    const y = (VIEW_H - h) / 2;

    // Madeira (faixas subtis).
    const pattern = svgEl("pattern", {
      id: defs.patternId,
      width: w,
      height: 14,
      patternUnits: "userSpaceOnUse",
    });
    pattern.appendChild(
      svgEl("rect", { x: 0, y: 0, width: w, height: 14, fill: "#c78a4c" })
    );
    pattern.appendChild(
      svgEl("rect", { x: 0, y: 0, width: w, height: 7, fill: "#c2854a" })
    );
    defs.node.appendChild(pattern);

    g.appendChild(
      svgEl("rect", {
        x,
        y,
        width: w,
        height: h,
        rx: 3,
        fill: `url(#${defs.patternId})`,
        stroke: "rgba(90,50,20,0.55)",
        "stroke-width": 2,
      })
    );

    const line = {
      stroke: "rgba(255,250,240,0.9)",
      "stroke-width": 1.8,
      fill: "none",
    };

    // Linha de meio-campo + círculo central.
    g.appendChild(
      svgEl("line", { x1: x, y1: y + h / 2, x2: x + w, y2: y + h / 2, ...line })
    );
    g.appendChild(
      svgEl("circle", { cx: x + w / 2, cy: y + h / 2, r: 18, ...line })
    );

    // Cada meio-campo (topo e base).
    [0, 1].forEach((half) => {
      const dir = half === 0 ? 1 : -1;
      const baseY = half === 0 ? y : y + h;

      // Chave (5.8 m x 4.9 m).
      const keyW = 56;
      const keyH = 64;
      g.appendChild(
        svgEl("rect", {
          x: x + w / 2 - keyW / 2,
          y: half === 0 ? baseY : baseY - keyH,
          width: keyW,
          height: keyH,
          ...line,
        })
      );

      // Círculo de lance livre.
      g.appendChild(
        svgEl("circle", {
          cx: x + w / 2,
          cy: baseY + dir * keyH,
          r: 17,
          ...line,
        })
      );

      // Arco de três pontos (6.75 m).
      const threeRadius = 82;
      g.appendChild(
        svgEl("path", {
          d:
            half === 0
              ? `M ${x + 8} ${baseY + 22} ` +
                `A ${threeRadius} ${threeRadius} 0 0 1 ${x + w - 8} ${baseY + 22}`
              : `M ${x + 8} ${baseY - 22} ` +
                `A ${threeRadius} ${threeRadius} 0 0 0 ${x + w - 8} ${baseY - 22}`,
          ...line,
        })
      );

      // Tablete e cesto.
      g.appendChild(
        svgEl("rect", {
          x: x + w / 2 - 14,
          y: half === 0 ? baseY + 2 : baseY - 5,
          width: 28,
          height: 3,
          rx: 1,
          fill: "rgba(255,255,255,0.9)",
        })
      );
      g.appendChild(
        svgEl("circle", {
          cx: x + w / 2,
          cy: baseY + dir * 12,
          r: 4.5,
          fill: "none",
          stroke: "rgba(255,120,60,0.95)",
          "stroke-width": 2,
        })
      );
    });

    return g;
  }

  /* ------------------------------------------------------------
     CONCERTO — palco + plateia
     ------------------------------------------------------------ */
  function buildConcert(defs) {
    const g = svgEl("g", { class: "field field-concert" });

    const stage = { x: 352, y: 556, width: 296, height: 74 };

    // Palco.
    g.appendChild(
      svgEl("rect", {
        x: stage.x,
        y: stage.y,
        width: stage.width,
        height: stage.height,
        rx: 8,
        class: "stage",
      })
    );

    // Gradiente de luz.
    const glow = svgEl("radialGradient", {
      id: defs.gradientId,
      cx: "50%",
      cy: "100%",
      r: "100%",
    });
    glow.appendChild(
      svgEl("stop", { offset: "0%", "stop-color": "#7dd3fc", "stop-opacity": "0.35" })
    );
    glow.appendChild(
      svgEl("stop", { offset: "100%", "stop-color": "#7dd3fc", "stop-opacity": "0" })
    );
    defs.node.appendChild(glow);

    g.appendChild(
      svgEl("path", {
        d: `M ${stage.x + 16} ${stage.y} L 150 70 L 850 70 L ${stage.x + stage.width - 16} ${stage.y} Z`,
        fill: `url(#${defs.gradientId})`,
      })
    );

    g.appendChild(
      svgEl(
        "text",
        {
          x: stage.x + stage.width / 2,
          y: stage.y + stage.height / 2 + 6,
          "text-anchor": "middle",
          class: "stage-label",
        },
        "PALCO"
      )
    );

    return g;
  }

  /* ------------------------------------------------------------
     TEATRO — palco frontal
     ------------------------------------------------------------ */
  function buildTheatre() {
    const g = svgEl("g", { class: "field field-theatre" });

    const stage = { x: 300, y: 536, width: 400, height: 94 };

    g.appendChild(
      svgEl("rect", {
        x: stage.x,
        y: stage.y,
        width: stage.width,
        height: stage.height,
        rx: 6,
        class: "stage",
      })
    );
    g.appendChild(
      svgEl(
        "text",
        {
          x: stage.x + stage.width / 2,
          y: stage.y + stage.height / 2 + 6,
          "text-anchor": "middle",
          class: "stage-label",
        },
        "PALCO"
      )
    );

    return g;
  }

  /* ------------------------------------------------------------
     GENÉRICO — área central
     ------------------------------------------------------------ */
  function buildGeneric() {
    const g = svgEl("g", { class: "field field-generic" });

    g.appendChild(
      svgEl("rect", {
        x: 336,
        y: 240,
        width: 328,
        height: 220,
        rx: 20,
        class: "central-area",
      })
    );
    g.appendChild(
      svgEl(
        "text",
        {
          x: VIEW_W / 2,
          y: VIEW_H / 2 + 5,
          "text-anchor": "middle",
          class: "central-label",
        },
        "ÁREA CENTRAL"
      )
    );

    return g;
  }

  /* ============================================================
     GEOMETRIA DAS BANCADAS
     ============================================================ */

  /**
   * Indica se a bancada está orientada na vertical (laterais Este/Oeste).
   * Numa bancada lateral, as filas empilham-se na horizontal e os
   * assentos alinham-se na vertical.
   */
  function isSidewaysRotation(rotation) {
    const norm = ((Number(rotation || 0) % 360) + 360) % 360;
    return (
      (norm > 45 && norm < 135) || (norm > 225 && norm < 315)
    );
  }

  /**
   * Calcula as posições dos assentos de um sector.
   *
   * A disposição é sempre derivada da grelha (fila × coluna) — nunca
   * das coordenadas gravadas no template — para garantir filas e
   * colunas perfeitamente alinhadas em qualquer layout, incluindo os
   * mais antigos.
   *
   * Para as bancadas laterais (rotação ≈ 90°/270°) a grelha é
   * transposta: cada fila passa a ser uma coluna vertical, formando
   * uma bancada vertical alinhada com o campo.
   */
  function computeSeatPositions(sector, rows) {
    const centerX =
      sector.x !== null && sector.x !== undefined ? Number(sector.x) : 500;
    const centerY =
      sector.y !== null && sector.y !== undefined ? Number(sector.y) : 120;
    const rotation = Number(sector.rotation || 0);
    const sideways = isSidewaysRotation(rotation);

    const rowList = rows || [];
    const maxCols = rowList.reduce(
      (max, row) => Math.max(max, (row.seats || []).length),
      1
    );

    // Dimensões do bloco: na vertical, filas empilham na horizontal.
    const blockWidth = sideways
      ? rowList.length * ROW_SPACING_Y
      : maxCols * SEAT_SPACING_X;
    const blockHeight = sideways
      ? maxCols * SEAT_SPACING_X
      : rowList.length * ROW_SPACING_Y;

    const positions = new Map();

    rowList.forEach((row, rowIndex) => {
      (row.seats || []).forEach((seat, colIndex) => {
        let offsetX;
        let offsetY;

        if (sideways) {
          offsetX =
            rowIndex * ROW_SPACING_Y -
            (blockWidth - ROW_SPACING_Y) / 2;
          offsetY =
            colIndex * SEAT_SPACING_X -
            (blockHeight - SEAT_SPACING_X) / 2;
        } else {
          offsetX =
            colIndex * SEAT_SPACING_X -
            (blockWidth - SEAT_SPACING_X) / 2;
          offsetY =
            rowIndex * ROW_SPACING_Y -
            (blockHeight - ROW_SPACING_Y) / 2;
        }

        positions.set(seat.id, {
          x: centerX + offsetX,
          y: centerY + offsetY,
        });
      });
    });

    return positions;
  }

  /**
   * Caixa envolvente (alinhada aos assentos) de um sector.
   * Devolve null quando não há assentos.
   */
  function sectorBounds(sector, rows) {
    const positions = computeSeatPositions(sector, rows);
    if (!positions.size) return null;

    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;

    positions.forEach((pos) => {
      minX = Math.min(minX, pos.x);
      minY = Math.min(minY, pos.y);
      maxX = Math.max(maxX, pos.x);
      maxY = Math.max(maxY, pos.y);
    });

    return {
      minX,
      minY,
      maxX,
      maxY,
      width: maxX - minX,
      height: maxY - minY,
      centerX: (minX + maxX) / 2,
      centerY: (minY + maxY) / 2,
    };
  }

  /**
   * Posição da etiqueta do sector — colocada fora do bloco de assentos,
   * no lado afastado do centro do campo, para não os cobrir.
   */
  function computeLabelPosition(sector, rows) {
    const centerX =
      sector.x !== null && sector.x !== undefined ? Number(sector.x) : 500;
    const centerY =
      sector.y !== null && sector.y !== undefined ? Number(sector.y) : 120;
    const rotation = Number(sector.rotation || 0);

    const rowList = rows || [];
    const maxCols = rowList.reduce(
      (max, row) => Math.max(max, (row.seats || []).length),
      1
    );

    const sideways = isSidewaysRotation(rotation);
    const blockWidth = sideways
      ? rowList.length * ROW_SPACING_Y
      : maxCols * SEAT_SPACING_X;
    const blockHeight = sideways
      ? maxCols * SEAT_SPACING_X
      : rowList.length * ROW_SPACING_Y;

    const normRotation = ((rotation % 360) + 360) % 360;

    let x;
    let y;
    let anchor = "middle";

    let angle = 0;

    if (sideways) {
      // Bancada lateral: a etiqueta fica encostada à margem exterior
      // do bloco (do lado afastado do campo) e é rodada 90° para ler
      // de baixo para cima, como nos mapas profissionais.
      const offsetX = blockWidth / 2 + 18;
      if (normRotation > 45 && normRotation < 135) {
        // Este (direita do campo) → etiqueta à direita do bloco.
        x = centerX + offsetX;
        anchor = "middle";
        angle = 90;
      } else {
        // Oeste (esquerda do campo) → etiqueta à esquerda do bloco.
        x = centerX - offsetX;
        anchor = "middle";
        angle = -90;
      }
      y = centerY;
    } else {
      // Bancada horizontal: etiqueta acima (norte) ou abaixo (sul).
      x = centerX;
      const offsetY = blockHeight / 2 + 20;
      y =
        normRotation > 135 && normRotation < 225
          ? centerY + offsetY
          : centerY - offsetY;
    }

    // Mantém a etiqueta dentro do recinto (com margem para o texto).
    x = Math.max(56, Math.min(VIEW_W - 56, x));
    y = Math.max(42, Math.min(VIEW_H - 26, y));

    return { x, y, anchor, isSideways: sideways, angle };
  }

  /* ============================================================
     RENDER PRINCIPAL
     ============================================================ */

  /**
   * Desenha o mapa completo do recinto.
   *
   * options:
   *  - category: "football" | "basketball" | "concert" | "theatre" | "other"
   *  - sectors: [{ id, name, price_cents, x, y, rotation, rows: [{ row,
   *              seats: [{ id, number, status, x, y }] }] }]
   *  - onSeatClick(seat, row, sector, seatElement)
   *  - selectedSeatIds: Set | Map
   *  - getSeatStatus(seat): "FREE" | "SOLD" | "BLOCKED"
   *  - interactive: boolean (default true)
   *  - showSectorLabels: boolean (default true)
   *  - selectedSectorId: number|string|null
   *  - onSectorClick(sector, group, event)
   *  - sectorHitArea: boolean (áreas de clique para o editor)
   *  - seatRadius: number (opcional; derivado automaticamente)
   *  - viewBox: { x, y, width, height } (zoom) | undefined
   */
  function renderSeatMap(container, options) {
    const opts = options || {};
    const category = normalizeCategory(opts.category);
    const sectors = opts.sectors || [];

    // Ordem de desenho.
    const totalSeats = sectors.reduce(
      (total, sector) =>
        total +
        (sector.rows || []).reduce(
          (count, row) => count + (row.seats || []).length,
          0
        ),
      0
    );

    const uidBase = uid("venue");
    const defs = {
      node: svgEl("defs"),
      patternId: `${uidBase}-turf`,
      gradientId: `${uidBase}-glow`,
    };

    const vb = opts.viewBox || { x: 0, y: 0, width: VIEW_W, height: VIEW_H };

    const svg = svgEl("svg", {
      viewBox: `${vb.x} ${vb.y} ${vb.width} ${vb.height}`,
      class: "venue-map",
      role: "img",
      "aria-label": `Vista de cima do recinto (${CATEGORY_LABELS[category]})`,
      preserveAspectRatio: "xMidYMid meet",
    });

    svg.appendChild(defs.node);
    svg.appendChild(buildBackground(defs, category));

    const seatsLayer = svgEl("g", { class: "venue-seats-layer" });

    const selectedIds =
      opts.selectedSeatIds instanceof Map
        ? new Set(opts.selectedSeatIds.keys())
        : opts.selectedSeatIds instanceof Set
          ? opts.selectedSeatIds
          : new Set();

    const interactive = opts.interactive !== false;

    // Raio das cápsulas adaptado à densidade de assentos.
    const seatScale =
      opts.seatRadius !== undefined
        ? opts.seatRadius / 6.5
        : totalSeats > 900
          ? 0.82
          : totalSeats > 500
            ? 0.9
            : 1;

    sectors.forEach((sector, sectorIndex) => {
      const rows = sector.rows || [];
      const positions = computeSeatPositions(sector, rows);
      const color = SECTOR_COLORS[sectorIndex % SECTOR_COLORS.length];

      const group = svgEl("g", {
        class: "venue-sector",
        "data-sector-id": sector.id,
      });
      group.style.setProperty("--sector-color", color);

      if (
        opts.selectedSectorId !== null &&
        opts.selectedSectorId !== undefined &&
        String(opts.selectedSectorId) === String(sector.id)
      ) {
        group.classList.add("is-selected");
      }

      if (
        opts.editingSectorId !== null &&
        opts.editingSectorId !== undefined &&
        String(opts.editingSectorId) === String(sector.id)
      ) {
        group.classList.add("is-editing");
      }

      if (opts.onSectorClick) {
        group.style.cursor = "pointer";
        group.addEventListener("click", (event) => {
          if (
            event.target &&
            event.target.closest &&
            event.target.closest(".venue-seat")
          ) {
            return;
          }
          event.stopPropagation();
          opts.onSectorClick(sector, group, event);
        });
      }

      // ---- Fundo/bancada do sector (peça visual unificada) ----
      const bounds = sectorBounds(sector, rows);
      if (bounds) {
        const padX = 9;
        const padY = 8;
        const baseRect = svgEl("rect", {
          x: Math.round(bounds.minX - padX),
          y: Math.round(bounds.minY - padY),
          width: Math.round(bounds.width + padX * 2),
          height: Math.round(bounds.height + padY * 2),
          rx: 7,
          class: "venue-sector-base",
          "data-sector-base": sector.id,
        });
        group.appendChild(baseRect);
      }

      // ---- Filas: faixas finas por trás dos assentos ----
      rows.forEach((row, rowIndex) => {
        const rowSeats = (row.seats || [])
          .map((seat) => ({ seat, pos: positions.get(seat.id) }))
          .filter((item) => item.pos);

        if (!rowSeats.length) return;

        // Linha guia da fila (traço fino ao longo dos assentos).
        const first = rowSeats[0].pos;
        const last = rowSeats[rowSeats.length - 1].pos;

        const line = svgEl("line", {
          x1: first.x,
          y1: first.y,
          x2: last.x,
          y2: last.y,
          class: "venue-row-guide",
          "data-row-index": rowIndex,
        });
        // A linha guia fica atrás dos assentos.
        group.appendChild(line);
      });

      // ---- Assentos (cápsulas individuais) ----
      rows.forEach((row) => {
        (row.seats || []).forEach((seat) => {
          const pos = positions.get(seat.id);
          if (!pos) return;

          const status = opts.getSeatStatus
            ? opts.getSeatStatus(seat)
            : seat.status || "FREE";
          const isSelected = selectedIds.has(seat.id);

          const stateClass =
            status === "FREE"
              ? "is-free"
              : status === "SOLD"
                ? "is-sold"
                : "is-blocked";

          const sideways = isSidewaysRotation(Number(sector.rotation || 0));

          // Nas bancadas laterais, a cápsula fica vertical (alinhada com
          // o campo); nas restantes, horizontal.
          const w = (sideways ? SEAT_H : SEAT_W) * seatScale;
          const h = (sideways ? SEAT_W : SEAT_H) * seatScale;

          const seatGroup = svgEl("g", {
            class: `venue-seat ${stateClass}${
              isSelected ? " is-selected" : ""
            }`,
            "data-seat-id": seat.id,
            "data-status": status,
            transform: `translate(${pos.x} ${pos.y})`,
          });

          const capsule = svgEl("rect", {
            x: -w / 2,
            y: -h / 2,
            width: w,
            height: h,
            rx: Math.min(w, h) / 2.6,
            class: "venue-seat-body",
          });

          if (status === "FREE") {
            capsule.setAttribute("fill", color);
          }

          seatGroup.appendChild(capsule);

          // Rótulo só quando há espaço suficiente.
          if (seatScale >= 0.95 && (seat.number || seat.number === 0)) {
            seatGroup.appendChild(
              svgEl(
                "text",
                {
                  class: "venue-seat-label",
                  "text-anchor": "middle",
                  "dominant-baseline": "central",
                  "font-size": 6.5,
                },
                String(seat.number)
              )
            );
          }

          seatGroup.appendChild(
            svgEl(
              "title",
              null,
              `${sector.name} · Fila ${row.row ?? ""}${
                seat.number !== undefined ? ` · Assento ${seat.number}` : ""
              }`
            )
          );

          if (interactive) {
            seatGroup.style.cursor =
              status === "FREE" || isSelected ? "pointer" : "not-allowed";
            seatGroup.setAttribute("tabindex", 0);
            seatGroup.setAttribute("role", "button");
            seatGroup.setAttribute(
              "aria-label",
              `${sector.name}, fila ${row.row ?? ""}, assento ${
                seat.number ?? ""
              }: ${status}`
            );
            seatGroup.setAttribute(
              "aria-pressed",
              String(isSelected)
            );

            const handler = (event) => {
              event.stopPropagation();
              if (opts.onSeatClick) {
                opts.onSeatClick(seat, row, sector, seatGroup);
              }
            };

            seatGroup.addEventListener("click", handler);
            seatGroup.addEventListener("keydown", (event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                handler(event);
              }
            });
          }

          group.appendChild(seatGroup);
        });
      });

      // ---- Etiqueta do sector ----
      if (opts.showSectorLabels !== false) {
        const label = computeLabelPosition(sector, rows);
        const labelEl = svgEl(
          "text",
          {
            x: Math.round(label.x),
            y: Math.round(label.y),
            "text-anchor": label.anchor,
            "dominant-baseline": "central",
            transform: label.angle
              ? `rotate(${label.angle} ${Math.round(label.x)} ${Math.round(label.y)})`
              : null,
            class: "venue-sector-label",
            "data-sector-label": sector.id,
          },
          sector.name
        );
        group.appendChild(labelEl);
      }

      // ---- Área de hit transparente (modo editor) ----
      if (opts.sectorHitArea && bounds) {
        const pad = 14;
        group.appendChild(
          svgEl("rect", {
            x: Math.round(bounds.minX - pad),
            y: Math.round(bounds.minY - pad),
            width: Math.round(bounds.width + pad * 2),
            height: Math.round(bounds.height + pad * 2),
            rx: 8,
            fill: "transparent",
            class: "venue-sector-hit",
          })
        );
      }

      seatsLayer.appendChild(group);
    });

    svg.appendChild(seatsLayer);

    // Legenda de categoria (canto).
    if (opts.showCategoryBadge !== false) {
      svg.appendChild(
        svgEl(
          "text",
          {
            x: 30,
            y: 38,
            class: "venue-category-badge",
          },
          `${CATEGORY_ICONS[category]} ${CATEGORY_LABELS[category]}`
        )
      );
    }

    if (container) {
      container.replaceChildren(svg);
    }
    return svg;
  }

  global.VenueMap = {
    render: renderSeatMap,
    normalizeCategory,
    inferCategoryFromText,
    computeSeatPositions,
    sectorBounds,
    computeLabelPosition,
    isSidewaysRotation,
    CATEGORY_LABELS,
    CATEGORY_ICONS,
    SECTOR_COLORS,
    VIEW_W,
    VIEW_H,
    SEAT_SPACING_X,
    ROW_SPACING_Y,
    SEAT_W,
    SEAT_H,
  };
})(window);
