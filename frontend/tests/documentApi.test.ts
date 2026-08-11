import { afterEach, describe, expect, it, vi } from "vitest";

import {
  downloadAllProjectDocuments,
  downloadProjectDocument,
  downloadProjectDocumentSelection,
  uploadProjectDocument,
} from "../src/modules/documents/documentApi";
import { triggerDocumentDownload } from "../src/modules/documents/documentDownload";
import {
  api,
} from "../src/shared/api";

class FakeXmlHttpRequest {
  static instances: FakeXmlHttpRequest[] = [];

  readonly upload: { onprogress: ((event: ProgressEvent<EventTarget>) => void) | null } = {
    onprogress: null,
  };
  method = "";
  url = "";
  sentBody: Document | XMLHttpRequestBodyInit | null = null;
  status = 0;
  responseText = "";
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  aborted = false;

  constructor() {
    FakeXmlHttpRequest.instances.push(this);
  }

  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }

  send(body: Document | XMLHttpRequestBodyInit | null) {
    this.sentBody = body;
  }

  abort() {
    this.aborted = true;
    this.onabort?.();
  }

  complete(status: number, payload: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(payload);
    this.onload?.();
  }
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  FakeXmlHttpRequest.instances = [];
});

describe("cliente de archivos por proyecto", () => {
  it("no impone Content-Type JSON cuando el cuerpo es FormData", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const form = new FormData();
    form.append("name", "Plano");
    await api.post<{ ok: boolean }>("/form-test", form);

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.body).toBe(form);
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("carga con XHR, informa progreso y construye la ruta con proyecto explícito", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXmlHttpRequest);
    const progress = vi.fn();
    const promise = uploadProjectDocument({
      projectId: "obra-1",
      categoryId: "categoria-1",
      file: new File(["%PDF-1.7"], "plano.pdf", { type: "application/pdf" }),
      folderId: "carpeta-1",
      title: "Plano estructural",
      note: "Primera versión",
      onProgress: progress,
    });
    const xhr = FakeXmlHttpRequest.instances[0];

    expect(xhr.method).toBe("POST");
    expect(xhr.url).toBe("/api/v1/projects/obra-1/documents/upload");
    expect(xhr.sentBody).toBeInstanceOf(FormData);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 5, total: 10 } as ProgressEvent<EventTarget>);
    xhr.complete(201, { document: {}, revision: {}, is_new_document: true, created_revision: true, storage: {} });

    await promise;
    expect(progress).toHaveBeenCalledWith({ loaded: 5, total: 10, percent: 50 });
  });

  it("propaga el envelope de error del servidor durante la carga", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXmlHttpRequest);
    const promise = uploadProjectDocument({
      projectId: "obra-1",
      categoryId: "categoria-1",
      file: new File(["contenido"], "nota.txt", { type: "text/plain" }),
    });
    FakeXmlHttpRequest.instances[0].complete(409, {
      error: { code: "DOCUMENT_NAME_EXISTS", message: "Ya existe un archivo con ese nombre." },
    });

    await expect(promise).rejects.toMatchObject({
      status: 409,
      code: "DOCUMENT_NAME_EXISTS",
      message: "Ya existe un archivo con ese nombre.",
    });
  });

  it("cancela la carga sin convertirla en un error de negocio", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXmlHttpRequest);
    const controller = new AbortController();
    const promise = uploadProjectDocument({
      projectId: "obra-1",
      categoryId: "categoria-1",
      file: new File(["contenido"], "nota.txt", { type: "text/plain" }),
      signal: controller.signal,
    });
    const xhr = FakeXmlHttpRequest.instances[0];
    controller.abort();

    await expect(promise).resolves.toEqual({ canceled: true });
    expect(xhr.aborted).toBe(true);
  });

  it("descarga el archivo con el nombre de Content-Disposition", async () => {
    const blob = new Blob(["pdf"], { type: "application/pdf" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(blob, {
      status: 200,
      headers: { "Content-Disposition": "attachment; filename*=UTF-8''plano%20final.pdf" },
    })));

    await expect(downloadProjectDocument("obra-1", "documento-1")).resolves.toMatchObject({
      filename: "plano final.pdf",
      blob,
    });
    expect(fetch).toHaveBeenCalledWith("/api/v1/projects/obra-1/documents/documents/documento-1/download", expect.anything());
  });

  it("activa y revoca la descarga local con el nombre recibido", () => {
    const createObjectURL = vi.fn(() => "blob:plano-final");
    const revokeObjectURL = vi.fn();
    let selectedName = "";
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function clickDownload(this: HTMLAnchorElement) {
      selectedName = this.download;
    });
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });

    triggerDocumentDownload({
      blob: new Blob(["pdf"], { type: "application/pdf" }),
      filename: "plano final.pdf",
    }, "archivo.pdf");

    const anchor = document.querySelector("a[download]") as HTMLAnchorElement | null;
    expect(anchor).toBeNull();
    expect(createObjectURL).toHaveBeenCalledOnce();
    expect(click).toHaveBeenCalledOnce();
    expect(selectedName).toBe("plano final.pdf");
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:plano-final");
  });

  it("envía la selección ZIP como JSON y no trata un error JSON como descarga", async () => {
    const failedSelection = () => new Response(JSON.stringify({
      error: { code: "DOCUMENT_SELECTION_EMPTY", message: "Selecciona al menos un archivo." },
    }), { status: 422, headers: { "Content-Type": "application/json" } });
    const fetchMock = vi.fn().mockResolvedValueOnce(failedSelection()).mockResolvedValueOnce(failedSelection());
    vi.stubGlobal("fetch", fetchMock);

    await expect(downloadProjectDocumentSelection("obra-1", {
      document_ids: ["documento-1"], folder_ids: [], include_history: false,
    })).rejects.toMatchObject({ code: "DOCUMENT_SELECTION_EMPTY", status: 422 });
    await expect(downloadAllProjectDocuments("obra-1", true)).rejects.toMatchObject({ code: "DOCUMENT_SELECTION_EMPTY" });

    const [selectionUrl, selectionInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(selectionUrl).toBe("/api/v1/projects/obra-1/documents/download.zip");
    expect(selectionInit.body).toBe(JSON.stringify({ document_ids: ["documento-1"], folder_ids: [], include_history: false }));
    expect(new Headers(selectionInit.headers).get("Content-Type")).toBe("application/json");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/projects/obra-1/documents/download-all.zip?include_history=true");
  });
});
