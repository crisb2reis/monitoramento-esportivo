import type { components } from './contrato';

type E = components['schemas'];
export type Resumo = E['Resumo'];
export type Detalhe = E['Detalhe'];
export type DetalheComPercurso = E['DetalheComPercurso'];
export type Noite = E['Noite'];
export type Modalidade = Resumo['modalidade'];
export type SituacaoDoGarmin = E['SituacaoDoGarmin'];
export type SituacaoDaSincronizacao = E['SituacaoDaSincronizacao'];
export type Metas = E['Metas'];
export type Prova = E['ProvaCadastrada'];
export type Meta = E['MetaCadastrada'];
export type Recordes = E['Recordes'];
export type TipoDeTreino = NonNullable<Detalhe['tipo']>;
export type NomeFase = E['Fase']['fase'];
