export default async function run(page, ui) {
  const log = [];

  await page.fill("#admin-email", "qa.temp@example.com");
  await page.fill("#admin-password", "QaTempPassword123!");
  await page.click("#login-form button[type=submit]");
  await page.waitForSelector("#template-editor", { state: "visible", timeout: 20000 });
  await page.waitForFunction(() => !!document.querySelector("#editor-map svg"), { timeout: 20000 });

  // Carrega layout de futebol do catálogo.
  const football = await page.evaluate(() => {
    const select = document.getElementById("editor-template");
    const option = [...select.options].find((item) => item.value.includes("estadio_11_de_novembro|football_default"));
    return option ? option.value : null;
  });
  await page.selectOption("#editor-template", football);
  await page.waitForFunction(
    () => document.querySelectorAll("#editor-map .venue-sector").length > 0,
    { timeout: 20000 }
  );

  log.push({
    step: "catalog",
    sectors: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-sector").length),
    seats: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-seat").length),
    turf: await page.evaluate(() => !!document.querySelector("#editor-map .field-football")),
    version: await page.evaluate(() => document.getElementById("editor-version-pill")?.textContent),
    state: await page.evaluate(() => document.getElementById("editor-state-pill")?.textContent),
  });

  // Verificar geometria das laterais: bancada vertical (width < height).
  log.push({
    step: "geometry",
    sectors: await page.evaluate(() => {
      const bases = [...document.querySelectorAll("#editor-map .venue-sector-base")];
      return bases.map((r) => {
        const w = Number(r.getAttribute("width"));
        const h = Number(r.getAttribute("height"));
        return {
          name: r.parentElement.querySelector("[data-sector-label]")?.textContent,
          w: Math.round(w),
          h: Math.round(h),
          vertical: h > w,
        };
      });
    }),
  });

  await page.evaluate(() => document.getElementById("template-editor").scrollIntoView({ block: "start" }));
  await page.waitForTimeout(400);
  await page.screenshot({ path: ".qa/final-editor.png" });
  await page.locator("#editor-map").screenshot({ path: ".qa/final-map.png" });

  // Zoom.
  await page.click("#editor-zoom-in");
  await page.click("#editor-zoom-in");
  await page.waitForTimeout(200);
  log.push({
    step: "zoom",
    viewBox: await page.evaluate(() => document.querySelector("#editor-map svg").getAttribute("viewBox")),
    label: await page.evaluate(() => document.getElementById("editor-zoom-label")?.textContent),
  });
  await page.click("#editor-zoom-fit");
  await page.waitForTimeout(200);

  // Seleccionar + rodar + arrastar.
  const hit = page.locator("#editor-map .venue-sector-hit").nth(1);
  const box = await hit.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await page.waitForTimeout(250);
  log.push({
    step: "select",
    selected: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-sector.is-selected").length),
  });
  await page.click("#editor-rotate-right");
  await page.waitForTimeout(150);

  const box2 = await page.locator("#editor-map .venue-sector-hit").nth(1).boundingBox();
  if (box2) {
    await page.mouse.move(box2.x + box2.width / 2, box2.y + box2.height / 2);
    await page.mouse.down();
    await page.mouse.move(box2.x + box2.width / 2 + 60, box2.y + box2.height / 2 + 30, { steps: 8 });
    await page.mouse.up();
    await page.waitForTimeout(250);
  }
  log.push({
    step: "drag",
    state: await page.evaluate(() => document.getElementById("editor-state-pill")?.textContent),
    status: await page.evaluate(() => document.getElementById("editor-stat-state")?.textContent),
  });

  // Adicionar, editar estado e guardar.
  await page.fill("#editor-sector-name", "Bancada Teste");
  await page.fill("#editor-sector-price", "12000");
  await page.fill("#editor-sector-rows", "A,B,C");
  await page.fill("#editor-sector-seats", "10");
  await page.click("#editor-sector-submit");
  await page.waitForTimeout(250);
  log.push({
    step: "add",
    sectors: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-sector").length),
    capacity: await page.evaluate(() => document.getElementById("editor-stat-seats")?.textContent),
  });

  await page.fill("#editor-name", "QA Redesign Teste");
  await page.click("#editor-save");
  await page.waitForFunction(
    () => /guardado com sucesso|actualizado com sucesso/i.test(document.getElementById("editor-message").textContent),
    { timeout: 15000 }
  );
  log.push({
    step: "save",
    message: await page.evaluate(() => document.getElementById("editor-message").textContent),
    state: await page.evaluate(() => document.getElementById("editor-state-pill")?.textContent),
  });

  // Eliminar o sector de teste (para não poluir).
  const saved = await page.evaluate(() => {
    const select = document.getElementById("editor-template");
    return select.value;
  });
  log.push({ step: "savedSelection", saved });

  return log;
}
