import type { Metadata } from 'next';
import { salvarPerfil } from '../../../lib/acoes.ts';
import { api } from '../../../lib/api.ts';
import { Secao } from '../../../ui/Basicos.tsx';
import { FormularioDoPerfil } from '../../../ui/FormularioDoPerfil.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';

export const metadata: Metadata = { title: 'Perfil' };

export default async function Perfil() {
  const { sexo } = await api.eu();
  return (
    <Moldura titulo="Seu perfil" sub="O painel adapta as cores a você.">
      <Secao titulo="Cores do painel" nota="Opcional. Com “Feminino”, o painel usa tons de rosa. Nos outros casos, azul.">
        <FormularioDoPerfil salvar={salvarPerfil} sexo={sexo ?? ''} />
      </Secao>
    </Moldura>
  );
}
