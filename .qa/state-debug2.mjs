export default async function run(page, ui) {
  const log = {};
  await page.fill("#admin-email", "qa.temp@example.com");
  await page.fill("#admin-password", "QaTempPassword123!");
  await page.click("#login-form button[type=submit]");
  await page.waitForSelector("#template-editor", { state: "visible", timeout: 20000 });
  await page.waitForFunction(() => !!document.querySelector("#editor-map svg"), { timeout: 20000 });

  const football = await page.evaluate(() => {
    const select = document.getElementById("editor-template");
    const option = [...select.options].find((item) => item.value.includes("estadio_11_de_novembro|football_compact"));
    return option ? option.value : null;
  });
  await page.selectOption("#editor-template", football);
  await page.waitForFunction(() => document.querySelectorAll("#editor-map .venue-sector").length > 0, { timeout: 20000 });

  await page.fill("#editor-name", "QA State Check 2");
  await page.evaluate(() => {
    const orig = window.fetch;
    window.__lastFetch = [];
    window.fetch = async (...args) => {
      const res = await orig(...args);
      window.__lastFetch.push({ url: String(args[0]), method: args[1]?.method || "GET", status: res.status });
      return res;
    };
  });
  await page.click("#editor-save");
  await page.waitForFunction(() => /guardado com sucesso|actualizado com sucesso/i.test(document.getElementById("editor-message").textContent), { timeout: 15000 });
  await page.waitForTimeout(500);

  log.afterSave = await page.evaluate(() => ({
    state: document.getElementById("editor-state-pill")?.textContent,
    status: document.getElementById("editor-stat-state")?.textContent,
    selectValue: document.getElementById("editor-template").value,
    getState: (() => { try { const s = window.TemplateEditor.getState(); return { source: s.currentSource, dirty: s.dirty }; } catch(e) { return String(e); } })(),
    fetches: window.__lastFetch,
  }));

  return log;
}
