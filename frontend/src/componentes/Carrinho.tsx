interface Props {
  /** Rodas girando e asfalto passando; parado quando o usuário prefere menos movimento. */
  andando?: boolean;
  className?: string;
}

function Roda({ x }: Readonly<{ x: number }>) {
  return (
    <g className="roda">
      <circle cx={x} cy={80} r={17} className="pneu" />
      <circle cx={x} cy={80} r={10.5} className="aro" />
      {[0, 72, 144, 216, 288].map((angulo) => (
        <line
          key={angulo}
          x1={x}
          y1={80}
          x2={x}
          y2={71}
          className="raio"
          transform={`rotate(${angulo} ${x} 80)`}
        />
      ))}
      <circle cx={x} cy={80} r={2.6} className="cubo" />
    </g>
  );
}

/** Um hatch visto de lado, com o farol aceso cortando o escuro. Só SVG e CSS. */
export function Carrinho({ andando = true, className = "" }: Readonly<Props>) {
  return (
    <svg
      viewBox="0 0 320 112"
      className={`carrinho ${andando ? "andando" : ""} ${className}`}
      role="img"
      aria-label="Carrinho andando"
    >
      <defs>
        <linearGradient id="lataria" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#eeeae2" />
          <stop offset="1" stopColor="#a9a397" />
        </linearGradient>
        <linearGradient id="vidro" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3a4654" />
          <stop offset="1" stopColor="#12161b" />
        </linearGradient>
        <linearGradient id="facho" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff3cf" stopOpacity="0.55" />
          <stop offset="1" stopColor="#fff3cf" stopOpacity="0" />
        </linearGradient>
      </defs>

      <path d="M219 61 L320 36 L320 96 Z" fill="url(#facho)" className="facho" />
      <ellipse cx={122} cy={100} rx={104} ry={4.5} className="sombra" />
      <line x1={0} y1={104} x2={320} y2={104} className="asfalto" />

      <g className="carroceria">
        <path
          d="M20 80 L20 64 Q20 54 32 52 L72 49 L90 29 Q94 25 100 25 L148 25 Q156 25 161 30 L183 48 L210 52 Q222 54 223 66 L223 76 Q223 80 219 80 L201 80 A21 21 0 0 0 159 80 L83 80 A21 21 0 0 0 41 80 Z"
          fill="url(#lataria)"
        />
        <path d="M32 53 L72 50 L183 49 L210 53" className="friso-de-luz" />
        <path d="M78 47 L93 31 Q95 29 99 29 L118 29 L118 47 Z" fill="url(#vidro)" />
        <path d="M124 29 L146 29 Q152 29 156 33 L173 47 L124 47 Z" fill="url(#vidro)" />
        <path d="M127 31 L138 31 L131 45 L127 45 Z" className="reflexo" />
        <line x1={121} y1={50} x2={121} y2={78} className="porta" />
        <rect x={129} y={55} width={10} height={2.4} rx={1.2} className="macaneta" />
        <path d="M205 56 Q216 57 219 63 L207 62 Z" className="farol" />
        <rect x={19} y={58} width={4} height={9} rx={1.5} className="lanterna" />
      </g>

      <Roda x={62} />
      <Roda x={180} />
    </svg>
  );
}
