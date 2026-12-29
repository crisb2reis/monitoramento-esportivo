import type { components } from './contrato';

type E = components['schemas'];
export type Resumo = E['Resumo'];
export type Detalhe = E['Detalhe'];
export type Noite = E['Noite'];
export type Modalidade = Resumo['modalidade'];
export type NomeFase = E['Fase']['fase'];
