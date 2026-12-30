import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { mudarAcesso, salvarPlano } from '../../../../lib/acoes.ts';
import { api } from '../../../../lib/api.ts';
import { NOME_DO_ESTADO, nomeDoCliente, planoDoCliente } from '../../../../lib/clientes.ts';
import { diaMesAno } from '../../../../lib/formato.ts';
import type { AcaoDaAdministracao } from '../../../../lib/tipos.ts';
import { Minis, Secao } from '../../../../ui/Basicos.tsx';
import { FormularioDeAcessoDoCliente, FormularioDoPlano } from '../../../../ui/FormulariosDeClientes.tsx';
import { Ir } from '../../../../ui/Ir.tsx';
import { Moldura } from '../../../../ui/Moldura.tsx';

export const metadata: Metadata = { title: 'Cliente' };

const NOME_DA_ACAO: Record<AcaoDaAdministracao['acao'], string> = { plano: 'Plano alterado', suspensao: 'Acesso suspenso', reativacao: 'Acesso reativado' };

export default async function Cliente({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[1-9]\d{0,9}$/.test(id)) notFound();
  const { cliente: c, acoes } = await api.cliente(Number(id));
  const suspenso = c.suspensa_em !== null;
  return (
    <Moldura
      administracao
      titulo={nomeDoCliente(c)}
      sub={c.admin ? 'Esta é a conta de quem administra o painel.' : c.email ? `Conta ${c.id}` : 'O e-mail aparece aqui depois da próxima entrada com o Google.'}
      faixa={
        <div className="numeros">
          <Minis
            itens={[
              ['Estado', NOME_DO_ESTADO[c.estado]],
              ['Plano', planoDoCliente(c)],
              ...(c.plano ? ([['Válido até', c.valida_ate ? diaMesAno(c.valida_ate) : 'Sem prazo']] as [string, string][]) : []),
              ['Cliente desde', diaMesAno(c.criado_em)],
              ['Última entrada', c.ultima_entrada_em ? diaMesAno(c.ultima_entrada_em) : 'Nenhuma'],
            ]}
          />
        </div>
      }
    >
      <p><Ir className="botao" href="/clientes">Voltar para os clientes</Ir></p>
      <div className="grade">
        <Secao titulo="Plano" nota="A mudança vale na hora. Nenhuma cobrança é feita por aqui.">
          {/* A chave refaz os campos com o que ficou salvo. */}
          <FormularioDoPlano
            key={[c.plano, c.modalidade, c.situacao, c.valida_ate].join('|')}
            salvar={salvarPlano.bind(null, c.id)}
            iniciais={{ plano: c.plano ?? '', modalidade: c.modalidade ?? 'corrida', situacao: c.situacao ?? 'ativa', valida_ate: c.valida_ate ?? '' }}
          />
        </Secao>
        {!c.admin && (
          <Secao titulo="Acesso" nota={suspenso ? `Suspenso desde ${diaMesAno(c.suspensa_em!)}.` : 'O cliente consegue entrar no painel.'}>
            <FormularioDeAcessoDoCliente key={String(suspenso)} acao={mudarAcesso.bind(null, c.id, !suspenso)} suspenso={suspenso} />
          </Secao>
        )}
        <Secao titulo="Histórico" nota="O que o administrador mudou nesta conta">
          {acoes.length === 0 ? <p>Nenhuma mudança ainda.</p> : (
            <ul className="historico">
              {acoes.map((a, i) => (
                <li key={acoes.length - i}>
                  <strong>{NOME_DA_ACAO[a.acao]}</strong>, {diaMesAno(a.em)}
                  {a.detalhe && <p className="nota">{a.detalhe}</p>}
                  {a.por && <p className="nota">Por {a.por}</p>}
                </li>
              ))}
            </ul>
          )}
        </Secao>
      </div>
    </Moldura>
  );
}
