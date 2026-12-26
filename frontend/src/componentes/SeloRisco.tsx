import type { NivelRisco } from "../api/tipos";

export const ROTULO_RISCO: Record<NivelRisco, string> = {
  pode_rodar: "Pode rodar",
  rode_com_cuidado: "Rode com cuidado",
  pare_o_carro: "Pare o carro",
};

export function SeloRisco({ nivel }: Readonly<{ nivel: NivelRisco }>) {
  return (
    <span className={`selo selo-${nivel}`}>
      <span className="selo-luz" aria-hidden="true" />
      {ROTULO_RISCO[nivel]}
    </span>
  );
}
