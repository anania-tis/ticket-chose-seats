export default async function run(page, ui) {
  const log = {};
  await page.fill("#admin-email", "qa.temp@example.com");
  await page.fill("#admin-password", "QaTempPassword123!");
  await page.click("#login-form button[type=submit]");
  await page.waitForSelector("#template-editor", { state: "visible", timeout: 20000 });
  await page.waitForFunction(() => !!document.querySelector("#editor-map svg"), { timeout: 20000 });

  const custom = await page.evaluate(() => {
    const select = document.getElementById("editor-template");
    const option = [...select.options].find((item) => item.value.includes("QA Redesign Teste"));
    return option ? option.value : null;
  });
  log.custom = custom;

  const football = await page.evaluate(() => {
    const select = document.getElementById("editor-template");
    const option = [...select.options].find((item) => item.value.includes("estadio_11_de_novembro|football_compact"));
    return option ? option.value : null;
  });
  await page.selectOption("#editor-template", football);
  await page.waitForFunction(() => document.querySelectorAll("#editor-map .venue-sector").length > 0, { timeout: 20000 });

  await page.fill("#editor-name", "QA State Check");
  await page.click("#editor-save");
  await page.waitForFunction(() => /guardado com sucesso|actualizado com sucesso/i.test(document.getElementById("editor-message").textContent), { timeout: 15000 });
  await page.waitForTimeout(400);

  log.afterSave = await page.evaluate(() => ({
    state: document.getElementById("editor-state-pill")?.textContent,
    status: document.getElementById("editor-stat-state")?.textContent,
    selectValue: document.getElementById("editor-template").value,
    selectedOption: document.getElementById("editor-template").selectedOptions[0]?.textContent,
  }));

  return log;
}
