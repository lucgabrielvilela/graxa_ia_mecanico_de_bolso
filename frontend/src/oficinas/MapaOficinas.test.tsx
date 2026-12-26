import { fireEvent, render } from "@testing-library/react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import type { Oficina } from "../api/tipos";
import { MapaOficinas } from "./MapaOficinas";

function oficina(id: string, nome: string, lat: number): Oficina {
  return { id, nome, tipo: "oficina", lat, lon: -36.49, distancia: "", endereco: null, telefone: null, horario: null };
}

const A = oficina("node/1", "Oficina A", -8.89);
const B = oficina("way/2", "Oficina B", -8.9);

// O jsdom não calcula layout: o Leaflet precisa de um tamanho pra enquadrar os pinos
const TAMANHOS = ["clientWidth", "clientHeight"] as const;

describe("mapa das oficinas (Leaflet de verdade)", () => {
  beforeAll(() => {
    for (const lado of TAMANHOS) {
      Object.defineProperty(HTMLElement.prototype, lado, { configurable: true, get: () => 400 });
    }
  });

  afterAll(() => {
    for (const lado of TAMANHOS) Reflect.deleteProperty(HTMLElement.prototype, lado);
  });

  it("põe um pino numerado por oficina e o seu ponto, e o clique seleciona", () => {
    const onSelecionar = vi.fn();
    const { container } = render(
      <MapaOficinas centro={{ lat: -8.891, lon: -36.49 }} oficinas={[A, B]} selecionada={null} onSelecionar={onSelecionar} />,
    );

    const pinos = [...container.querySelectorAll(".pino")];
    expect(pinos.map((p) => p.textContent)).toEqual(["1", "2"]);
    expect(container.querySelectorAll(".pino-voce")).toHaveLength(1);
    expect(container.querySelector(".leaflet-control-attribution")).toHaveTextContent("OpenStreetMap");

    fireEvent.click(pinos[1]!);
    expect(onSelecionar).toHaveBeenCalledWith("way/2");
  });

  it("a selecionada acende, e trocar a lista refaz os pinos", () => {
    const props = { centro: null, onSelecionar: vi.fn() };
    const { container, rerender, unmount } = render(<MapaOficinas {...props} oficinas={[A, B]} selecionada={null} />);

    rerender(<MapaOficinas {...props} oficinas={[A, B]} selecionada="way/2" />);
    expect([...container.querySelectorAll(".pino")].map((p) => p.classList.contains("pino-ativo"))).toEqual([false, true]);

    // Uma oficina só e sem o seu ponto: o mapa centraliza nela
    rerender(<MapaOficinas {...props} oficinas={[A]} selecionada={null} />);
    expect(container.querySelectorAll(".pino")).toHaveLength(1);
    expect(container.querySelectorAll(".pino-voce")).toHaveLength(0);

    rerender(<MapaOficinas {...props} oficinas={[]} selecionada={null} />);
    expect(container.querySelectorAll(".pino")).toHaveLength(0);
    unmount();
  });
});
