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
    step: "catalog loaded",
    sectors: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-sector").length),
    seats: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-seat").length),
    turf: await page.evaluate(() => !!document.querySelector("#editor-map .field-football")),
    version: await page.evaluate(() => document.getElementById("editor-version-pill")?.textContent),
    state: await page.evaluate(() => document.getElementById("editor-state-pill")?.textContent),
    statSectors: await page.evaluate(() => document.getElementById("editor-stat-sectors")?.textContent),
    statSeats: await page.evaluate(() => document.getElementById("editor-stat-seats")?.textContent),
    statRows: await page.evaluate(() => document.getElementById("editor-stat-rows")?.textContent),
  });

  // Scroll até ao editor.
  await page.evaluate(() => {
    document.getElementById("template-editor").scrollIntoView({ block: "start" });
  });
  await page.waitForTimeout(400);
  await page.screenshot({ path: ".qa/redesign-editor.png" });

  // Zoom in 2x e verificar viewBox.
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

  // Seleccionar um sector.
  const hit = page.locator("#editor-map .venue-sector-hit").nth(1);
  const box = await hit.boundingBox();
  if (box) {
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForTimeout(300);
  }
  log.push({
    step: "select",
    selected: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-sector.is-selected").length),
    listSelected: await page.evaluate(() => document.querySelectorAll("#editor-sector-list .editor-sector-item.is-selected").length),
    state: await page.evaluate(() => document.getElementById("editor-state-pill")?.textContent),
  });

  // Rodar.
  await page.click("#editor-rotate-right");
  await page.waitForTimeout(200);
  log.push({
    step: "rotate",
    state: await page.evaluate(() => document.getElementById("editor-stat-state")?.textContent),
  });

  // Adicionar sector.
  await page.fill("#editor-sector-name", "Bancada Teste");
  await page.fill("#editor-sector-price", "10000");
  await page.fill("#editor-sector-rows", "A,B");
  await page.fill("#editor-sector-seats", "8");
  await page.click("#editor-sector-submit");
  await page.waitForTimeout(300);
  log.push({
    step: "add sector",
    sectors: await page.evaluate(() => document.querySelectorAll("#editor-map .venue-sector").length),
    list: await page.evaluate(() => document.querySelectorAll("#editor-sector-list .editor-sector-item").length),
    capacity: await page.evaluate(() => document.getElementById("editor-stat-seats")?.textContent),
  });

  // Screenshot final do editor.
  await page.evaluate(() => {
    document.getElementById("template-editor").scrollIntoView({ block: "start" });
  });
  await page.waitForTimeout(300);
  await page.screenshot({ path: ".qa/redesign-editor-selected.png" });

  // Screenshot do mapa isolado.
  await page.locator("#editor-map").screenshot({ path: ".qa/redesign-map.png" });

  return log;
}
