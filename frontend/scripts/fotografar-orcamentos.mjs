// Fotografa os orçamentos fictícios das avaliações (backend/tests/evals/fotos/*.html) em JPEG.
// Usa o Chromium do Playwright, que já está aqui para o e2e: nenhuma dependência nova.
//   node scripts/fotografar-orcamentos.mjs ../backend/tests/evals/fotos
import { readdir } from "node:fs/promises";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { chromium } from "@playwright/test";

const pasta = resolve(process.argv[2] ?? "../backend/tests/evals/fotos");
const paginas = (await readdir(pasta)).filter((nome) => nome.endsWith(".html"));
const navegador = await chromium.launch();
try {
  const aba = await navegador.newPage({ viewport: { width: 760, height: 600 } });
  for (const nome of paginas) {
    await aba.goto(pathToFileURL(join(pasta, nome)).href);
    const saida = join(pasta, nome.replace(/\.html$/u, ".jpg"));
    await aba.screenshot({ path: saida, fullPage: true, type: "jpeg", quality: 85 });
    console.log(saida);
  }
} finally {
  await navegador.close();
}
