import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErroApi, FORA_DO_AR } from "../api/cliente";
import type { Oficina, Onde, ResultadoOficinas } from "../api/tipos";
import TelaOficinas, { localizarDeVerdade, SEM_LOCALIZACAO, SEM_PERMISSAO } from "./TelaOficinas";

// O mapa de verdade (Leaflet) tem teste próprio; aqui ele vira um botão por pino
vi.mock("./MapaOficinas", () => ({
  MapaOficinas: ({
    oficinas,
    selecionada,
    centro,
    onSelecionar,
  }: {
    oficinas: Oficina[];
    selecionada: string | null;
    centro: unknown;
    onSelecionar: (id: string) => void;
  }) => (
    <div data-testid="mapa" data-centro={JSON.stringify(centro)} data-selecionada={selecionada ?? ""}>
      {oficinas.map((o) => (
        <button
          key={o.id}
          type="button"
          onClick={() => {
            onSelecionar(o.id);
          }}
        >
          pino {o.nome}
        </button>
      ))}
    </div>
  ),
}));

const ZE: Oficina = {
  id: "node/1",
  nome: "Oficina do Zé",
  tipo: "oficina",
  lat: -8.89,
  lon: -36.49,
  distancia: "650 m",
  endereco: "Rua A 10",
  telefone: "(87) 3761-0000",
  horario: "Mo-Fr 08:00-18:00",
};
const BORRACHARIA: Oficina = {
  id: "way/2",
  nome: "Borracharia Boa",
  tipo: "borracharia",
  lat: -8.9,
  lon: -36.5,
  distancia: "1,2 km",
  endereco: null,
  telefone: null,
  horario: null,
};

function resultado(oficinas: Oficina[], lugar: string | null = "Boa Vista, Garanhuns"): ResultadoOficinas {
  return { lugar, raio_m: 5000, oficinas };
}

function abrir(oficinas: (onde: Onde) => Promise<ResultadoOficinas>, localizar = vi.fn()) {
  const onVoltar = vi.fn();
  const onExpert = vi.fn();
  const cliente = { oficinas: vi.fn(oficinas) };
  render(<TelaOficinas cliente={cliente} onVoltar={onVoltar} onExpert={onExpert} localizar={localizar} />);
  return { usuario: userEvent.setup(), cliente, onVoltar, onExpert, localizar };
}

describe("tela de oficinas", () => {
  it("começa explicando, e os botões levam ao menu e ao expert", async () => {
    const { usuario, onVoltar, onExpert } = abrir(() => Promise.resolve(resultado([])));

    expect(screen.getByRole("heading", { name: "Oficinas perto" })).toBeInTheDocument();
    expect(screen.getByText(/não fica guardada/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Fala com o expert" }));
    await usuario.click(screen.getByRole("button", { name: "Voltar ao menu" }));

    expect(onExpert).toHaveBeenCalledOnce();
    expect(onVoltar).toHaveBeenCalledOnce();
  });

  it("pela localização: lista as oficinas com ligar, rota e mapa", async () => {
    const ponto = { lat: -8.8906, lon: -36.4931 };
    const { usuario, cliente } = abrir(() => Promise.resolve(resultado([ZE, BORRACHARIA])), vi.fn(() => Promise.resolve(ponto)));

    await usuario.click(screen.getByRole("button", { name: "Usar minha localização" }));

    expect(await screen.findByText("2 oficinas a até 5 km de Boa Vista, Garanhuns")).toBeInTheDocument();
    expect(cliente.oficinas).toHaveBeenCalledWith(ponto);
    expect(screen.getByTestId("mapa")).toHaveAttribute("data-centro", JSON.stringify(ponto));
    const [ze, borracharia] = within(screen.getByRole("list", { name: /da mais perto/ })).getAllByRole("listitem");
    expect(within(ze!).getByText("Oficina · 650 m")).toBeInTheDocument();
    expect(within(ze!).getByText("Rua A 10")).toBeInTheDocument();
    expect(within(ze!).getByText("Horário: seg–sex 08:00–18:00")).toBeInTheDocument();
    expect(within(ze!).getByRole("link", { name: "Ligar" })).toHaveAttribute("href", "tel:8737610000");
    expect(within(ze!).getByRole("link", { name: "Rota no Google Maps" })).toHaveAttribute(
      "href",
      "https://www.google.com/maps/dir/?api=1&destination=-8.890000%2C-36.490000",
    );
    expect(within(ze!).getByRole("link", { name: "Ver no OpenStreetMap" })).toHaveAttribute(
      "href",
      "https://www.openstreetmap.org/node/1",
    );
    expect(within(borracharia!).getByText("Borracharia · 1,2 km")).toBeInTheDocument();
    expect(within(borracharia!).queryByRole("link", { name: "Ligar" })).not.toBeInTheDocument();
  });

  it("pino e número da lista selecionam a mesma oficina", async () => {
    const { usuario } = abrir(() => Promise.resolve(resultado([ZE, BORRACHARIA])));
    await usuario.type(screen.getByLabelText("Cidade ou bairro"), "Garanhuns");
    await usuario.click(screen.getByRole("button", { name: "Buscar" }));

    await usuario.click(await screen.findByRole("button", { name: "pino Borracharia Boa" }));
    expect(screen.getByRole("button", { name: "Mostrar Borracharia Boa no mapa" })).toHaveAttribute("aria-pressed", "true");

    await usuario.click(screen.getByRole("button", { name: "Mostrar Oficina do Zé no mapa" }));
    expect(screen.getByTestId("mapa")).toHaveAttribute("data-selecionada", "node/1");
    expect(screen.getByRole("button", { name: "Mostrar Borracharia Boa no mapa" })).toHaveAttribute("aria-pressed", "false");
  });

  it("pelo lugar digitado, sem pino de você no mapa", async () => {
    const { usuario, cliente } = abrir(() => Promise.resolve(resultado([ZE], null)));
    const buscar = screen.getByRole("button", { name: "Buscar" });

    await usuario.type(screen.getByLabelText("Cidade ou bairro"), "G");
    expect(buscar).toBeDisabled();
    await usuario.type(screen.getByLabelText("Cidade ou bairro"), "aranhuns {Enter}");

    expect(await screen.findByText("1 oficina a até 5 km daí")).toBeInTheDocument();
    expect(cliente.oficinas).toHaveBeenCalledExactlyOnceWith({ lugar: "Garanhuns" });
    expect(screen.getByTestId("mapa")).toHaveAttribute("data-centro", "null");
  });

  it("texto curto demais não busca nem com Enter", async () => {
    const { usuario, cliente } = abrir(() => Promise.resolve(resultado([])));

    await usuario.type(screen.getByLabelText("Cidade ou bairro"), " x {Enter}");

    expect(cliente.oficinas).not.toHaveBeenCalled();
  });

  it("sem oficina no mapa, diz isso e sugere a cidade vizinha", async () => {
    const { usuario } = abrir(() => Promise.resolve({ lugar: "Xique-Xique", raio_m: 20000, oficinas: [] }));

    await usuario.type(screen.getByLabelText("Cidade ou bairro"), "Xique-Xique{Enter}");

    expect(
      await screen.findByText("O mapa não tem oficina cadastrada a até 20 km de Xique-Xique. Tenta uma cidade vizinha."),
    ).toBeInTheDocument();
  });

  it.each([
    [new ErroApi(404, "Não achei esse lugar no mapa."), "Não achei esse lugar no mapa."],
    [new Error(SEM_PERMISSAO), SEM_PERMISSAO],
    [new TypeError("Failed to fetch"), FORA_DO_AR],
  ])("erro %s vira aviso", async (erro, aviso) => {
    const { usuario } = abrir(
      () => Promise.reject(erro),
      vi.fn(() => Promise.resolve({ lat: 0, lon: 0 })),
    );

    await usuario.click(screen.getByRole("button", { name: "Usar minha localização" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(aviso);
  });

  it("enquanto busca avisa, e resposta atrasada de busca velha é ignorada", async () => {
    let soltarPrimeira!: (r: ResultadoOficinas) => void;
    const respostas = [
      new Promise<ResultadoOficinas>((resolve) => {
        soltarPrimeira = resolve;
      }),
      Promise.resolve(resultado([BORRACHARIA], "Recife")),
    ];
    const { usuario } = abrir(() => respostas.shift()!);
    const campo = screen.getByLabelText("Cidade ou bairro");

    await usuario.type(campo, "Garanhuns{Enter}");
    expect(screen.getByRole("status")).toHaveTextContent("Procurando oficinas no mapa");

    // A pessoa trocou de ideia no meio da busca lenta
    await usuario.clear(campo);
    await usuario.type(campo, "Recife{Enter}");
    expect(await screen.findByText("1 oficina a até 5 km de Recife")).toBeInTheDocument();
    soltarPrimeira(resultado([ZE], "Garanhuns"));
    await Promise.resolve();

    expect(screen.getByText("1 oficina a até 5 km de Recife")).toBeInTheDocument();
    expect(screen.queryByText("Oficina do Zé")).not.toBeInTheDocument();
  });

  it("erro de busca velha também é ignorado", async () => {
    let falharPrimeira!: (e: Error) => void;
    const respostas = [
      new Promise<ResultadoOficinas>((_, reject) => {
        falharPrimeira = reject;
      }),
      Promise.resolve(resultado([ZE])),
    ];
    const { usuario } = abrir(() => respostas.shift()!);
    const campo = screen.getByLabelText("Cidade ou bairro");

    await usuario.type(campo, "aa{Enter}");
    await usuario.type(campo, "bb{Enter}");
    expect(await screen.findByText(/1 oficina/)).toBeInTheDocument();
    falharPrimeira(new Error("velha"));
    await Promise.resolve();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("localização do navegador", () => {
  const original = Object.getOwnPropertyDescriptor(globalThis.navigator, "geolocation");

  afterEach(() => {
    if (original) Object.defineProperty(globalThis.navigator, "geolocation", original);
    else Reflect.deleteProperty(globalThis.navigator, "geolocation");
  });

  function comGeolocalizacao(getCurrentPosition: Geolocation["getCurrentPosition"]) {
    Object.defineProperty(globalThis.navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition },
    });
  }

  it("devolve o ponto, sem pedir precisão de GPS", async () => {
    const pedir = vi.fn<Geolocation["getCurrentPosition"]>((ok) => {
      ok({ coords: { latitude: -8.9, longitude: -36.5 } } as GeolocationPosition);
    });
    comGeolocalizacao(pedir);

    await expect(localizarDeVerdade()).resolves.toEqual({ lat: -8.9, lon: -36.5 });
    expect(pedir.mock.calls[0]![2]).toMatchObject({ enableHighAccuracy: false });
  });

  it.each([
    [1, SEM_PERMISSAO],
    [3, SEM_LOCALIZACAO],
  ])("erro %i do navegador vira aviso", async (code, aviso) => {
    comGeolocalizacao((_, falha) => {
      falha?.({ code, PERMISSION_DENIED: 1 } as GeolocationPositionError);
    });

    await expect(localizarDeVerdade()).rejects.toThrow(aviso);
  });

  it("navegador sem localização", async () => {
    Reflect.deleteProperty(globalThis.navigator, "geolocation");

    await expect(localizarDeVerdade()).rejects.toThrow(SEM_LOCALIZACAO);
  });
});
