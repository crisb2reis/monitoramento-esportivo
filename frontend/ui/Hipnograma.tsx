import { duracao, SEM_DADO } from '../lib/formato.ts';
import type { Noite, NomeFase } from '../lib/tipos.ts';

const FASES: { fase: NomeFase; nome: string; cor: string }[] = [
  { fase: 'acordado', nome: 'Acordado', cor: 'var(--acordado)' },
  { fase: 'rem', nome: 'REM', cor: 'var(--rem)' },
  { fase: 'leve', nome: 'Leve', cor: 'var(--leve)' },
  { fase: 'profundo', nome: 'Profundo', cor: 'var(--profundo)' },
];

/** As fases da noite, na ordem em que aconteceram quando ela é conhecida. */
export function Hipnograma({ noite }: { noite: Pick<Noite, 'inicio' | 'fim' | 'fases' | 'fases_em_ordem'> }) {
  const somar = (fases: Noite['fases']) => fases.reduce((s, f) => s + f.minutos, 0);
  const blocos = noite.fases.map((f, i) => ({ ...f, inicio: somar(noite.fases.slice(0, i)) }));
  const total = somar(noite.fases);
  const periodo = noite.inicio && noite.fim && <p className="aviso">Das {noite.inicio} às {noite.fim}</p>;
  if (!total) return periodo ? <div className="fases">{periodo}</div> : null;
  // Sem a ordem das fases, cada barra mostra só a parte da noite e começa na margem.
  const ordem = noite.fases_em_ordem;
  return (
    <div className="fases">
      {FASES.map(({ fase, nome, cor }) => {
        const da = blocos.filter((b) => b.fase === fase);
        return (
          <div className="fase" key={fase}>
            <div>
              {nome}
              {/* Na ordem da noite, uma fase que não aparece durou zero. Só com os totais, ela não foi informada. */}
              <small>{ordem || da.length ? duracao(somar(da)) : SEM_DADO}</small>
            </div>
            <div className="trilho" aria-hidden="true">
              {da.map((b) => (
                <i key={b.inicio} style={{ left: ordem ? `${(b.inicio / total) * 100}%` : 0, width: `${(b.minutos / total) * 100}%`, background: cor }} />
              ))}
            </div>
          </div>
        );
      })}
      {ordem && (
        <div className="fase">
          <span />
          <div className="horas">
            <span>{noite.inicio}</span>
            <span>{noite.fim}</span>
          </div>
        </div>
      )}
      {!ordem && periodo}
    </div>
  );
}
