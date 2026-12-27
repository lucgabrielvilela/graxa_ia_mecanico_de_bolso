import { afterEach, describe, expect, it, vi } from "vitest";

import { LADO_MAXIMO, medidas, reduzirFoto } from "./reduzir";

describe("reduzir a foto", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("mantém a proporção e não aumenta foto pequena", () => {
    expect(medidas(4000, 3000)).toEqual({ largura: LADO_MAXIMO, altura: 1200 });
    expect(medidas(3000, 4000)).toEqual({ largura: 1200, altura: LADO_MAXIMO });
    expect(medidas(800, 600)).toEqual({ largura: 800, altura: 600 });
  });

  /** O jsdom não desenha: o canvas de verdade fica, só o desenho e a gravação são falsos. */
  function canvasFalso(blob: Blob | null, contexto: unknown = { drawImage: vi.fn() }) {
    const tela: { width?: number; height?: number } = {};
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
      tela.width = this.width;
      tela.height = this.height;
      return contexto as CanvasRenderingContext2D;
    });
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((pronto, tipo, qualidade) => {
      expect([tipo, qualidade]).toEqual(["image/jpeg", 0.85]);
      pronto(blob);
    });
    return tela;
  }

  it("regrava em JPEG no tamanho novo", async () => {
    const fechar = vi.fn();
    vi.stubGlobal("createImageBitmap", vi.fn(() => Promise.resolve({ width: 3200, height: 2400, close: fechar })));
    const jpeg = new Blob(["j"], { type: "image/jpeg" });
    const tela = canvasFalso(jpeg);

    const reduzida = await reduzirFoto(new Blob(["foto"]));

    expect(reduzida).toBe(jpeg);
    expect([tela.width, tela.height]).toEqual([1600, 1200]);
    expect(fechar).toHaveBeenCalledOnce();
  });

  it("falha sem canvas ou sem blob", async () => {
    vi.stubGlobal("createImageBitmap", vi.fn(() => Promise.resolve({ width: 10, height: 10, close: vi.fn() })));
    canvasFalso(null);
    await expect(reduzirFoto(new Blob(["foto"]))).rejects.toThrow("Não deu pra gravar a foto");

    vi.restoreAllMocks();
    canvasFalso(null, null);
    await expect(reduzirFoto(new Blob(["foto"]))).rejects.toThrow("Sem canvas");
  });
});
