import { expect, type Page, type Route, test } from "@playwright/test";

/** A API do Graxa.ia de mentira: o teste é da tela, não do agente. */

const sse = (eventos: { tipo: string; dados: unknown }[]) =>
  eventos.map((e) => `event: ${e.tipo}\ndata: ${JSON.stringify({ dados: e.dados })}\n\n`).join("");

const RESPOSTA = {
  texto:
    "Esse **toc-toc** em buraco costuma ser a suspensão.\n\n1. **Bieletas** gastas\n2. **Pivô** com folga\n3. **Amortecedor** cansado\n\nDá pra rodar até a oficina devagar, desviando dos buracos. Leve a um mecânico de confiança pra olhar no elevador.",
  tipo: "diagnostico",
  origem: "agente",
  nivel_risco: "rode_com_cuidado",
  alerta: null,
};

async function apiFalsa(page: Page) {
  let mensagens = 0;
  const json = (route: Route, corpo: unknown, status = 200) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(corpo) });

  await page.route("**/api/sessao", (route) => json(route, { token: "tk-de-teste-1234567890-abcdefghij", usuario_id: "u" }, 201));
  await page.route("**/api/conversas", (route) =>
    route.request().method() === "POST"
      ? json(route, { id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }, 201)
      : json(route, mensagens === 0 ? [] : [
          { id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", titulo: "Gol 2015 batendo na roda", criada_em: new Date().toISOString(), atualizada_em: new Date().toISOString() },
        ]),
  );
  await page.route("**/api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens", async (route) => {
    mensagens += 1;
    const corpo =
      mensagens === 1
        ? sse([
            { tipo: "etapa", dados: { etapa: "pensando" } },
            { tipo: "etapa", dados: { etapa: "diagnosticando" } },
            {
              tipo: "pergunta",
              dados: {
                tipo: "pergunta",
                pergunta: "Esse barulho é um toc seco quando pega buraco ou lombada?",
                opcoes: ["Sim, seco e forte", "Parece mais um rangido", "Só sinto balançar"],
              },
            },
          ])
        : sse([
            { tipo: "etapa", dados: { etapa: "diagnosticando" } },
            { tipo: "resposta", dados: RESPOSTA },
          ]);
    await route.fulfill({ status: 200, contentType: "text/event-stream", body: corpo });
  });
}

test("conversa com pergunta e resposta com o nível de risco", async ({ page }, info) => {
  await apiFalsa(page);
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "O que o carro precisa hoje?" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("0-menu.png") });
  await page.getByRole("button", { name: "Falar com o expert" }).click();

  // A viagem do carro leva uns 2 s, e até 4 s num computador ocupado
  await expect(page.getByRole("heading", { name: "O que o carro tá fazendo?" })).toBeVisible({ timeout: 15_000 });
  await page.screenshot({ path: info.outputPath("1-inicio.png") });

  await page.getByLabel("Mensagem").fill("Meu gol 2015 bate seco na roda da frente quando passo em buraco");
  await page.getByLabel("Mensagem").press("Enter");

  await expect(page.getByText("Esse barulho é um toc seco")).toBeVisible();
  await page.screenshot({ path: info.outputPath("2-pergunta.png") });

  await page.getByRole("button", { name: "Sim, seco e forte" }).click();

  const resposta = page.getByRole("article");
  await expect(resposta.getByText("Rode com cuidado")).toBeVisible();
  await expect(resposta.locator("strong", { hasText: "Bieletas" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("3-resposta.png") });
});

test("o carro sai do menu e estaciona no meio do chat", async ({ page }) => {
  await apiFalsa(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Falar com o expert" }).click();
  await expect(page.locator(".viagem")).toBeVisible();

  await expect(page.locator(".viagem")).toHaveCount(0, { timeout: 15_000 });
  await expect(page.locator(".inicio .cena")).toBeVisible();
  const fora = await page.evaluate(() => {
    const meio = (seletor: string) => {
      const r = document.querySelector(seletor)?.getBoundingClientRect();
      return r ? r.x + r.width / 2 : NaN;
    };
    return Math.abs(meio(".inicio .cena") - meio(".inicio h1"));
  });
  expect(fora).toBeLessThan(1);
});

test("na primeira mensagem o carro aparece estacionado em cima da barra", async ({ page }) => {
  await apiFalsa(page);
  await page.goto("/?tela=mecanico");
  await page.getByLabel("Mensagem").fill("bate seco na roda");
  await page.getByLabel("Mensagem").press("Enter");

  await expect(page.locator(".vaga")).toBeVisible();
  const { roda, barra, carro, texto } = await page.evaluate(() => {
    const r = (seletor: string) => document.querySelector(seletor)?.getBoundingClientRect() ?? new DOMRect();
    return { roda: r(".vaga .roda-frente").bottom, barra: r(".composer-caixa").top, carro: r(".vaga").left, texto: r("#mensagem").left };
  });
  expect(Math.abs(roda - barra)).toBeLessThan(4);
  expect(Math.abs(carro - texto)).toBeLessThan(12);
});

test("o app instala como PWA", async ({ page }) => {
  await page.goto("/");

  const manifesto = await page.locator('link[rel="manifest"]').getAttribute("href");
  expect(manifesto).toBeTruthy();
  const resposta = await page.request.get(manifesto ?? "");
  const dados = (await resposta.json()) as { short_name: string; icons: unknown[] };
  expect(dados.short_name).toBe("Graxa.ia");
  expect(dados.icons.length).toBeGreaterThanOrEqual(3);
});

test("mensagem gigante rola dentro do chat e não esconde o resto da tela", async ({ page }) => {
  await apiFalsa(page);
  // Janela baixa: a mensagem (até 1000 caracteres) passa da altura do chat em qualquer tela
  await page.setViewportSize({ width: page.viewportSize()?.width ?? 1280, height: 480 });
  await page.goto("/?tela=mecanico");
  const gigante = "o carro faz um barulho estranho quando ligo de manhã ".repeat(13) + "a".repeat(300);

  await page.getByLabel("Mensagem").fill(gigante);
  await page.getByLabel("Mensagem").press("Enter");
  await expect(page.getByText("Esse barulho é um toc seco")).toBeVisible();

  const tela = await page.evaluate(() => {
    const chat = document.querySelector(".mensagens");
    return {
      paginaCabe: document.documentElement.scrollHeight <= innerHeight + 1,
      semRolagemDeLado: document.documentElement.scrollWidth <= innerWidth,
      chatRola: chat ? chat.scrollHeight > chat.clientHeight : false,
    };
  });
  expect(tela).toEqual({ paginaCabe: true, semRolagemDeLado: true, chatRola: true });
  await expect(page.getByLabel("Mensagem")).toBeInViewport();
});
