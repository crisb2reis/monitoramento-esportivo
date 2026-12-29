import type { Metadata } from 'next';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';

export const metadata: Metadata = { title: 'Metas' };

export default comDados(async function Metas() {
  return (
    <Moldura titulo="Esta tela ainda não está pronta" sub="Aqui vão ficar a sua próxima prova e os objetivos do ano.">
      <p>As outras telas do menu já funcionam.</p>
    </Moldura>
  );
});
