import type { Oficina } from "../api/tipos";

/** O elemento no site do OpenStreetMap (o id já foi conferido pelo cliente da API). */
export function linkDoMapa(oficina: Pick<Oficina, "id">): string {
  return `https://www.openstreetmap.org/${oficina.id}`;
}

/** Rota até a oficina no Google Maps: é só um link, abre o app no celular, sem API nem chave. */
export function rotaNoGoogleMaps(oficina: Pick<Oficina, "lat" | "lon">): string {
  const destino = `${oficina.lat.toFixed(6)},${oficina.lon.toFixed(6)}`;
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(destino)}`;
}

/** "+55 (87) 3761-0000" vira "+558737610000"; sem dígito suficiente, não dá pra ligar. */
export function telefoneDiscavel(telefone: string | null): string | null {
  if (!telefone) return null;
  const limpo = telefone.replace(/[^\d+]/g, "").replace(/(?!^)\+/g, "");
  return limpo.replace("+", "").length >= 8 ? limpo : null;
}

const DIAS: Record<string, string> = {
  Mo: "seg",
  Tu: "ter",
  We: "qua",
  Th: "qui",
  Fr: "sex",
  Sa: "sáb",
  Su: "dom",
  PH: "feriado",
};

/** O horário vem no formato do OpenStreetMap ("Mo-Fr 08:00-18:00"): traduz os dias. */
export function horarioLegivel(horario: string | null): string | null {
  if (!horario) return null;
  if (horario.trim() === "24/7") return "24 horas";
  return horario
    .replace(/\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b/g, (dia) => DIAS[dia] ?? dia)
    .replace(/\boff\b/g, "fechado")
    .replace(/(\d)-(\d)/g, "$1–$2")
    .replace(/([a-zá])-([a-zá])/g, "$1–$2")
    .replace(/;\s*/g, " · ");
}

const TIPOS: Record<string, string> = {
  oficina: "Oficina",
  borracharia: "Borracharia",
};

export function tipoLegivel(tipo: string): string {
  return TIPOS[tipo] ?? "Oficina";
}
