const LARGURA = 1440;
const ALTURA = 520;

/** Picos de 0 a 1, com subida e descida retas. */
const picos = (x: number, distancia: number) => 1 - Math.abs(((x / distancia) % 1) * 2 - 1);
/** Altura de cada camada, feita de ondas somadas. Sempre igual, para o servidor e o navegador concordarem. */
const serra = (x: number) => 352 - 34 * Math.sin(x / 250 + 0.4) - 78 * picos(x + 60, 233) - 34 * picos(x + 20, 89) - 10 * picos(x, 31);
const morro = (x: number) => 370 - 34 * Math.sin(x / 260 + 2.2) - 16 * Math.abs(Math.sin(x / 88 + 0.5));
const estrada = (x: number) => 452 - x * 0.035 - 12 * Math.sin(x / 190 + 0.8);

const linha = (f: (x: number) => number) => `M${Array.from({ length: LARGURA / 8 + 1 }, (_, i) => `${i * 8} ${Math.round(f(i * 8))}`).join('L')}`;
const camada = (f: (x: number) => number) => `${linha(f)}V${ALTURA}H0Z`;
/** Põe a figura sobre a estrada, com os pés na origem dela. */
const sobre = (x: number) => `translate(${x} ${Math.round(estrada(x))}) rotate(-3)`;

/** O amanhecer da página de entrada, com uma corrida e um pedal na mesma estrada. É só enfeite. */
export function Paisagem() {
  return (
    <svg className="paisagem" viewBox={`0 0 ${LARGURA} ${ALTURA}`} preserveAspectRatio="xMidYMax slice" aria-hidden="true">
      <circle className="sol" cx="655" cy="262" r="74" />
      <path className="serra" d={camada(serra)} />
      <path className="morro" d={camada(morro)} />
      <path className="chao" d={camada(estrada)} />
      <path className="estrada" d={linha(estrada)} />
      <g className="figura" transform={sobre(500)}>
        <g transform="translate(-46 -103)">
          <circle className="cheia" cx="64" cy="13" r="9.5" />
          <path className="tronco" d="M56 31L45 60" />
          <path d="M57 31L68 47L83 38M54 31L37 38L31 54M46 61L67 70L62 97L72 98M44 61L39 84L15 89L10 81" />
        </g>
      </g>
      <g className="figura" transform={sobre(800)}>
        <g transform="translate(-78 -116)">
          <g className="bicicleta">
            <circle cx="32" cy="90" r="25" />
            <circle cx="124" cy="90" r="25" />
            <path d="M32 90L64 91L55 55L104 52L64 91M32 90L56 60M102 43L124 90M102 43L116 45M47 54H62" />
          </g>
          <circle className="cheia" cx="103" cy="11" r="9.5" />
          <path className="tronco" d="M55 46L88 23" />
          <path d="M88 24L98 38L114 43M55 47L80 62L68 97L78 98" />
        </g>
      </g>
    </svg>
  );
}
