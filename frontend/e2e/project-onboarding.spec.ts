import { expect, test } from "@playwright/test";


test("project onboarding and dashboard work on desktop and mobile", async ({ page }) => {
  test.setTimeout(90_000);
  const suffix = Date.now().toString().slice(-7);
  const projectName = `Vivienda E2E Paccha ${suffix}`;
  const clientName = `Cliente E2E ${suffix}`;

  await page.goto("/projects");
  await page.getByRole("button", { name: "Nuevo proyecto" }).click();
  await page.getByLabel("Nombre del proyecto").fill(projectName);
  await page.getByLabel("Arquitecto o responsable").fill("Arq. E2E");
  await page.getByRole("button", { name: "Crear cliente" }).click();
  await page.getByLabel("Nombre del cliente").fill(clientName);
  await page.getByRole("button", { name: "Usar este cliente" }).click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page.getByLabel("Ubicación")).toHaveValue(/Paccha/);
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByLabel("Tipo de proyecto").selectOption({ label: "Vivienda" });
  await page.getByLabel("Área aproximada").fill("120.500000");
  await page.getByLabel("Número de plantas").fill("1");
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByRole("radio", { name: "Vivienda básica" }).check();
  await page.getByRole("button", { name: "Revisar proyecto" }).click();
  await page.getByRole("button", { name: "Crear proyecto" }).click();

  await expect(page.getByRole("heading", { name: projectName })).toBeVisible();
  await expect(page.getByText("$0,00")).toBeVisible();
  await expect(page.getByRole("link", { name: "Crear cronograma" })).toBeVisible();

  const projectResponse = await page.request.get("/api/v1/projects");
  expect(projectResponse.ok()).toBeTruthy();
  const projects = await projectResponse.json() as Array<{
    id: string; name: string; parish: string | null; approx_area: string | null;
    client: { id: string; name: string } | null;
  }>;
  const project = projects.find((candidate) => candidate.name === projectName);
  expect(project).toBeTruthy();
  expect(project?.parish).toBe("Paccha");
  expect(project?.approx_area).toBe("120.500000");
  expect(project?.client?.name).toBe(clientName);

  const calendars = await (await page.request.get(`/api/v1/work-calendars?project_id=${project!.id}`)).json() as Array<{ weekdays: Array<{ weekday: number; is_working: boolean }> }>;
  expect(calendars).toHaveLength(1);
  expect(calendars[0].weekdays.filter((day) => day.is_working).map((day) => day.weekday)).toEqual([0, 1, 2, 3, 4, 5]);
  const budgets = await (await page.request.get(`/api/v1/budgets?project_id=${project!.id}`)).json() as Array<{ total_cents: number; sections: Array<{ items: unknown[] }> }>;
  expect(budgets).toHaveLength(1);
  expect(budgets[0].total_cents).toBe(0);
  expect(budgets[0].sections.length).toBeGreaterThan(0);
  expect(budgets[0].sections.every((section) => section.items.length === 0)).toBeTruthy();

  await page.setViewportSize({ width: 390, height: 844 });
  const fit = await page.evaluate(() => ({
    client: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  expect(fit.scroll).toBeLessThanOrEqual(fit.client);

  expect((await page.request.delete(`/api/v1/projects/${project!.id}`)).status()).toBe(204);
  expect((await page.request.post(`/api/v1/clients/${project!.client!.id}/archive`)).ok()).toBeTruthy();
});
