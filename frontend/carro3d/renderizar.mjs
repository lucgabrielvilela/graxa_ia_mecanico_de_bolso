/**
 * Renderiza o esportivo do app: o modelo 3D está todo em carro.glsl (sem arquivo de fora)
 * e a placa de vídeo calcula a luz dele dentro do Chromium do Playwright.
 *
 *   node carro3d/renderizar.mjs carro   → src/carro/carro.webp (uns 4 min)
 *   node carro3d/renderizar.mjs rodas   → as tiras das rodas girando (uns 5 min)
 *   node carro3d/renderizar.mjs teste   → rascunho rápido em carro3d/teste.png
 */
import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";
import sharp from "sharp";

const AQUI = import.meta.dirname;
const DESTINO = path.join(AQUI, "../src/carro");
const modo = process.argv[2] ?? "teste";
const [L, A] = [1300, 540];
const CAMERA = { guinada: 24, elevacao: 5, quadro: 5.3, cx: 0.03, cy: 0.36, distancia: 11 };
const QUADROS = 12;

// Curvas da carroceria vistas de lado e de cima, em metros (x: -2,2 traseira, 2,3 frente)
const CURVAS = [
  // capô, ombro e traseira
  [[-2.5, 0.86], [-2.2, 0.935], [-1.9, 0.965], [-1.4, 0.955], [-0.8, 0.915], [0, 0.88], [0.6, 0.865], [1, 0.82], [1.4, 0.728], [1.8, 0.602], [2.1, 0.488], [2.3, 0.395], [2.5, 0.29]],
  // meia largura
  [[-2.5, 0.86], [-2.1, 0.935], [-1.6, 0.985], [-1.2, 0.98], [-0.6, 0.93], [0, 0.9], [0.6, 0.91], [1.1, 0.95], [1.5, 0.955], [1.9, 0.905], [2.2, 0.82], [2.5, 0.7]],
  // teto
  [[-2.5, 0.7], [-1.9, 0.9], [-1.5, 1], [-1, 1.105], [-0.5, 1.178], [-0.05, 1.203], [0.3, 1.175], [0.65, 1.055], [1, 0.895], [1.3, 0.75], [1.7, 0.56], [2.5, 0.2]],
  // base dos vidros
  [[-2.5, 1.1], [-1.2, 1.035], [-0.6, 0.965], [0, 0.93], [0.8, 0.893], [2.5, 0.8]],
];

/** Spline cúbica natural: curva sem quina, senão o reflexo na lataria quebra. */
function spline(pontos) {
  const n = pontos.length;
  const x = pontos.map((p) => p[0]);
  const y = pontos.map((p) => p[1]);
  const m = Array(n).fill(0);
  const u = Array(n).fill(0);
  for (let i = 1; i < n - 1; i++) {
    const s = (x[i] - x[i - 1]) / (x[i + 1] - x[i - 1]);
    const p = s * m[i - 1] + 2;
    m[i] = (s - 1) / p;
    const d = (y[i + 1] - y[i]) / (x[i + 1] - x[i]) - (y[i] - y[i - 1]) / (x[i] - x[i - 1]);
    u[i] = ((6 * d) / (x[i + 1] - x[i - 1]) - s * u[i - 1]) / p;
  }
  for (let i = n - 2; i >= 0; i--) m[i] = m[i] * m[i + 1] + u[i];
  return (v) => {
    let k = 0;
    while (k < n - 2 && v > x[k + 1]) k++;
    const h = x[k + 1] - x[k];
    const a = (x[k + 1] - v) / h;
    const b = (v - x[k]) / h;
    return a * y[k] + b * y[k + 1] + (((a ** 3 - a) * m[k] + (b ** 3 - b) * m[k + 1]) * h * h) / 6;
  };
}

const TEXELS = 2048;
const curvas = CURVAS.map(spline);
const perfil = Array.from({ length: TEXELS }, (_, i) => curvas.map((f) => f(-2.5 + (5 * (i + 0.5)) / TEXELS))).flat();

/** Onde um ponto do carro cai na imagem, em pixels. */
function projetar([x, y, z]) {
  const g = (CAMERA.guinada * Math.PI) / 180;
  const e = (CAMERA.elevacao * Math.PI) / 180;
  const p = [x - CAMERA.cx, y - CAMERA.cy, z];
  const escalar = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const para = [Math.sin(g) * Math.cos(e), Math.sin(e), Math.cos(g) * Math.cos(e)];
  const dx = [Math.cos(g), 0, -Math.sin(g)];
  const dy = [para[1] * dx[2] - para[2] * dx[1], para[2] * dx[0] - para[0] * dx[2], para[0] * dx[1] - para[1] * dx[0]];
  const k = (CAMERA.distancia / (CAMERA.distancia - escalar(p, para))) * (L / CAMERA.quadro);
  return [L / 2 + escalar(p, dx) * k, A / 2 - escalar(p, dy) * k];
}

const FOLGA = 112;
const recorte = (centro) => {
  const [x, y] = projetar(centro).map(Math.round);
  return { x: x - FOLGA, y: y - FOLGA, w: FOLGA * 2, h: FOLGA * 2 };
};
const RODAS = { "roda-tras": recorte([-1.33, 0.355, 0.95]), "roda-frente": recorte([1.34, 0.345, 0.92]) };
const TUDO = { x: 0, y: 0, w: L, h: A };

const navegador = await chromium.launch({
  channel: "chromium",
  args: ["--use-angle=d3d11", "--enable-gpu", "--disable-gpu-watchdog", "--ignore-gpu-blocklist"],
});
const pagina = await navegador.newPage();
pagina.on("console", (m) => console.log(m.text()));

await pagina.evaluate(
  ({ fonte, perfil, TEXELS, L, A, CAMERA }) => {
    const tela = document.createElement("canvas");
    tela.width = L;
    tela.height = A;
    const gl = tela.getContext("webgl2", { antialias: false, powerPreference: "high-performance" });
    for (const e of ["EXT_color_buffer_float", "EXT_float_blend", "OES_texture_float_linear"]) gl.getExtension(e);
    const programa = gl.createProgram();
    const vertice = "#version 300 es\nvoid main(){vec2 v=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(v*2.-1.,0,1);}";
    for (const [tipo, codigo] of [[gl.VERTEX_SHADER, vertice], [gl.FRAGMENT_SHADER, fonte]]) {
      const s = gl.createShader(tipo);
      gl.shaderSource(s, codigo);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(programa, s);
    }
    gl.linkProgram(programa);
    if (!gl.getProgramParameter(programa, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(programa));
    gl.useProgram(programa);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, TEXELS, 1, 0, gl.RGBA, gl.FLOAT, new Float32Array(perfil));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.activeTexture(gl.TEXTURE1);
    const soma = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, soma);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32F, L, A);
    gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer());
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, soma, 0);
    gl.viewport(0, 0, L, A);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.enable(gl.SCISSOR_TEST);
    const u = (nome) => gl.getUniformLocation(programa, nome);
    const rad = Math.PI / 180;
    gl.uniform2f(u("uRes"), L, A);
    gl.uniform4f(u("uCam"), CAMERA.guinada * rad, CAMERA.elevacao * rad, CAMERA.quadro, CAMERA.cx);
    gl.uniform1f(u("uCentroY"), CAMERA.cy);
    gl.uniform1i(u("uPerfil"), 0);

    // Soma as amostras de um retângulo e devolve os pixels prontos, em base64
    globalThis.renderizar = (r, giro, amostras) => {
      const base = A - r.y - r.h;
      gl.uniform1f(u("uGiro"), giro);
      gl.scissor(0, 0, L, A);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      const espera = new Float32Array(4);
      for (let s = 0; s < amostras; s++) {
        gl.uniform1i(u("uSemente"), s + 1);
        for (let y = 0; y < r.h; y += 200)
          for (let x = 0; x < r.w; x += 200) {
            gl.scissor(r.x + x, base + y, Math.min(200, r.w - x), Math.min(200, r.h - y));
            gl.drawArrays(gl.TRIANGLES, 0, 3);
          }
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.FLOAT, espera);
      }
      const luz = new Float32Array(r.w * r.h * 4);
      gl.readPixels(r.x, base, r.w, r.h, gl.RGBA, gl.FLOAT, luz);
      const cor = new Uint8Array(luz.length);
      const filme = (x) => Math.min(1, (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)) ** (1 / 2.2);
      for (let y = 0; y < r.h; y++)
        for (let x = 0; x < r.w; x++) {
          const i = ((r.h - 1 - y) * r.w + x) * 4;
          const j = (y * r.w + x) * 4;
          const alfa = luz[i + 3];
          for (let k = 0; k < 3; k++) cor[j + k] = alfa > 0 ? Math.round(255 * filme(luz[i + k] / alfa)) : 0;
          cor[j + 3] = Math.round((255 * alfa) / amostras);
        }
      let texto = "";
      for (let i = 0; i < cor.length; i += 32768) texto += String.fromCharCode(...cor.subarray(i, i + 32768));
      return btoa(texto);
    };
  },
  { fonte: fs.readFileSync(path.join(AQUI, "carro.glsl"), "utf8"), perfil, TEXELS, L, A, CAMERA },
);

const renderizar = async (r, giro, amostras) =>
  Buffer.from(await pagina.evaluate(([a, b, c]) => globalThis.renderizar(a, b, c), [r, giro, amostras]), "base64");
const GIRO_PARADO = 0.2;

if (modo === "rodas") {
  for (const [nome, r] of Object.entries(RODAS)) {
    // 12 posições de um quinto de volta (a roda tem 5 pares de raios) e a borrada no fim
    const giros = Array.from({ length: QUADROS }, (_, i) => GIRO_PARADO + (i * 2 * Math.PI) / 5 / QUADROS);
    const quadros = [];
    for (const giro of [...giros, -100]) {
      const cru = await renderizar(r, giro, 200);
      // Só a roda, com a beirada sumindo, pra emendar na imagem do carro
      for (let y = 0; y < r.h; y++)
        for (let x = 0; x < r.w; x++) {
          const d = Math.hypot((x + 0.5 - r.w / 2) / 0.93, y + 0.5 - r.h / 2);
          cru[(y * r.w + x) * 4 + 3] *= Math.min(1, Math.max(0, (FOLGA - 8 - d) / 5));
        }
      quadros.push(await sharp(cru, { raw: { width: r.w, height: r.h, channels: 4 } }).png().toBuffer());
    }
    await sharp({ create: { width: r.w * quadros.length, height: r.h, channels: 4, background: "#0000" } })
      .composite(quadros.map((input, i) => ({ input, left: i * r.w, top: 0 })))
      .webp({ quality: 84, alphaQuality: 90 })
      .toFile(path.join(DESTINO, `${nome}.webp`));
    const pct = (v, t) => `${((100 * v) / t).toFixed(3)}%`;
    console.log(nome, { left: pct(r.x, L), top: pct(r.y, A), width: pct(r.w, L), height: pct(r.h, A) });
  }
} else {
  const imagem = sharp(await renderizar(TUDO, GIRO_PARADO, modo === "carro" ? 320 : 12), { raw: { width: L, height: A, channels: 4 } });
  if (modo === "carro") await imagem.webp({ quality: 88, alphaQuality: 90 }).toFile(path.join(DESTINO, "carro.webp"));
  else await imagem.flatten({ background: "#101113" }).png().toFile(path.join(AQUI, "teste.png"));
}
await navegador.close();
