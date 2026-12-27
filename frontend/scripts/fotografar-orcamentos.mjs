// Fotografa os orçamentos fictícios das avaliações (backend/tests/evals/fotos/*.html) em JPEG.
// Usa o Chromium do Playwright, que já está aqui para o e2e: nenhuma dependência nova.
//   node scripts/fotografar-orcamentos.mjs
import { readdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

// Pasta fixa, ao lado deste repositório: o script não aceita caminho de fora
const PASTA = new URL("../../backend/tests/evals/fotos/", import.meta.url);

const paginas = (await readdir(PASTA)).filter((nome) => /^[a-z0-9-]+\.html$/u.test(nome));
const navegador = await chromium.launch();
try {
  const aba = await navegador.newPage({ viewport: { width: 760, height: 600 } });
  for (const nome of paginas) {
    await aba.goto(new URL(nome, PASTA).href);
    const saida = fileURLToPath(new URL(nome.replace(/\.html$/u, ".jpg"), PASTA));
    await aba.screenshot({ path: saida, fullPage: true, type: "jpeg", quality: 85 });
    console.log(saida);
  }
} finally {
  await navegador.close();
}
