const DIA = 86_400_000;

function inicioDoDia(data: Date): number {
  return new Date(data.getFullYear(), data.getMonth(), data.getDate()).getTime();
}

/** "hoje", "ontem" ou a data curta, no fuso de quem está usando. */
export function quando(iso: string, agora: Date = new Date()): string {
  const data = new Date(iso);
  const dias = Math.round((inicioDoDia(agora) - inicioDoDia(data)) / DIA);
  if (dias <= 0) return "hoje";
  if (dias === 1) return "ontem";
  return data.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
}
