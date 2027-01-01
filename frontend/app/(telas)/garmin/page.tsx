import type { Metadata } from 'next';
import { apagarTudo, desconectarGarmin, salvarChave, salvarPerfil } from '../../../lib/acoes.ts';
import { api } from '../../../lib/api.ts';
import { diaMesAno, SEM_DADO } from '../../../lib/formato.ts';
import { tentar } from '../../../lib/tentar.ts';
import { Minis, Secao } from '../../../ui/Basicos.tsx';
import { NOME_DO_ESTADO } from '../../../ui/estadoDoGarmin.ts';
import { ApagarTudo, DesconectarGarmin, FormularioDaChave } from '../../../ui/FormulariosDoGarmin.tsx';
import { FormularioDoPerfil } from '../../../ui/FormularioDoPerfil.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';

export const metadata: Metadata = { title: 'Garmin' };

export default async function Garmin() {
  const [g, eu] = await Promise.all([api.garmin(), tentar(api.eu())]);
  const conectado = g.estado !== 'desconectado';
  const dia = (d: string | null) => (d ? diaMesAno(d) : SEM_DADO);
  return (
    <Moldura
      titulo="Conexão com o Garmin"
      sub="O painel lê os seus dados com uma chave pessoal, criada por você no Garmin Connect."
      faixa={
        <div className="numeros">
          <Minis
            itens={[
              ['Estado', NOME_DO_ESTADO[g.estado]],
              ...(conectado ? ([['Cadastrada em', dia(g.cadastrada_em)], ['Vence em', dia(g.vence_em)]] as [string, string][]) : []),
            ]}
          />
        </div>
      }
    >
      <div className="grade">
        {conectado && (
          <Secao titulo="Quando os dados chegam">
            <p>Primeiro o relógio envia o treino ou a noite para o aplicativo Garmin Connect. Só depois disso o painel consegue buscar, na próxima sincronização.</p>
            <p>A primeira sincronização traz até 12 meses e pode levar alguns minutos. As seguintes conferem os últimos 7 dias.</p>
          </Secao>
        )}
        <Secao titulo={conectado ? 'Trocar a chave' : 'Cadastrar a chave'} nota={conectado ? 'O histórico continua salvo.' : undefined}>
          <ol className="passos">
            <li>
              Abra a página <a href="https://connect.garmin.com/app/settings/personalApiToken" target="_blank" rel="noreferrer">Personal API Key</a> do Garmin Connect e entre na sua conta.
            </li>
            <li>Crie uma chave e escolha a validade: 30, 90, 180 dias ou 1 ano.</li>
            <li>Copie a chave na hora. O Garmin a mostra uma única vez; se você a perder, crie outra.</li>
            <li>Cole a chave aqui e informe a data de vencimento que o Garmin mostrou.</li>
          </ol>
          <FormularioDaChave acao={salvarChave} conectado={conectado} />
        </Secao>
        {(conectado || g.tem_dados) && (
          <Secao titulo={conectado ? 'Desconectar' : 'Dados importados'}>
            {/* A chave refaz o formulário quando o estado muda. */}
            <DesconectarGarmin key={String(conectado)} acao={desconectarGarmin} conectado={conectado} />
          </Secao>
        )}
        {eu && (
          <Secao titulo="Seu perfil" nota="Opcional. Com “Feminino”, o painel usa tons de rosa.">
            <FormularioDoPerfil salvar={salvarPerfil} sexo={eu.sexo ?? ''} />
          </Secao>
        )}
        <Secao titulo="Seus dados" nota="Ficam só neste painel. Nada é enviado a outros serviços.">
          <p>O arquivo está em JSON, um formato aberto, e traz sono, HRV, treinos, inclusive os enviados por arquivo, planilha, provas, metas e o seu perfil. A chave do Garmin e a ligação com o Google não entram.</p>
          <p><a className="botao" href="/exportar" download>Baixar meus dados</a></p>
          <ApagarTudo acao={apagarTudo} />
        </Secao>
      </div>
    </Moldura>
  );
}
