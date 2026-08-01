import { expect, test } from "@playwright/test";

test("completa proyecto, recurso, APU, presupuesto y Excel", async ({ page }) => {
  const suffix = Date.now().toString().slice(-6);
  const projectCode = `PRJ-${suffix}`;
  const resourceCode = `MAT-${suffix}`;
  const apuCode = `APU-${suffix}`;
  const budgetCode = `PRES-${suffix}`;
  await page.goto("/");
  await page.getByRole("button", { name: "Nuevo proyecto" }).click();
  await page.getByLabel("Código").fill(projectCode);
  await page.getByLabel("Nombre").fill("Casa E2E Cuenca");
  await page.getByLabel("Cantón").fill("Cuenca");
  await page.getByLabel("Fecha base").fill("2026-07-31");
  await page.getByRole("button", { name: "Guardar proyecto" }).click();
  await expect(page.getByRole("row", { name: new RegExp(projectCode) })).toBeVisible();

  await page.getByRole("link", { name: /Recursos$/ }).click();
  await page.getByRole("button", { name: "Nuevo recurso" }).click();
  await page.getByLabel("Código").fill(resourceCode);
  await page.getByLabel("Nombre").fill("Cemento E2E");
  await page.getByLabel("Categoría").selectOption("material");
  await page.getByLabel("Unidad").selectOption({ label: "saco — Saco de 50 kg" });
  await page.getByRole("button", { name: "Guardar recurso" }).click();
  const resourceRow = page.getByRole("row", { name: new RegExp(resourceCode) });
  await resourceRow.getByRole("button", { name: "Ver precios" }).click();
  await page.getByLabel("Precio USD").fill("8,70");
  await page.getByLabel("Fuente").fill("Proveedor E2E Cuenca");
  await page.getByRole("button", { name: "Guardar precio" }).click();
  await expect(page.getByText("$8,70")).toBeVisible();

  await page.getByRole("link", { name: /APUs$/ }).click();
  await page.getByRole("button", { name: "Nuevo APU" }).click();
  await page.getByLabel("Código").fill(apuCode);
  await page.getByLabel("Nombre").fill("Hormigón E2E");
  await page.getByLabel("Unidad de salida").selectOption({ label: "m³ — Metro cúbico" });
  await page.getByRole("button", { name: "Crear borrador" }).click();
  await page.getByRole("button", { name: "Agregar componente" }).click();
  await page.getByLabel("Recurso").selectOption({ label: `${resourceCode} — Cemento E2E` });
  await page.getByLabel("Registro de precio").selectOption({ index: 1 });
  await page.getByLabel("Coeficiente").fill("7.200000");
  await page.getByLabel("Desperdicio").fill("0.050000");
  await page.getByRole("button", { name: "Guardar componente" }).click();
  await expect(page.getByText("$65,77").first()).toBeVisible();
  await page.getByRole("button", { name: "Publicar APU" }).click();
  await expect(page.locator(".apu-detail .editor-toolbar .status-badge")).toHaveText("Publicado");

  await page.getByRole("link", { name: /Presupuestos$/ }).click();
  await page.getByRole("button", { name: "Nuevo presupuesto" }).click();
  await page.getByLabel("Proyecto").selectOption({ label: `${projectCode} — Casa E2E Cuenca` });
  await page.getByLabel("Código").fill(budgetCode);
  await page.getByLabel("Nombre").fill("Presupuesto Casa E2E");
  await page.getByRole("button", { name: "Crear borrador" }).click();
  await page.getByRole("button", { name: "+ Rubro" }).click();
  await page.getByLabel("Código").fill("01");
  await page.getByLabel("Nombre").fill("Estructura");
  await page.getByRole("button", { name: "Guardar rubro" }).click();
  await page.getByRole("button", { name: "+ Partida" }).click();
  await page.getByLabel("Código").fill("01.001");
  await page.getByLabel("Descripción").fill("Hormigón simple E2E");
  await page.getByLabel("Cantidad").fill("2.500000");
  await page.getByLabel("APU publicado").selectOption({ label: `${apuCode} V1 — $65,77` });
  await page.getByRole("button", { name: "Guardar partida" }).click();
  await expect(page.getByText("$164,43").first()).toBeVisible();
  await page.getByRole("button", { name: "Publicar presupuesto" }).click();
  await expect(page.locator(".budget-detail .editor-toolbar .status-badge")).toHaveText("Publicado");

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exportar Excel" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(`${projectCode}_${budgetCode}_R1_2026-07-31.xlsx`);
});

test("la mesa técnica no desborda la pantalla móvil", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/budgets");
  await page.getByText("Presupuestos", { exact: true }).first().waitFor();
  const metrics = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.clientWidth);
});
