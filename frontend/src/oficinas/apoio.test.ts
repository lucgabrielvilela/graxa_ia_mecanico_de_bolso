import { describe, expect, it } from "vitest";

import { horarioLegivel, linkDoMapa, rotaNoGoogleMaps, telefoneDiscavel, tipoLegivel } from "./apoio";

describe("apoio das oficinas", () => {
  it("monta os links do mapa e da rota", () => {
    expect(linkDoMapa({ id: "way/42" })).toBe("https://www.openstreetmap.org/way/42");
    expect(rotaNoGoogleMaps({ lat: -8.8906, lon: -36.49309 })).toBe(
      "https://www.google.com/maps/dir/?api=1&destination=-8.890600%2C-36.493090",
    );
  });

  it.each([
    ["+55 (87) 3761-0000", "+558737610000"],
    ["87 99999-0000", "87999990000"],
    ["0800+123+4567", "08001234567"],
    ["123", null],
    [null, null],
    ["", null],
  ])("telefone %s vira %s", (entrada, saida) => {
    expect(telefoneDiscavel(entrada)).toBe(saida);
  });

  it.each([
    ["Mo-Fr 08:00-18:00", "seg–sex 08:00–18:00"],
    ["Mo-Fr 08:00-12:00,14:00-18:00; Sa 08:00-12:00; Su off", "seg–sex 08:00–12:00,14:00–18:00 · sáb 08:00–12:00 · dom fechado"],
    ["24/7", "24 horas"],
    ["PH off", "feriado fechado"],
    [null, null],
    ["", null],
  ])("horário %s vira %s", (entrada, saida) => {
    expect(horarioLegivel(entrada)).toBe(saida);
  });

  it("dá nome ao tipo, com oficina no lugar do que não conhece", () => {
    expect(tipoLegivel("borracharia")).toBe("Borracharia");
    expect(tipoLegivel("oficina")).toBe("Oficina");
    expect(tipoLegivel("lava-jato")).toBe("Oficina");
  });
});
