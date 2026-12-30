import type { Metadata } from 'next';
import { api } from '../../../lib/api.ts';
import { lerFiltro, NOME_DO_ESTADO, NOME_DO_PLANO, nomeDoCliente, planoDoCliente, quantosEm } from '../../../lib/clientes.ts';
import { endereco, parametro, type Busca } from '../../../lib/endereco.ts';
import { diaMesAno, inteiro, plural } from '../../../lib/formato.ts';
import { Numero, Secao } from '../../../ui/Basicos.tsx';
import { Ir } from '../../../ui/Ir.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { Rolagem } from '../../../ui/Rolagem.tsx';

export const metadata: Metadata = { title: 'Clientes' };

const opcoes = (nomes: Record<string, string>) => Object.entries(nomes).map(([valor, nome]) => <option key={valor} value={valor}>{nome}</option>);

export default async function Clientes({ searchParams }: { searchParams: Busca }) {
  const busca = (await parametro(searchParams, 'busca'))?.trim().slice(0, 200);
  const estado = lerFiltro(await parametro(searchParams, 'estado'), NOME_DO_ESTADO);
  const plano = lerFiltro(await parametro(searchParams, 'plano'), NOME_DO_PLANO);
  const pedida = Number(await parametro(searchParams, 'pagina'));
  const pagina = Number.isInteger(pedida) && pedida > 0 && pedida <= 100_000 ? pedida : undefined;
  const c = await api.clientes({ busca, estado, plano, pagina });
  const todas = Object.values(c.por_estado).reduce((a, b) => a + b, 0);
  const filtrada = Boolean(busca || estado || plano);
  const irPara = (n: number) => endereco('/clientes', { busca, estado, plano, pagina: n === 1 ? undefined : n });
  return (
    <Moldura
      administracao
      titulo="Clientes"
      sub="As contas do painel e o plano de cada uma. Os treinos e os dados de saúde dos clientes não aparecem aqui."
      faixa={
        <div className="numeros">
          <Numero rotulo="Contas" valor={inteiro(todas)} obs="com a sua" />
          <Numero rotulo="Ativos" valor={inteiro(quantosEm(c, 'ativo'))} obs="com plano em dia" />
          <Numero rotulo="Em teste" valor={inteiro(quantosEm(c, 'teste'))} obs="dentro do prazo" />
          <Numero rotulo="Pedem atenção" valor={inteiro(quantosEm(c, 'vencido', 'pendente'))} obs="vencidos ou pendentes" />
          <Numero rotulo="Suspensos" valor={inteiro(quantosEm(c, 'suspenso'))} obs="sem acesso" />
        </div>
      }
    >
      <Secao titulo={filtrada ? `${plural(c.total, 'conta encontrada', 'contas encontradas')}` : 'Todas as contas'}>
        {/* A chave refaz os campos quando o endereço muda por um link. */}
        <form key={`${busca}|${estado}|${plano}`} action="/clientes" className="acesso filtros" role="search">
          <label>
            E-mail ou número
            <input name="busca" type="search" defaultValue={busca} maxLength={200} autoComplete="off" autoCapitalize="none" spellCheck={false} />
          </label>
          <label>
            Estado
            <select name="estado" defaultValue={estado ?? ''}>
              <option value="">Todos</option>
              {opcoes(NOME_DO_ESTADO)}
            </select>
          </label>
          <label>
            Plano
            <select name="plano" defaultValue={plano ?? ''}>
              <option value="">Todos</option>
              {opcoes(NOME_DO_PLANO)}
            </select>
          </label>
          <button type="submit" className="botao cheio">Filtrar</button>
          {filtrada && <Ir className="botao" href="/clientes">Limpar</Ir>}
        </form>
        {c.clientes.length === 0 ? (
          <p>Nenhuma conta com esses filtros.</p>
        ) : (
          <Rolagem nome="Lista de clientes">
            <table className="clientes">
              <thead>
                <tr><th scope="col">Cliente</th><th scope="col">Estado</th><th scope="col">Plano</th><th scope="col">Válido até</th><th scope="col">Última entrada</th></tr>
              </thead>
              <tbody>
                {c.clientes.map((x) => (
                  <tr key={x.id}>
                    <th scope="row"><Ir className="abrir" href={`/clientes/${x.id}`}>{nomeDoCliente(x)}</Ir></th>
                    <td><span className={`estado ${x.estado}`}>{x.admin ? 'Administrador' : NOME_DO_ESTADO[x.estado]}</span></td>
                    <td>{planoDoCliente(x)}</td>
                    <td>{x.valida_ate ? diaMesAno(x.valida_ate) : x.plano ? 'Sem prazo' : '–'}</td>
                    <td>{x.ultima_entrada_em ? diaMesAno(x.ultima_entrada_em) : 'Nenhuma'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Rolagem>
        )}
        {c.paginas > 1 && (
          <nav className="filtro paginas" aria-label="Páginas">
            {c.pagina > 1 && <Ir className="botao" href={irPara(c.pagina - 1)}>Anterior</Ir>}
            <span>Página {inteiro(c.pagina)} de {inteiro(c.paginas)}</span>
            {c.pagina < c.paginas && <Ir className="botao" href={irPara(c.pagina + 1)}>Próxima</Ir>}
          </nav>
        )}
      </Secao>
    </Moldura>
  );
}
