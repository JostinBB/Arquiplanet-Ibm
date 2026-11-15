import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";


const PDF_PATH = fileURLToPath(new URL("./fixtures/plano-demo.pdf", import.meta.url));
const IFC_PATH = fileURLToPath(new URL("./fixtures/modelo-demo.ifc", import.meta.url));

interface ProjectRead {
  id: string;
  name: string;
  code: string;
  canton: string;
}

interface DropFile {
  name: string;
  mimeType: string;
  base64: string;
}

async function createIsolatedProject(
  request: APIRequestContext,
  projectName: string,
): Promise<ProjectRead> {
  const cantonsResponse = await request.get("/api/v1/locations/cantons", {
    params: { province: "Azuay" },
  });
  expect(cantonsResponse.status()).toBe(200);
  const cantons = await cantonsResponse.json() as Array<{ id: string; name: string }>;
  const cuenca = cantons.find((canton) => canton.name === "Cuenca");
  expect(cuenca, "El catálogo debe incluir el cantón Cuenca").toBeTruthy();

  const response = await request.post("/api/v1/projects", {
    data: {
      name: projectName,
      description: "Obra aislada para validar la bóveda documental",
      canton_id: cuenca!.id,
      currency: "USD",
      base_date: "2026-08-10",
    },
  });
  expect(response.status()).toBe(201);
  return await response.json() as ProjectRead;
}

async function createFolder(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: "Crear carpeta" }).first().click();
  const dialog = page.getByRole("dialog", { name: "Nueva carpeta" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("textbox", { name: "Nombre de la carpeta" }).fill(name);
  await dialog.getByRole("button", { name: "Guardar carpeta" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("button", { name: `Abrir detalles de ${name}` })).toBeVisible();
}

async function openFolder(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: `Abrir detalles de ${name}` }).dblclick();
  const breadcrumbs = page.getByRole("navigation", { name: "Ruta de carpetas" });
  await expect(breadcrumbs.getByRole("button", { name, exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );
}

async function dropFiles(page: Page, files: DropFile[]): Promise<void> {
  const dataTransfer = await page.evaluateHandle((serializedFiles) => {
    const transfer = new DataTransfer();
    for (const serialized of serializedFiles) {
      const binary = atob(serialized.base64);
      const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
      transfer.items.add(new File([bytes], serialized.name, { type: serialized.mimeType }));
    }
    return transfer;
  }, files);
  const dropZone = page.getByRole("main", { name: "Zona de carga" });
  try {
    await dropZone.dispatchEvent("dragenter", { dataTransfer });
    await expect(page.getByRole("status", { name: "" }).filter({
      hasText: "Suelta los archivos para cargarlos",
    })).toBeVisible();
    await dropZone.dispatchEvent("dragover", { dataTransfer });
    await dropZone.dispatchEvent("drop", { dataTransfer });
  } finally {
    await dataTransfer.dispose();
  }
}

async function expectUploadComplete(page: Page, filename: string): Promise<void> {
  const queue = page.getByLabel("Cola de cargas");
  const item = queue.locator("li").filter({ hasText: filename });
  await expect(item).toContainText("Carga completa", { timeout: 30_000 });
  await expect(item.getByRole("progressbar", { name: `Progreso de ${filename}` }))
    .toHaveAttribute("aria-valuenow", "100");
}

async function downloadedBytes(page: Page, action: () => Promise<void>): Promise<{
  bytes: Buffer;
  filename: string;
}> {
  const downloadPromise = page.waitForEvent("download");
  await action();
  const download = await downloadPromise;
  const path = await download.path();
  expect(path, `La descarga ${download.suggestedFilename()} debe conservar un archivo local`).toBeTruthy();
  return {
    bytes: await readFile(path!),
    filename: download.suggestedFilename(),
  };
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const metrics = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.clientWidth);
}

test("gestiona archivos, revisiones y papelera de una obra real", async ({ page, request }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 900 });

  const suffix = `${Date.now()}-${test.info().workerIndex}`;
  const projectName = `Obra documental E2E ${suffix}`;
  const pdfBytes = await readFile(PDF_PATH);
  const ifcBytes = await readFile(IFC_PATH);
  const revisedPdfBytes = Buffer.concat([pdfBytes, Buffer.from("\n% Arquiplanet revision E2E 2\n")]);
  const apiFailures: string[] = [];
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  let projectId: string | null = null;

  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("response", (response) => {
    const pathname = new URL(response.url()).pathname;
    if (pathname.startsWith("/api/v1/") && (response.status() === 404 || response.status() >= 500)) {
      apiFailures.push(`${response.status()} ${response.request().method()} ${pathname}`);
    }
  });

  try {
    const project = await createIsolatedProject(request, projectName);
    projectId = project.id;
    expect(project.canton).toBe("Cuenca");

    await page.goto(`/projects/${project.id}`);
    await expect(page.getByRole("heading", { name: projectName })).toBeVisible();
    await page.getByRole("link", { name: /Archivos$/ }).click();
    await expect(page).toHaveURL(new RegExp(`/projects/${project.id}/files$`));
    await expect(page.getByRole("heading", { name: "Archivos de la obra" })).toBeVisible();

    const createFolderTrigger = page.getByRole("button", { name: "Crear carpeta" }).first();
    await createFolderTrigger.click();
    const destinationDialog = page.getByRole("dialog", { name: "Nueva carpeta" });
    await expect(destinationDialog.getByRole("combobox", { name: /Categor.*de la carpeta/ })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(destinationDialog).toHaveCount(0);
    await expect(createFolderTrigger).toBeFocused();

    await page.getByRole("button", { name: /^Planos CAD/ }).click();
    await createFolder(page, "Diseño");
    await openFolder(page, "Diseño");
    await createFolder(page, "Entregables");
    await openFolder(page, "Entregables");

    await dropFiles(page, [
      { name: "plano-demo.pdf", mimeType: "application/pdf", base64: pdfBytes.toString("base64") },
      { name: "modelo-demo.ifc", mimeType: "application/octet-stream", base64: ifcBytes.toString("base64") },
    ]);
    await expectUploadComplete(page, "plano-demo.pdf");
    await expectUploadComplete(page, "modelo-demo.ifc");
    await expect(page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir detalles de modelo-demo.ifc" })).toBeVisible();

    await page.getByRole("checkbox", { name: "Seleccionar plano-demo.pdf" }).check();
    await page.getByRole("button", { name: /Mover selecci/ }).click();
    const moveDialog = page.getByRole("dialog", { name: /Mover selecci/ });
    await expect(moveDialog.getByRole("option", { name: /Dise.*Entregables/ })).toBeAttached();
    await page.keyboard.press("Escape");
    await expect(moveDialog).toHaveCount(0);
    await page.getByRole("checkbox", { name: "Seleccionar plano-demo.pdf" }).uncheck();

    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("checkbox", { name: "Seleccionar plano-demo.pdf" }).check();
    const queueBox = await page.getByLabel("Cola de cargas").boundingBox();
    const selectionBox = await page.getByLabel(/Acciones de la selecci/).boundingBox();
    expect(queueBox).toBeTruthy();
    expect(selectionBox).toBeTruthy();
    expect(queueBox!.y + queueBox!.height).toBeLessThanOrEqual(selectionBox!.y);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.reload();
    await expect(page.getByRole("heading", { name: "Archivos de la obra" })).toBeVisible();
    await openFolder(page, "Diseño");
    await openFolder(page, "Entregables");

    const details = page.getByRole("complementary", { name: "Detalles del elemento" });
    await page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" }).click();
    const previewTrigger = details.getByRole("button", { name: "Vista previa de plano-demo.pdf" });
    await previewTrigger.click();
    const preview = page.getByRole("dialog", { name: "Vista previa de plano-demo.pdf" });
    await expect(preview).toBeVisible();
    await expect(preview.getByTitle("Vista previa de plano-demo.pdf")).toHaveAttribute("src", /^blob:/);
    await page.keyboard.press("Escape");
    await expect(preview).toHaveCount(0);
    await expect(previewTrigger).toBeFocused();

    await page.getByRole("button", { name: "Abrir detalles de modelo-demo.ifc" }).click();
    await expect(details.getByRole("button", { name: "Vista previa de modelo-demo.ifc" })).toHaveCount(0);
    const ifcDownload = await downloadedBytes(page, async () => {
      await details.getByRole("button", { name: "Descargar modelo-demo.ifc" }).click();
    });
    expect(ifcDownload.filename).toBe("modelo-demo.ifc");
    expect(ifcDownload.bytes.equals(ifcBytes)).toBeTruthy();

    await page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" }).click();
    const revisionUpload = page.waitForResponse((response) => (
      response.request().method() === "POST"
      && response.url().includes(`/projects/${project.id}/documents/documents/`)
      && response.url().endsWith("/revisions")
    ));
    await details.getByLabel("Subir nueva revisión de plano-demo.pdf").setInputFiles({
      name: "plano-demo.pdf",
      mimeType: "application/pdf",
      buffer: revisedPdfBytes,
    });
    expect((await revisionUpload).status()).toBe(201);
    await expect(details.getByText("R2 de 2")).toBeVisible();
    await expect(details.getByRole("button", { name: "Descargar revisión R1" })).toBeVisible();
    const firstRevision = await downloadedBytes(page, async () => {
      await details.getByRole("button", { name: "Descargar revisión R1" }).click();
    });
    expect(firstRevision.filename).toBe("plano-demo.pdf");
    expect(firstRevision.bytes.equals(pdfBytes)).toBeTruthy();

    await page.getByRole("checkbox", { name: "Seleccionar plano-demo.pdf" }).check();
    await page.getByRole("checkbox", { name: "Seleccionar modelo-demo.ifc" }).check();
    const selectionActions = page.getByLabel("Acciones de la selección");
    await expect(selectionActions).toContainText("2 seleccionados");
    const archive = await downloadedBytes(page, async () => {
      await selectionActions.getByRole("button", { name: "Descargar selección" }).click();
    });
    expect(archive.filename).toMatch(/-archivos\.zip$/);
    expect(archive.bytes.subarray(0, 4).equals(Buffer.from([0x50, 0x4b, 0x03, 0x04]))).toBeTruthy();

    const trashResponse = page.waitForResponse((response) => (
      response.request().method() === "POST" && response.url().endsWith("/documents/trash")
    ));
    await selectionActions.getByRole("button", { name: "Enviar a papelera" }).click();
    expect((await trashResponse).status()).toBe(200);
    await expect(page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Abrir detalles de modelo-demo.ifc" })).toHaveCount(0);

    await page.getByRole("button", { name: "Papelera" }).click();
    await expect(page.getByRole("heading", { name: "Papelera documental" })).toBeVisible();
    for (const filename of ["plano-demo.pdf", "modelo-demo.ifc"]) {
      const restoreResponse = page.waitForResponse((response) => (
        response.request().method() === "POST" && response.url().endsWith("/documents/restore")
      ));
      await page.getByRole("button", { name: `Restaurar ${filename}` }).click();
      expect((await restoreResponse).status()).toBe(200);
      await expect(page.getByRole("button", { name: `Restaurar ${filename}` })).toHaveCount(0);
    }
    await expect(page.getByRole("heading", { name: "La papelera está vacía" })).toBeVisible();
    await page.getByRole("button", { name: "Volver a archivos" }).click();
    await expect(page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir detalles de modelo-demo.ifc" })).toBeVisible();
    await expectNoHorizontalOverflow(page);

    await page.reload();
    await expect(page.getByRole("heading", { name: "Archivos de la obra" })).toBeVisible();
    await openFolder(page, "Diseño");
    await openFolder(page, "Entregables");
    await expect(page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir detalles de modelo-demo.ifc" })).toBeVisible();

    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await expect(page.getByRole("heading", { name: "Archivos de la obra" })).toBeVisible();
    await openFolder(page, "Diseño");
    await openFolder(page, "Entregables");
    await expect(page.getByRole("button", { name: "Abrir detalles de plano-demo.pdf" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir detalles de modelo-demo.ifc" })).toBeVisible();
    await expectNoHorizontalOverflow(page);

    expect(consoleErrors, `Errores de consola: ${consoleErrors.join("\n")}`).toEqual([]);
    expect(pageErrors, `Errores no controlados: ${pageErrors.join("\n")}`).toEqual([]);
    expect(apiFailures, `Respuestas API 404/5xx: ${apiFailures.join("\n")}`).toEqual([]);

    const cleanup = await request.delete(`/api/v1/projects/${project.id}`);
    expect(cleanup.status()).toBe(204);
    projectId = null;
  } finally {
    if (projectId) await request.delete(`/api/v1/projects/${projectId}`);
  }
});
