import { expect, test, type Locator } from "@playwright/test";

async function selectOptionContaining(select: Locator, text: string) {
  const option = select.locator("option").filter({ hasText: text }).first();
  const value = await option.getAttribute("value");
  expect(value, `No se encontró una opción que contenga «${text}»`).toBeTruthy();
  await select.selectOption(value!);
}

test("selects a general APU, copies it, publishes it, and adds it to a classified budget", async ({ page }) => {
  test.setTimeout(60_000);
  const suffix = Date.now().toString().slice(-6);
  const projectCode = `PRJ-${suffix}`;
  const projectName = `Casa E2E ${suffix}`;
  const resourceName = `Cemento E2E ${suffix}`;
  const apuName = `Replanteo y nivelación E2E ${suffix}`;
  const budgetCode = `PRES-${suffix}`;

  await page.goto("/");
  await page.getByRole("button", { name: "Nuevo proyecto" }).click();
  await page.getByLabel("Código").fill(projectCode);
  await page.getByLabel("Nombre").fill(projectName);
  await page.getByLabel("Cantón").fill("Cuenca");
  await page.getByLabel("Fecha base").fill("2026-08-01");
  await page.getByRole("button", { name: "Guardar proyecto" }).click();
  await expect(page.getByRole("row", { name: new RegExp(projectCode) })).toBeVisible();

  await page.getByRole("link", { name: /Recursos$/ }).click();
  await page.getByRole("button", { name: "Nuevo recurso" }).click();
  await expect(page.getByLabel(/^Código$/)).toHaveCount(0);
  await page.getByLabel("Nombre").fill(resourceName);
  await page.getByRole("combobox", { name: "Categoría", exact: true }).selectOption("material");
  await selectOptionContaining(page.getByLabel("Unidad"), "Saco de 50 kg");
  await page.getByRole("button", { name: "Guardar recurso" }).click();
  await expect(page.getByRole("status")).toContainText(/código interno MAT-\d{4}/i);

  const resourceRow = page.getByRole("row", { name: new RegExp(resourceName) });
  await resourceRow.getByRole("button", { name: "Ver precios" }).click();
  await page.getByLabel("Precio USD").fill("8,70");
  await page.getByLabel("Fuente").fill("Proveedor E2E Cuenca");
  await page.getByRole("button", { name: "Guardar precio" }).click();
  await expect(page.getByText("$8,70")).toBeVisible();

  await page.getByRole("link", { name: /APUs$/ }).click();
  await page.getByRole("button", { name: "Nuevo APU" }).click();
  await expect(page.getByLabel(/^Código$/)).toHaveCount(0);
  await page.getByLabel("Nombre").fill(apuName);
  await page.locator("form.editor-panel").getByLabel("Clasificación").selectOption("preliminares");
  await selectOptionContaining(page.getByLabel("Unidad de salida"), "Metro cúbico");
  await page.getByRole("button", { name: "Crear borrador" }).click();
  await expect(page.locator(".apu-detail .coordinate")).toContainText(/PRE-\d{4} \/ V1/);

  await page.getByRole("button", { name: "Agregar componente" }).click();
  await selectOptionContaining(page.getByLabel("Recurso"), resourceName);
  await page.getByLabel("Registro de precio").selectOption({ index: 1 });
  await page.getByLabel("Cantidad").fill("7.200000");
  await page.getByLabel("Desperdicio").fill("0.050000");
  await page.getByRole("button", { name: "Guardar componente" }).click();
  await expect(page.getByText("$65,77").first()).toBeVisible();
  await page.getByRole("button", { name: "Publicar APU" }).click();
  await expect(page.locator(".apu-detail .editor-toolbar .status-badge")).toHaveText("Publicado");

  const sourceCheckbox = page.getByRole("checkbox", { name: new RegExp(apuName, "i") });
  await expect(sourceCheckbox).toBeEnabled();
  await sourceCheckbox.check();
  await selectOptionContaining(page.getByLabel("Proyecto destino"), projectName);
  await page.getByRole("button", { name: "Copiar 1 APU" }).click();
  await expect(page.getByRole("status")).toContainText("1 APU copiado al proyecto");

  await page.getByRole("button", { name: "Proyecto", exact: true }).click();
  await page.getByRole("button", { name: new RegExp(apuName, "i") }).click();
  await expect(page.locator(".apu-detail .status-badge")).toHaveText("Borrador");
  const copiedApuCode = (await page.locator(".apu-detail .coordinate").textContent())?.split("/")[0].trim();
  expect(copiedApuCode).toMatch(/^PRE-\d{4}$/);
  await expect(page.getByText("Precio unitario del APU")).toBeVisible();
  await page.getByRole("button", { name: "Publicar APU" }).click();
  await expect(page.locator(".apu-detail .status-badge")).toHaveText("Publicado");

  await page.getByRole("link", { name: /Presupuestos$/ }).click();
  await page.getByRole("button", { name: "Nuevo presupuesto" }).click();
  await selectOptionContaining(page.getByLabel("Proyecto"), projectName);
  await page.getByLabel("Código").fill(budgetCode);
  await page.getByLabel("Nombre").fill(`Presupuesto ${projectName}`);
  await page.getByRole("button", { name: "Crear borrador" }).click();

  await page.getByRole("button", { name: "+ Rubro" }).click();
  await page.getByLabel("Clasificación oficial").selectOption("preliminares");
  await page.getByRole("button", { name: "Guardar capítulo" }).click();
  await expect(page.locator(".budget-table").getByText("OBRAS PRELIMINARES", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "+ Partida" }).click();
  await selectOptionContaining(page.getByLabel("APU publicado"), copiedApuCode!);
  await expect(page.getByLabel("Descripción")).toHaveValue(apuName);
  await page.getByLabel("Cantidad").fill("2.500000");
  await page.getByRole("button", { name: "Guardar partida" }).click();
  await expect(page.getByText("$164,43").first()).toBeVisible();
  await page.getByRole("button", { name: "Publicar presupuesto" }).click();
  await expect(page.locator(".budget-detail .editor-toolbar .status-badge")).toHaveText("Publicado");

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exportar Excel" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(`${projectCode}_${budgetCode}_R1_2026-08-01.xlsx`);
});

for (const route of ["/resources", "/apus", "/budgets"]) {
  test(`${route} no desborda la pantalla móvil`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(route);
    await page.locator("main").waitFor();
    const metrics = await page.evaluate(() => ({
      clientWidth: document.documentElement.clientWidth,
      scrollWidth: document.documentElement.scrollWidth,
    }));
    expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.clientWidth);

    if (route === "/apus") {
      const library = page.locator(".apu-index .record-list");
      await expect(library).toBeVisible();
      const dimensions = await library.evaluate((element) => ({
        clientHeight: element.clientHeight,
        maxHeight: Number.parseFloat(window.getComputedStyle(element).maxHeight),
        overflowY: window.getComputedStyle(element).overflowY,
        overscrollBehaviorY: window.getComputedStyle(element).overscrollBehaviorY,
        viewportHeight: window.innerHeight,
      }));
      expect(dimensions.clientHeight).toBeLessThanOrEqual(dimensions.viewportHeight * 0.6);
      expect(dimensions.maxHeight).toBeCloseTo(dimensions.viewportHeight * 0.55, 0);
      expect(dimensions.overflowY).toBe("auto");
      expect(dimensions.overscrollBehaviorY).toBe("contain");

      await library.locator("article > button").first().click();
      const technicalTable = page.locator(".apu-detail .technical-table").first();
      await expect(technicalTable).toBeVisible();
      const tableWidths = await technicalTable.evaluate((table) => ({
        viewport: table.closest(".table-scroll")?.clientWidth ?? 0,
        panel: table.closest(".apu-detail")?.clientWidth ?? 0,
        overflowX: table.closest(".table-scroll")
          ? window.getComputedStyle(table.closest(".table-scroll")!).overflowX
          : "",
      }));
      expect(tableWidths.viewport).toBeGreaterThan(0);
      expect(tableWidths.viewport).toBeLessThanOrEqual(tableWidths.panel);
      expect(tableWidths.overflowX).toBe("auto");
    }
  });
}
