import type { ReactNode } from 'react';
import { enviarTreino } from '../lib/acoes.ts';
import { api } from '../lib/api.ts';
import type { Busca } from '../lib/endereco.ts';
import { esportesDoPlano } from '../lib/plano.ts';
import { tentar } from '../lib/tentar.ts';
import { Secao } from './Basicos.tsx';
import { EnviarTreino } from './EnviarTreino.tsx';
import { Moldura } from './Moldura.tsx';
import { Ir } from './Ir.tsx';

interface Props {
  searchParams: Busca;
}

const Envio = async () => (
  <Secao titulo="Ou envie um treino" nota="Não precisa de chave. Sono e recuperação só chegam pelo Garmin.">
    <EnviarTreino acao={enviarTreino} ficticios={false} esportes={await esportesDoPlano()} />
  </Secao>
);

async function SemDados() {
  const [esporte, outro] = await esportesDoPlano();
  if (!outro) {
    // Pode haver treinos do outro esporte guardados, então não dá para dizer que o painel está vazio.
    return (
      <Moldura titulo={`Ainda não há treinos de ${esporte}`} sub="As telas aparecem quando chegar o primeiro treino do seu plano ou uma noite de sono.">
        <p><Ir className="botao cheio" href="/garmin">Ver a conexão com o Garmin</Ir></p>
        <Envio />
      </Moldura>
    );
  }
  const garmin = await api.garmin();
  if (garmin.estado === 'vencida' || garmin.estado === 'recusada' || garmin.estado === 'ilegivel') {
    return (
      <Moldura titulo="Troque a chave para trazer os seus dados" sub="O painel ainda não tem nenhum dado seu, e a chave salva não funciona mais.">
        <p><Ir className="botao cheio" href="/garmin">Trocar a chave do Garmin</Ir></p>
        <Envio />
      </Moldura>
    );
  }
  if (garmin.estado !== 'desconectado') {
    return (
      <Moldura titulo="Seus dados ainda não chegaram" sub="As telas aparecem assim que a primeira sincronização trouxer os seus dados.">
        <p>A primeira pode levar alguns minutos. O relógio também precisa ter enviado os dados para o aplicativo Garmin Connect.</p>
        <p><Ir className="botao cheio" href="/garmin">Ver a conexão com o Garmin</Ir></p>
        <Envio />
      </Moldura>
    );
  }
  return (
    <Moldura titulo="Conecte o Garmin para começar" sub="O painel ainda não tem nenhum dado seu.">
      <ol className="passos">
        <li>Crie uma chave pessoal no Garmin Connect. O passo a passo está na próxima tela.</li>
        <li>Cole a chave no painel.</li>
        <li>Espere a primeira sincronização, que traz até 12 meses de sono, recuperação e treinos.</li>
      </ol>
      <p><Ir className="botao cheio" href="/garmin">Conectar o Garmin</Ir></p>
      <Envio />
    </Moldura>
  );
}

/** Uma tela de dados. Enquanto não houver nenhum, explica como conseguir. */
export const comDados = (Pagina: (p: Props) => Promise<ReactNode>) =>
  async function Tela(p: Props) {
    // Se a situação falhar, a tela ainda pode abrir com a própria consulta.
    const s = await tentar(api.situacao());
    return s?.ultimo_dia === null ? <SemDados /> : Pagina(p);
  };
