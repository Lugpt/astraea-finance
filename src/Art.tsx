import React from "react";
export function Brand() {
  return (
    <svg width="42" height="44" viewBox="0 0 48 48">
      <defs>
        <linearGradient id="brand" x2=".8" y2="1">
          <stop stopColor="#90f1ff" />
          <stop offset=".48" stopColor="#49adff" />
          <stop offset="1" stopColor="#2855ff" />
        </linearGradient>
      </defs>
      <path
        fill="url(#brand)"
        d="M2 41 21 6Q24 0 27 6L46 41 33 36 24 17 12 41Z"
      />
      <path d="M15 36 21 25 46 41Z" fill="#e6f9ff" />
      <path d="M24 17 29 27 26 11Z" fill="#144ac7" />
    </svg>
  );
}
export function Waves() {
  return (
    <svg className="waves" viewBox="0 0 230 190" preserveAspectRatio="none">
      {Array.from({ length: 38 }, (_, i) => (
        <path
          key={i}
          fill="none"
          d={`M-10 ${40 + i * 2.8} C85 ${-38 + i * 5.1} 104 ${186 - i * 3.8} 247 ${32 + i * 3.1}`}
          stroke={i % 3 ? "#488cff" : "#75d9ff"}
          strokeWidth=".65"
          opacity={0.1 + i * 0.009}
        />
      ))}
    </svg>
  );
}
const tones = [
  ["#b2e1ff", "#569aff", "#205bec", "#153fbf"],
  ["#b6fff2", "#49ddc7", "#00b39b", "#008a83"],
  ["#dfceff", "#ac8dff", "#7451ef", "#5637cd"],
  ["#ffe8ba", "#ffbc62", "#ff9029", "#ea621c"],
  ["#b2efff", "#44c5ff", "#138cf9", "#1567cf"],
];
export function Jewel({ i }) {
  const [a, b, c, d] = tones[i],
    g = "g" + i,
    h = "h" + i,
    main = "url(#" + g + ")",
    side = "url(#" + h + ")";
  return (
    <svg
      className="jewel"
      viewBox="0 0 80 76"
      style={{ filter: "drop-shadow(0 6px 5px " + c + "35)" }}
    >
      <defs>
        <linearGradient id={g} x1="0" y1="0" x2=".87" y2="1">
          <stop stopColor={a} />
          <stop offset=".46" stopColor={b} />
          <stop offset="1" stopColor={c} />
        </linearGradient>
        <linearGradient id={h}>
          <stop stopColor={c} />
          <stop offset=".3" stopColor={b} />
          <stop offset=".66" stopColor={c} />
          <stop offset="1" stopColor={d} />
        </linearGradient>
      </defs>
      {i === 0 && (
        <g transform="rotate(-10 40 40)">
          {[48, 39, 30].map((y) => (
            <g key={y}>
              <path fill={side} d={`M14 ${y}v8a26 10 0 0 0 52 0v-8Z`} />
              <ellipse cx="40" cy={y} rx="26" ry="11" fill={main} stroke={a} />
            </g>
          ))}
          <ellipse
            cx="40"
            cy="29"
            rx="19"
            ry="7.5"
            fill="none"
            stroke="#fff"
            opacity=".62"
          />
          <path
            d="M32 25 40 29 48 25M40 29v6m-7-5h14m-14 2.5h14"
            stroke="white"
            strokeWidth="2.3"
            fill="none"
          />
        </g>
      )}
      {i === 1 && (
        <g transform="rotate(-10 40 40)">
          <rect x="10" y="19" width="55" height="43" rx="9" fill={side} />
          <path d="M17 24 48 9 58 31Z" fill={b} stroke={c} strokeWidth="2" />
          <path d="M21 28 56 14 62 34Z" fill="#e6fffb" />
          <rect
            x="11"
            y="26"
            width="58"
            height="38"
            rx="8"
            fill={main}
            stroke={a}
          />
          <rect x="45" y="36" width="26" height="17" rx="6" fill={side} />
          <circle cx="53" cy="44" r="3.2" fill="#fff" />
        </g>
      )}
      {i === 2 &&
        [0, 1, 2].map((j) => (
          <g key={j} transform={`translate(${10 + j * 18},${37 - j * 12})`}>
            <path fill={main} d={`M0 4 9 8V${30 + j * 9}L0 ${26 + j * 9}Z`} />
            <path fill={side} d={`M9 8 18 4V${26 + j * 9}L9 ${30 + j * 9}Z`} />
            <path d="M0 4 9 0 18 4 9 8Z" fill={a} stroke="#ffffffaa" />
          </g>
        ))}
      {i === 3 && (
        <g transform="rotate(-12 40 40)">
          {[38, 30, 22].map((y) => (
            <g key={y} transform={`translate(7,${y})`}>
              <path fill={side} d="M0 10V17L30 32 65 20V13Z" />
              <path d="M0 10 33 0 65 13 30 25Z" fill={main} stroke={a} />
              <ellipse cx="33" cy="12" rx="10" ry="5" fill={c} stroke={a} />
            </g>
          ))}
          <path
            d="M46 27 14 36V59L25 64V42L57 32Z"
            fill="#fff7dc"
            opacity=".91"
          />
        </g>
      )}
      {i === 4 && (
        <g transform="rotate(-23 40 40)">
          {[5, 0].map((y) => (
            <g key={y} transform={"translate(0 " + y + ")"}>
              <circle
                cx="40"
                cy="38"
                r="22"
                fill="none"
                stroke={y ? side : a}
                strokeWidth="13"
              />
              <circle
                cx="40"
                cy="38"
                r="22"
                fill="none"
                stroke={y ? side : main}
                strokeWidth="13"
                strokeDasharray="99 140"
                transform="rotate(-90 40 38)"
              />
            </g>
          ))}
          <circle cx="40" cy="38" r="8" fill={main} />
        </g>
      )}
    </svg>
  );
}
