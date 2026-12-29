// Datas são textos AAAA-MM-DD. As contas usam UTC para o fuso não deslocar dias.
const DIA_MS = 86_400_000;
const ms = (d: string) => Date.parse(`${d}T00:00:00Z`);

export const somarDias = (d: string, n: number) => new Date(ms(d) + n * DIA_MS).toISOString().slice(0, 10);
export const diasEntre = (de: string, ate: string) => Math.round((ms(ate) - ms(de)) / DIA_MS);
/** 0 = segunda, 6 = domingo */
export const diaDaSemana = (d: string) => (new Date(ms(d)).getUTCDay() + 6) % 7;
