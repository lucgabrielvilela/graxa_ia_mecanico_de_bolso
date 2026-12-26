#version 300 es
precision highp float;
precision highp int;
uniform vec2 uRes;
uniform vec4 uCam;      // guinada, elevacao, largura do quadro (m), centro x
uniform float uCentroY;
uniform int uSemente;
uniform float uGiro;    // angulo das rodas; < -90 = borrado de velocidade
uniform sampler2D uPerfil;
out vec4 saida;

const float PI = 3.14159265;
uint estado;
float rnd() {
  estado = estado * 747796405u + 2891336453u;
  uint w = ((estado >> ((estado >> 28u) + 4u)) ^ estado) * 277803737u;
  return float((w >> 22u) ^ w) / 4294967295.0;
}
float smin(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
float smax(float a, float b, float k) { return -smin(-a, -b, k); }
float caixa(vec3 p, vec3 b, float r) { vec3 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r; }
float caixa2(vec2 p, vec2 b, float r) { vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }
float gau(float x, float c, float s) { float d = (x - c) / s; return exp(-d * d); }
mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
vec4 perfil(float x) { return texture(uPerfil, vec2((x + 2.5) / 5.0, 0.5)); }

const vec2 EIXO_D = vec2(1.34, 0.345);
const vec2 EIXO_T = vec2(-1.33, 0.355);

// 1 pintura, 2 vidro, 3 plastico preto, 4 pneu, 5 aro, 6 disco, 7 pinca, 8 led, 9 lanterna, 10 lente
float gGiro;

float entradaLado(vec3 p) {
  vec3 q = p - vec3(-0.70, 0.60, 0.97);
  q.xy = rot(0.42) * q.xy;
  return caixa(q, vec3(0.085, 0.17, 0.16), 0.04);
}
float entradaFrente(vec3 p) {
  vec3 q = p - vec3(2.10, 0.275, 0.63);
  q.xz = rot(-0.5) * q.xz;
  q.yz = rot(0.25) * q.yz;
  float a = caixa(q, vec3(0.2, 0.085, 0.16), 0.03);
  float b = caixa(p - vec3(2.28, 0.235, 0.0), vec3(0.2, 0.055, 0.36), 0.03);
  return min(a, b);
}

float lataria(vec3 p) {
  float x = p.x, y = p.y, z = p.z;
  vec4 t = perfil(x);
  float lado = smoothstep(0.30, 0.80, z);
  float topo = t.r + lado * (0.075 * gau(x, 1.30, 0.40) + 0.055 * gau(x, -1.32, 0.52))
             - 0.018 * gau(z, 0.36, 0.14) * smoothstep(0.7, 1.3, x);
  float rd = length(p.xy - EIXO_D), rt = length(p.xy - EIXO_T);
  float baixo = clamp((0.40 - y) / 0.30, 0.0, 1.0);
  float cima = clamp((y - 0.60) / 0.42, 0.0, 1.0);
  float w = t.g - 0.10 * baixo * baixo - 0.20 * cima * cima;
  // porta concava e vinco do ombro
  w -= 0.055 * gau(x, -0.05, 0.62) * gau(y, 0.43 + 0.06 * x, 0.12);
  float vinco = y - (0.705 - 0.045 * x);
  w += 0.012 * exp(-abs(vinco) * 14.0) * smoothstep(1.5, 0.9, x) * smoothstep(-2.1, -1.4, x);
  // labio dos para-lamas
  w += 0.020 * gau(rd, 0.42, 0.05) + 0.024 * gau(rt, 0.43, 0.055);
  float frente = 2.27 - 0.40 * pow(clamp(z / 0.95, 0.0, 1.2), 3.0) - 0.10 * clamp((0.34 - y) / 0.2, 0.0, 1.0);
  float tras = -2.20 + 0.16 * pow(clamp(z / 0.95, 0.0, 1.2), 4.0) + 0.24 * clamp((0.62 - y) / 0.45, 0.0, 1.0);
  float d = smax(y - topo, z - w, 0.13);
  d = smax(d, x - frente, 0.065);
  d = smax(d, tras - x, 0.035);
  d = smax(d, 0.14 - y, 0.03);
  return d;
}

float cabine(vec3 p) {
  float z = p.z, y = p.y;
  float xf = p.x + 0.26 * z * z * smoothstep(-0.2, 0.7, p.x);
  float teto = perfil(xf).b - 0.05 * z * z;
  float w = 0.80 - 0.62 * max(y - 0.86, 0.0) - 0.20 * smoothstep(-0.5, -1.9, p.x) - 0.10 * smoothstep(0.3, 1.2, p.x);
  float d = smax((y - teto) * 0.85, z - w, 0.10);
  return max(d, 0.6 - y);
}

vec2 roda(vec3 p, vec2 e, float zf, float raio) {
  vec3 q = vec3(p.xy - e, p.z - zf);
  float r = length(q.xy);
  float envoltorio = max(r - raio - 0.03, abs(q.z + 0.12) - 0.2);
  if (envoltorio > 0.12) return vec2(envoltorio, 4.0);
  // pneu
  float aro = raio - 0.088;
  float dp = caixa2(vec2(r - (raio + aro) * 0.5, q.z + 0.13), vec2((raio - aro) * 0.5, 0.13), 0.034);
  dp += 0.0025 * smoothstep(0.004, 0.0, abs(abs(r - raio + 0.045) - 0.013));
  vec2 res = vec2(dp, 4.0);
  // aro
  float labio = caixa2(vec2(r - aro + 0.004, q.z + 0.125), vec2(0.010, 0.128), 0.005);
  float ang = atan(q.y, q.x) + gGiro;
  float setor = 2.0 * PI / 5.0;
  float a = mod(ang + setor * 0.5, setor) - setor * 0.5;
  vec2 s = r * vec2(cos(a), sin(a));
  float af = abs(s.y) - (0.014 + 0.20 * max(s.x - 0.03, 0.0));
  float prof = -0.012 - 0.060 * smoothstep(aro, 0.05, r);
  float larg = mix(0.0165, 0.0115, smoothstep(0.05, aro, r));
  float raioS = caixa2(vec2(af, q.z - prof + 0.016 ), vec2(larg, 0.017), 0.005);
  raioS = max(raioS, max(r - aro, 0.03 - s.x));
  float cubo = caixa2(vec2(r, q.z - prof + 0.012), vec2(0.046, 0.020), 0.008);
  float porca = caixa2(vec2(r, q.z - prof - 0.008), vec2(0.018, 0.012), 0.005);
  float da = min(labio, min(smin(raioS, cubo, 0.012), porca));
  if (da < res.x) res = vec2(da, 5.0);
  float disco = caixa2(vec2(r, q.z + 0.150), vec2(aro - 0.040, 0.008), 0.003);
  if (disco < res.x) res = vec2(disco, 6.0);
  float ap = atan(q.y, -q.x * sign(e.x));
  float pin = max(caixa2(vec2(r - aro + 0.068, q.z + 0.135), vec2(0.036, 0.034), 0.008), abs(ap - 0.35) * r - 0.075);
  if (pin < res.x) res = vec2(pin, 7.0);
  float fundo = caixa2(vec2(r, q.z + 0.24), vec2(aro, 0.01), 0.0);
  if (fundo < res.x) res = vec2(fundo, 3.0);
  return res;
}

vec2 mapa(vec3 p) {
  p.z = abs(p.z);
  float dl = lataria(p);
  float rd = length(p.xy - EIXO_D), rt = length(p.xy - EIXO_T);
  dl = smax(dl, -max(rd - 0.392, 0.55 - p.z), 0.018);
  dl = smax(dl, -max(rt - 0.402, 0.55 - p.z), 0.018);
  dl = smax(dl, -entradaLado(p), 0.022);
  dl = smax(dl, -entradaFrente(p), 0.02);
  float dc = cabine(p);
  float d = smin(dl, dc, 0.035);
  vec2 res = vec2(d * 0.72, 1.0);
  // caixa de roda e miolo escuros
  float miolo = max(caixa(p - vec3(0.0, 0.36, 0.0), vec3(1.80, 0.15, 0.56), 0.05), -0.0);
  if (miolo < res.x) res = vec2(miolo, 3.0);
  // splitter, saia, difusor
  float zs = p.z;
  float fr = 2.33 - 0.42 * pow(clamp(zs / 0.95, 0.0, 1.2), 3.0);
  float sp = max(max(p.x - fr, 1.70 - p.x), max(abs(p.y - 0.118) - 0.012, zs - 0.93));
  float sa = caixa(p - vec3(0.0, 0.135, 0.80), vec3(0.94, 0.022, 0.125 + 0.02 * smoothstep(0.6, -0.8, p.x)), 0.008);
  float di = caixa(p - vec3(-1.95, 0.20, 0.0), vec3(0.17, 0.07, 0.72), 0.02);
  float preto = min(sp * 0.8, min(sa, di));
  // aerofolio curto
  float ae = caixa(p - vec3(-2.10, 0.962 - 0.05 * p.z * p.z, 0.0), vec3(0.085, 0.011, 0.76), 0.008);
  preto = min(preto, ae);
  if (preto < res.x) res = vec2(preto, 3.0);
  // retrovisor
  vec3 m = p - vec3(0.60, 0.965, 0.98);
  m.xz = rot(0.18) * m.xz;
  m.y -= 0.25 * m.z * 0.2; float re = caixa(m, vec3(0.050 + 0.02 * m.z, 0.042, 0.100), 0.034);
  float ha = caixa(p - vec3(0.62, 0.925, 0.86), vec3(0.028, 0.008, 0.10), 0.006);
  if (re < res.x) res = vec2(re, 1.5);
  if (ha < res.x) res = vec2(ha, 3.0);
  vec2 r1 = roda(p, EIXO_D, 0.945, 0.345);
  if (r1.x < res.x) res = r1;
  vec2 r2 = roda(p, EIXO_T, 0.975, 0.355);
  if (r2.x < res.x) res = r2;
  return res;
}

vec3 normal(vec3 p, float e) {
  vec2 k = vec2(1.0, -1.0);
  return normalize(k.xyy * mapa(p + k.xyy * e).x + k.yyx * mapa(p + k.yyx * e).x + k.yxy * mapa(p + k.yxy * e).x + k.xxx * mapa(p + k.xxx * e).x);
}

bool limites(vec3 ro, vec3 rd, out float a, out float b) {
  vec3 mn = vec3(-2.32, 0.0, -1.12), mx = vec3(2.42, 1.27, 1.12);
  vec3 i = 1.0 / rd, t0 = (mn - ro) * i, t1 = (mx - ro) * i;
  vec3 lo = min(t0, t1), hi = max(t0, t1);
  a = max(max(lo.x, lo.y), max(lo.z, 0.0)); b = min(hi.x, min(hi.y, hi.z));
  return b > a;
}
bool marchar(vec3 ro, vec3 rd, int n, out float t, out float id) {
  float a, b;
  if (!limites(ro, rd, a, b)) return false;
  t = a;
  for (int i = 0; i < n; i++) {
    vec2 m = mapa(ro + rd * t);
    if (m.x < 0.0006) { id = m.y; return true; }
    t += m.x * 0.85;
    if (t > b) return false;
  }
  id = 3.0;
  return false;
}

// estudio: teto de luz comprido, faixa lateral, luz de frente e contraluz
float painel(vec2 p, vec2 c, vec2 h, float s) {
  vec2 q = smoothstep(h + s, h - s, abs(p - c));
  return q.x * q.y;
}
vec3 estudio(vec3 ro, vec3 rd) {
  vec3 c = mix(vec3(0.030, 0.032, 0.036), vec3(0.085, 0.090, 0.10), smoothstep(-0.05, 0.9, rd.y));
  if (rd.y < 0.0) {
    c = vec3(0.022, 0.022, 0.024) * (1.0 + 1.5 * exp(rd.y * 8.0));
    return c;
  }
  if (rd.y > 0.01) {
    vec3 h = ro + rd * ((3.6 - ro.y) / rd.y);
    c += vec3(1.0, 0.985, 0.96) * 4.6 * painel(h.xz, vec2(-0.1, 0.5), vec2(3.6, 0.75), 0.25);
    c += vec3(0.85, 0.92, 1.0) * 5.5 * painel(h.xz, vec2(-0.4, -2.9), vec2(4.2, 0.5), 0.3);
  }
  if (rd.z > 0.01) {
    vec3 h = ro + rd * ((6.0 - ro.z) / rd.z);
    c += vec3(0.95, 0.97, 1.0) * 1.25 * painel(h.xy, vec2(-0.6, 2.7), vec2(6.0, 0.75), 0.5);
    c += vec3(1.0, 0.96, 0.9) * 0.22 * painel(h.xy, vec2(0.0, 0.9), vec2(8.0, 0.5), 0.6);
  }
  if (rd.x > 0.01) {
    vec3 h = ro + rd * ((7.0 - ro.x) / rd.x);
    c += vec3(1.0, 0.97, 0.92) * 1.5 * painel(h.zy, vec2(1.2, 2.4), vec2(2.2, 0.8), 0.5);
  }
  return c;
}

vec3 esfera() { float z = 2.0 * rnd() - 1.0, a = 2.0 * PI * rnd(); float r = sqrt(max(0.0, 1.0 - z * z)); return vec3(r * cos(a), r * sin(a), z); }

// distancia ate um segmento medida em cima da superficie
float seg(vec3 p, vec3 n, vec3 a, vec3 b, out float u) {
  vec3 ab = b - a; u = clamp(dot(p - a, ab) / dot(ab, ab), 0.0, 1.0);
  vec3 v = p - (a + ab * u); if (dot(v, v) > 0.03) return 1.0; v -= n * dot(v, n); return length(v);
}

float vidroLateral(vec3 p) {
  // > 0 dentro do vidro
  float teto = perfil(p.x).b - 0.062;
  float base = perfil(p.x).a;
  float a = p.y - base, b = teto - p.y;
  float c = (0.86 - p.x) - (p.y - 0.88) * 1.9;
  float d = (p.x + 1.02) + (p.y - 1.0) * 0.4;
  return smin(smin(a, b, 0.03), smin(c, d, 0.03), 0.03);
}

float material(vec3 pp, vec3 n, float id, out float junta) {
  junta = 0.0;
  if (id > 1.4 || id < 0.9) return id;
  vec3 p = vec3(pp.xy, abs(pp.z)); vec3 m = vec3(n.xy, n.z * sign(pp.z));
  float dc = cabine(p), dl = lataria(p);
  if (entradaLado(p) < 0.012 || entradaFrente(p) < 0.012) return 3.0;
  float u;
  // farol: lente escura com um risco de led
  float f = seg(p, m, vec3(2.10, 0.545, 0.50), vec3(1.66, 0.700, 0.83), u);
  float lf = mix(0.040, 0.068, sin(u * PI)) * (1.0 - 0.5 * u);
  if (f < lf && p.x > 1.5) {
    float g = seg(p, m, vec3(2.085, 0.530, 0.52), vec3(1.72, 0.672, 0.835), u);
    float g2 = seg(p, m, vec3(2.00, 0.590, 0.575), vec3(1.90, 0.628, 0.65), u);
    if (g < 0.0135 || g2 < 0.022) return 8.0;
    return 10.0;
  }
  if (p.x < -1.80 && m.y < 0.75) {
    float yl = abs(p.y - 0.802 + 0.05 * (p.x + 2.1));
    float ponta = smoothstep(-1.80, -1.95, p.x);
    if (yl < 0.010 * ponta) return 9.0;
    if (yl < 0.012 + 0.024 * ponta) return 10.0;
  }
  if (dc < dl + 0.004 && p.y > 0.84) {
    if (m.z > 0.45 && p.x < 0.95) {
      float v = vidroLateral(p);
      if (v > 0.0) return abs(p.x + 0.40 + (p.y - 1.0) * 0.35) < 0.018 ? 3.0 : 2.0;
      if (v > -0.012) return 3.0;
      return 1.0;
    }
    float xf = p.x + 0.26 * p.z * p.z;
    float larg = 0.80 - 0.62 * max(p.y - 0.86, 0.0);
    if (xf > 0.33 && xf < 1.02 && p.z < larg - 0.075) return 2.0;
    if (p.x < -0.62 && p.x > -1.62 && p.z < larg - 0.24) return abs(mod(p.x, 0.16) - 0.08) < 0.012 ? 3.0 : 2.0;
    if (xf <= 0.33 && p.x > -0.55 && p.z < larg - 0.10) return 2.0;
    return 1.0;
  }
  // juntas das chapas
  float j = 1.0;
  if (m.z > 0.35) {
    float yb = 0.235;
    float pf = p.x - (0.70 - 0.16 * smoothstep(0.55, 0.25, p.y) + 0.05 * (p.y - 0.6));
    float pt = p.x - (-0.50 - 0.10 * smoothstep(0.45, 0.85, p.y));
    if (p.y > yb && p.y < 0.92) j = min(j, min(abs(pf), abs(pt)));
    if (pf < 0.0 && pt > 0.0) j = min(j, abs(p.y - yb));
    if (p.y < 0.66 && p.x > 1.5) j = min(j, abs(p.x - 1.80 + (p.y - 0.5) * 0.25));
    if (p.y < 0.74 && p.x < -1.5) j = min(j, abs(p.x + 1.79 + (p.y - 0.5) * 0.12));
    // macaneta embutida
    float mc = caixa2(p.xy - vec2(-0.30, 0.765), vec2(0.075, 0.011), 0.010);
    j = min(j, abs(mc));
  } else if (p.x > 0.9 && p.x < 2.0) {
    j = min(j, abs(p.z - (0.70 - 0.10 * (p.x - 0.9))));
  }
  junta = smoothstep(0.0052, 0.0022, j);
  if (p.y < 0.165) return 3.0;
  return 1.0;
}

vec3 caminho(vec3 ro, vec3 rd, float t, float id) {
  vec3 cor = vec3(0.0), peso = vec3(1.0);
  for (int b = 0; b < 4; b++) {
    vec3 p = ro + rd * t;
    vec3 n = normal(p, id < 1.9 ? 0.0022 : 0.0009);
    if (dot(n, rd) > 0.0) n = normalize(n - rd * dot(n, rd) * 1.02);
    float junta; float mt = material(p, n, id, junta);
    float cosv = clamp(-dot(n, rd), 0.0, 1.0);
    float fr = pow(1.0 - cosv, 5.0);
    vec3 dir;
    if (mt < 1.9) {
      if (junta > rnd()) { return cor + peso * 0.004; }
      float F = 0.045 + 0.955 * fr;
      if (rnd() < F) dir = reflect(rd, n);
      else {
        vec3 tinta = vec3(0.300, 0.312, 0.330);
        if (rnd() < 0.62) {
          vec3 h = normalize(n + esfera() * 0.30 * sqrt(rnd()));
          dir = reflect(rd, h);
          if (dot(dir, n) < 0.0) dir = reflect(dir, n);
          peso *= tinta * 1.55;
        } else { dir = normalize(n + esfera()); peso *= tinta * 0.75; }
      }
    } else if (mt < 2.5) {
      float F = 0.03 + 0.97 * fr;
      if (rnd() > F) return cor + peso * vec3(0.0045, 0.005, 0.006);
      dir = reflect(rd, n);
    } else if (mt < 3.5) {
      float F = 0.04 + 0.6 * fr;
      if (rnd() < F) { dir = reflect(rd, normalize(n + esfera() * 0.22)); }
      else { dir = normalize(n + esfera()); peso *= 0.018; }
    } else if (mt < 4.5) {
      if (rnd() < 0.05 + 0.25 * fr) dir = normalize(reflect(rd, n) + esfera() * 0.45);
      else { dir = normalize(n + esfera()); peso *= vec3(0.028, 0.028, 0.030); }
    } else if (mt < 5.5) {
      dir = reflect(rd, normalize(n + esfera() * 0.16 * sqrt(rnd())));
      peso *= mix(vec3(0.42, 0.43, 0.45), vec3(1.0), fr);
    } else if (mt < 6.5) {
      dir = reflect(rd, normalize(n + esfera() * 0.25));
      peso *= vec3(0.36, 0.355, 0.35);
    } else if (mt < 7.5) {
      if (rnd() < 0.06) dir = reflect(rd, n);
      else { dir = normalize(n + esfera()); peso *= vec3(0.80, 0.42, 0.06); }
    } else if (mt < 8.5) { return cor + peso * vec3(1.9, 1.75, 1.5); }
    else if (mt < 9.5) { return cor + peso * vec3(1.7, 0.09, 0.05); }
    else {
      if (rnd() > 0.06 + 0.94 * fr) return cor + peso * vec3(0.012);
      dir = reflect(rd, n);
    }
    if (dot(dir, n) < 0.0) dir = reflect(dir, n);
    ro = p + n * 0.004; rd = normalize(dir);
    float t2, id2;
    if (!marchar(ro, rd, 70, t2, id2)) return cor + peso * estudio(ro, rd);
    t = t2; id = id2;
  }
  return cor;
}

void main() {
  uvec2 px = uvec2(gl_FragCoord.xy);
  estado = (px.x * 1973u + px.y * 9277u + uint(uSemente) * 26699u) | 1u;
  rnd(); estado ^= px.y * 7919u; rnd();
  gGiro = uGiro < -90.0 ? rnd() * 2.0 * PI : uGiro;
  vec2 uv = (gl_FragCoord.xy + vec2(rnd(), rnd()) - 0.5 - 0.5 * uRes) / uRes.x * uCam.z;
  float g = uCam.x, el = uCam.y;
  vec3 para = vec3(sin(g) * cos(el), sin(el), cos(g) * cos(el));
  vec3 dirx = normalize(vec3(cos(g), 0.0, -sin(g)));
  vec3 dy = cross(para, dirx);
  vec3 alvo = vec3(uCam.w, uCentroY, 0.0);
  float dist = 11.0;
  vec3 ro = alvo + para * dist;
  vec3 rd = normalize(-para * dist + dirx * uv.x + dy * uv.y);
  // passo 0: carro; 1: sombra no chao; 2: reflexo no chao de showroom. Um laco so, pro shader compilar leve
  float t = 0.0, id = 0.0, alfa = 0.0, forca = 0.0, perto = 1.0;
  bool chao = false;
  for (int k = 0; k < 3; k++) {
    bool bateu = marchar(ro, rd, 170, t, id);
    if (k == 0) {
      if (bateu) { alfa = 1.0; forca = 1.0; break; }
      if (rd.y >= 0.0) break;
      vec3 q = ro + rd * (-ro.y / rd.y) + vec3(0.0, 0.003, 0.0);
      if (abs(q.x) > 3.4 || abs(q.z) > 2.6) break;
      vec3 dr = normalize(reflect(rd, vec3(0.0, 1.0, 0.0)) + esfera() * 0.018);
      perto = smoothstep(2.5, 1.2, q.z) * smoothstep(3.3, 2.4, abs(q.x));
      ro = q; para = dr;
      rd = normalize(vec3(0.0, 1.0, 0.0) + esfera());
    } else if (k == 1) {
      if (bateu) alfa = 0.92 * perto;
      rd = para;
    } else if (bateu) {
      forca = 0.30 * perto * exp(-(ro.y + rd.y * t) * 2.4);
      alfa = max(alfa, forca);
    }
  }
  vec3 c = vec3(0.0);
  if (forca > 0.0) c = min(caminho(ro, rd, t, id), vec3(7.0)) * forca;
  saida = vec4(c, alfa);
}
