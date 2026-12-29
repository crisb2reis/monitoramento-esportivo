import type { components } from './contrato';

type E = components['schemas'];
export type Resumo = E['Resumo'];
export type Detalhe = E['Detalhe'];
export type Noite = E['Noite'];
export type Modalidade = Resumo['modalidade'];
export type SituacaoDoGarmin = E['SituacaoDoGarmin'];
export type SituacaoDaSincronizacao = E['SituacaoDaSincronizacao'];
export type Recordes = E['Recordes'];
export type TipoDeTreino = NonNullable<Detalhe['tipo']>;
export type NomeFase = E['Fase']['fase'];
