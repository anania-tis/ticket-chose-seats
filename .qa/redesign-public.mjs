export default async function run(page, ui) {
  const log = {};

  await page.waitForFunction(
    () => document.querySelectorAll("#event-select option[value]").length > 1,
    { timeout: 20000 }
  );

  // Encontra um evento com futebol / sectores.
  const events = await page.evaluate(() =>
    [...document.querySelectorAll("#event-select option")]
      .filter((o) => o.value)
      .map((o) => ({ value: o.value, text: o.textContent }))
  );
  log.events = events.length;

  const target = events.find((e) => /Futebol|Estádio|11 de Novembro/i.test(e.text)) || events[0];
  log.target = target;

  await page.selectOption("#event-select", target.value);
  await page.waitForSelector("#seating-map svg.venue-map", { timeout: 20000 });
  await page.waitForTimeout(600);

  log.map = await page.evaluate(() => ({
    turf: !!document.querySelector("#seating-map .field-football"),
    stadiumBg: !!document.querySelector("#seating-map .venue-stands"),
    sectors: document.querySelectorAll("#seating-map .venue-sector").length,
    seats: document.querySelectorAll("#seating-map .venue-seat").length,
    labels: document.querySelectorAll("#seating-map .venue-sector-label").length,
    legend: document.querySelectorAll("#seating-legend-sectors .sector-legend-item").length,
  }));

  await page.evaluate(() => {
    document.querySelector(".seating-section").scrollIntoView({ block: "start" });
  });
  await page.waitForTimeout(400);
  await page.screenshot({ path: ".qa/redesign-public.png" });

  // Seleccionar um assento livre.
  const free = page.locator("#seating-map .venue-seat.is-free").first();
  const box = await free.boundingBox();
  if (box) {
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForTimeout(400);
  }
  log.afterSelect = await page.evaluate(() => ({
    selected: document.querySelectorAll("#seating-map .venue-seat.is-selected").length,
    summary: document.getElementById("selection-summary").textContent,
    bookingDisabled: document.getElementById("booking-button").disabled,
  }));

  return log;
}
