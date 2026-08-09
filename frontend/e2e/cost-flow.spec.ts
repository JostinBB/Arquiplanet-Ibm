import { expect, test, type Locator } from "@playwright/test";

async function selectOptionContaining(select: Locator, text: string) {
  const option = select.locator("option").filter({ hasText: text }).first();
  const value = await option.getAttribute("value");
  expect(value, `No se encontró una opción que contenga «${text}»`).toBeTruthy();
  await select.selectOption(value!);
}

test("completes the simple workflow and deletes only project-owned records", async ({ page }) => {
  test.setTimeout(90_000);
  const suffix = Date.now().toString().slice(-6);
  const projectName = `Casa E2E ${suffix}`;
  const clientName = `Cliente flujo E2E ${suffix}`;
  const resourceName = `Cemento E2E ${suffix}`;
  const apuName = `Replanteo y nivelación E2E ${suffix}`;
  const budgetName = `Presupuesto ${projectName}`;

  await page.goto("/");
  await page.getByRole("button", { name: "Nuevo proyecto" }).click();
  await expect(page.getByLabel(/^Código$/)).toHaveCount(0);
  await page.getByLabel("Nombre del proyecto").fill(projectName);
  await page.getByLabel("Arquitecto o responsable").fill("Arq. Flujo E2E");
  await page.getByRole("button", { name: "Crear cliente" }).click();
  await page.getByLabel("Nombre del cliente").fill(clientName);
  await page.getByRole("button", { name: "Usar este cliente" }).click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByLabel("Ubicación").fill("Gualaceo");
  await page.locator(".location-results button").filter({ hasText: "Gualaceo" }).first().click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByLabel("Tipo de proyecto").selectOption({ label: "Vivienda" });
  await page.getByLabel("Fecha base de precios").fill("2026-08-01");
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByRole("radio", { name: "Sin plantilla" }).check();
  await page.getByRole("button", { name: "Revisar proyecto" }).click();
  await page.getByRole("button", { name: "Crear proyecto" }).click();
  await expect(page.getByRole("heading", { name: projectName })).toBeVisible();
  await page.getByRole("link", { name: /Proyectos$/ }).click();
  const projectCard = page.locator(".project-card").filter({ hasText: projectName });
  await expect(projectCard).toBeVisible();
  await expect(projectCard).toContainText(/Proyecto\s*\d+/);

  const projectsResponse = await page.request.get("/api/v1/projects");
  expect(projectsResponse.ok()).toBeTruthy();
  const projects = await projectsResponse.json() as Array<{
    id: string;
    name: string;
    canton: string;
    client: { id: string; name: string } | null;
  }>;
  const project = projects.find((candidate) => candidate.name === projectName);
  expect(project).toBeTruthy();
  expect(project?.canton).toBe("Gualaceo");

  await page.getByRole("link", { name: /Recursos$/ }).click();
  await page.getByRole("button", { name: "Nuevo recurso" }).click();
  await expect(page.getByLabel(/^Código$/)).toHaveCount(0);
  await page.getByLabel("Nombre").fill(resourceName);
  await page.getByRole("combobox", { name: "Categoría", exact: true }).selectOption("material");
  await selectOptionContaining(page.getByLabel("Unidad"), "Saco de 50 kg");
  await page.getByRole("button", { name: "Guardar recurso" }).click();
  await expect(page.getByRole("status")).toContainText(`${resourceName} se creó correctamente`);

  const resourceRow = page.getByRole("row", { name: new RegExp(resourceName) });
  await resourceRow.getByRole("button", { name: "Ver precios" }).click();
  await page.getByLabel("Precio USD").fill("8,70");
  await page.getByLabel("Fuente").fill("Proveedor E2E Cuenca");
  await expect(page.getByLabel("Ciudad o cantón").locator("option:checked")).toHaveText("Gualaceo");
  await page.getByRole("button", { name: "Guardar precio" }).click();
  await expect(page.getByText("$8,70")).toBeVisible();

  await page.getByRole("link", { name: /APUs$/ }).click();
  await page.getByRole("button", { name: "Nuevo APU" }).click();
  await expect(page.getByLabel(/^Código$/)).toHaveCount(0);
  await page.getByLabel("Nombre").fill(apuName);
  await page.locator("form.editor-panel").getByLabel("Clasificación").selectOption("preliminares");
  await selectOptionContaining(page.getByLabel("Unidad de salida"), "Metro cúbico");
  await page.getByRole("button", { name: "Crear borrador" }).click();
  await expect(page.locator(".apu-detail .coordinate")).toContainText(/APU \d+ · Versión 1/);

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
  await expect(page.getByText("Precio unitario del APU")).toBeVisible();
  await page.getByRole("button", { name: "Publicar APU" }).click();
  await expect(page.locator(".apu-detail .status-badge")).toHaveText("Publicado");

  const generalApusResponse = await page.request.get("/api/v1/apus?scope=general");
  const generalApus = await generalApusResponse.json() as Array<{ id: string; name: string }>;
  const generalApu = generalApus.find((candidate) => candidate.name === apuName);
  expect(generalApu).toBeTruthy();
  const projectApusResponse = await page.request.get(`/api/v1/apus?scope=project&project_id=${project!.id}`);
  const projectApus = await projectApusResponse.json() as Array<{ id: string; name: string }>;
  const projectApu = projectApus.find((candidate) => candidate.name === apuName);
  expect(projectApu).toBeTruthy();

  await page.getByRole("link", { name: /Presupuestos$/ }).click();
  await page.getByRole("button", { name: "Nuevo presupuesto" }).click();
  await selectOptionContaining(page.getByLabel("Proyecto"), projectName);
  await expect(page.getByLabel(/^Código$/)).toHaveCount(0);
  await page.getByLabel("Nombre").fill(budgetName);
  await page.getByRole("button", { name: "Crear presupuesto" }).click();

  await page.getByRole("button", { name: "+ Rubro" }).click();
  await page.getByLabel("Clasificación oficial").selectOption("preliminares");
  await page.getByRole("button", { name: "Guardar capítulo" }).click();
  await expect(page.locator(".budget-table").getByRole("cell", { name: "OBRAS PRELIMINARES", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "+ Partida" }).click();
  await selectOptionContaining(page.getByLabel("APU publicado"), apuName);
  await expect(page.getByLabel("Descripción")).toHaveValue(apuName);
  await page.getByLabel("Cantidad").fill("2.500000");
  await page.getByRole("button", { name: "Guardar partida" }).click();
  await expect(page.getByText("$164,43").first()).toBeVisible();
  await page.getByRole("button", { name: "Publicar presupuesto" }).click();
  await expect(page.locator(".budget-detail .editor-toolbar .status-badge")).toHaveText("Publicado");

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exportar Excel" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^PRJ-\d+_PRES-\d+_R1_2026-08-01\.xlsx$/);

  const budgetsResponse = await page.request.get(`/api/v1/budgets?project_id=${project!.id}`);
  const budgets = await budgetsResponse.json() as Array<{ id: string; name: string }>;
  const budget = budgets.find((candidate) => candidate.name === budgetName);
  expect(budget).toBeTruthy();

  await page.getByRole("link", { name: /Proyectos$/ }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.locator(".project-card").filter({ hasText: projectName }).getByRole("button", { name: `Eliminar ${projectName}` }).click();
  await expect(page.locator(".project-card").filter({ hasText: projectName })).toHaveCount(0);

  expect((await page.request.get(`/api/v1/projects/${project!.id}`)).status()).toBe(404);
  expect((await page.request.get(`/api/v1/apus/${projectApu!.id}`)).status()).toBe(404);
  expect((await page.request.get(`/api/v1/budgets/${budget!.id}`)).status()).toBe(404);
  expect((await page.request.get(`/api/v1/apus/${generalApu!.id}`)).status()).toBe(200);
  expect((await page.request.post(`/api/v1/clients/${project!.client!.id}/archive`)).ok()).toBeTruthy();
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

test("APUs no desborda en una ventana compacta", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 844 });
  await page.goto("/apus");
  await page.locator("main").waitFor();
  const metrics = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.clientWidth);
});
