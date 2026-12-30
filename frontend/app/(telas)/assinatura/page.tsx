import type { Metadata } from 'next';
import { conferirPagamentos, pagar } from '../../../lib/acoes.ts';
import { api } from '../../../lib/api.ts';
import { diaMesAno, reais, SEM_DADO } from '../../../lib/formato.ts';
import { nomeDoPlano } from '../../../lib/planos.ts';
import type { Assinatura } from '../../../lib/tipos.ts';
import { Minis, Secao } from '../../../ui/Basicos.tsx';
import { EscolhaDoPlano } from '../../../ui/EscolhaDoPlano.tsx';
import { Ir } from '../../../ui/Ir.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { Rolagem } from '../../../ui/Rolagem.tsx';

export const metadata: Metadata = { title: 'Assinatura' };

const NOME_DA_SITUACAO: Record<Assinatura['pagamentos'][number]['situacao'], string> = {
  pendente: 'Aguardando pagamento',
  pago: 'Pago',
  cancelado: 'Não concluído',
  estornado: 'Devolvido',
};

function titulo(a: Assinatura): string {
  if (!a.plano) return a.cobranca ? 'Escolha um plano para assinar' : 'As assinaturas ainda não abriram';
  const nome = a.plano === 'teste' ? 'Seu teste grátis' : 'Sua assinatura';
  if (!a.ativa) return `${nome} não está mais valendo`;
  return a.valida_ate ? `${nome} vai até ${diaMesAno(a.valida_ate)}` : `${nome} não tem prazo para acabar`;
}

function explicacao(a: Assinatura): string {
  const cobranca = a.cobranca ? 'Cada pagamento vale por um mês ou um ano e não se renova sozinho.' : 'A cobrança não está ligada neste painel.';
  if (!a.bloqueada) return cobranca;
  return `As telas com os seus dados estão fechadas. ${a.cobranca ? 'Assine para abrir de novo.' : 'Para abrir de novo, fale com o administrador do painel.'} ${cobranca}`;
}

export default async function TelaDaAssinatura() {
  let a = await api.assinatura();
  // Na volta do pagamento, o aviso do Mercado Pago pode ainda não ter chegado.
  const conferido = a.cobranca && a.pagamentos.some((p) => p.situacao === 'pendente' || p.situacao === 'cancelado') ? await conferirPagamentos() : true;
  if (a.pagamentos.length) a = await api.assinatura();
  const aberto = a.pagamentos.find((p) => p.endereco);
  return (
    <Moldura
      titulo={titulo(a)}
      sub={explicacao(a)}
      faixa={a.plano && (
        <div className="numeros">
          <Minis itens={[['Plano', nomeDoPlano(a.plano, a.modalidade)], ['Vale até', a.valida_ate ? diaMesAno(a.valida_ate) : 'Sem prazo']]} />
        </div>
      )}
    >
      <div className="grade">
        {a.cobranca && aberto?.endereco && (
          <Secao titulo="Pagamento em andamento">
            <p>
              Falta a confirmação do plano {nomeDoPlano(aberto.plano, aberto.modalidade)}, de {reais(aberto.centavos)}. O Pix costuma levar alguns segundos, e o cartão pode passar por análise.
            </p>
            {!conferido && <p role="alert">O Mercado Pago não respondeu agora. Se você já pagou, não pague de novo: confira outra vez em alguns minutos.</p>}
            <p className="botoes">
              <Ir className="botao cheio" href="/assinatura">Já paguei, conferir</Ir>
              <a className="botao" href={aberto.endereco}>Continuar o pagamento</a>
            </p>
          </Secao>
        )}
        {a.cobranca && !(a.ativa && !a.valida_ate) && (
          <Secao titulo={a.ativa && a.plano !== 'teste' ? 'Renovar ou mudar de plano' : 'Assinar'} nota={a.ativa ? 'Os dias que faltam continuam valendo: o novo período começa depois deles.' : undefined}>
            <EscolhaDoPlano acao={pagar} />
          </Secao>
        )}
        {a.bloqueada && (
          <Secao titulo="Seus dados continuam guardados">
            <p>Nada foi apagado, e tudo volta a aparecer quando o plano voltar a valer. Mesmo sem assinar, você pode baixar ou apagar os seus dados.</p>
            <p><Ir className="botao" href="/garmin">Baixar ou apagar meus dados</Ir></p>
          </Secao>
        )}
      </div>
      {a.pagamentos.length > 0 && (
        <Secao titulo="Pagamentos">
          <Rolagem nome="Pagamentos">
            <table>
              <thead>
                <tr><th scope="col">Dia</th><th scope="col">Plano</th><th scope="col">Valor</th><th scope="col">Situação</th><th scope="col">Vale até</th></tr>
              </thead>
              <tbody>
                {a.pagamentos.map((p, i) => (
                  <tr key={i}>
                    <td>{diaMesAno(p.dia)}</td>
                    <td>{nomeDoPlano(p.plano, p.modalidade)}</td>
                    <td>{reais(p.centavos)}</td>
                    <td>{NOME_DA_SITUACAO[p.situacao]}</td>
                    <td>{p.vale_ate ? diaMesAno(p.vale_ate) : SEM_DADO}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Rolagem>
        </Secao>
      )}
    </Moldura>
  );
}
