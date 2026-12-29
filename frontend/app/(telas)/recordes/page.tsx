import type { Metadata } from 'next';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';

export const metadata: Metadata = { title: 'Recordes' };

export default comDados(async function Recordes() {
  return (
    <Moldura titulo="Esta tela ainda não está pronta" sub="Aqui vão ficar as suas melhores marcas e a curva de potência.">
      <p>As outras telas do menu já funcionam.</p>
    </Moldura>
  );
});
