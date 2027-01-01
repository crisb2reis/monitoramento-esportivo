'use client';

import { Escolha, Formulario, type Salvar } from './FormulariosDeMetas.tsx';

const SEXOS = [['', 'Prefiro não informar'], ['feminino', 'Feminino'], ['masculino', 'Masculino'], ['outro', 'Outro']];

export function FormularioDoPerfil({ salvar, sexo }: { salvar: Salvar; sexo: string }) {
  return (
    <Formulario salvar={salvar} iniciais={{ sexo }} botao="Salvar">
      {(v) => <Escolha rotulo="Sexo" name="sexo" inicial={v.sexo} opcoes={SEXOS} />}
    </Formulario>
  );
}
