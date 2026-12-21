import { memo } from "react";
export function Mark() {
  return (
    <svg
      width="36"
      height="40"
      viewBox="0 0 48 50"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M9 14 13 3Q15 1 23 4Q30 1 33 4L36 14Q21 17 9 14ZM2 14Q22 20 43 14Q41 20 21 20T2 14Z" />
      <path d="M8 23Q14 22 20 26Q12 31 8 23ZM22 32C15 26 12 39 6 30Q9 42 22 35Q31 40 35 33Q27 36 22 32ZM13 39 22 42 31 39V47L22 44 13 47Z" />
      <circle
        cx="31"
        cy="25"
        r="7"
        stroke="currentColor"
        strokeWidth="3"
        fill="var(--side)"
      />
      <circle cx="30" cy="25" r="2.5" />
      <path
        d="M35 30 44 40"
        stroke="currentColor"
        strokeWidth="4"
        strokeLinecap="round"
      />
    </svg>
  );
}
// Engraved skyline. Use a fixed seed so the ridges don't shift between renders.
export const Landscape = memo(function Landscape() {
  let seed = 43;
  function rnd() {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  }
  const ranges = [
    [
      115, 108, 91, 96, 72, 89, 64, 72, 52, 78, 71, 88, 68, 60, 77, 38, 56, 42,
      68, 77, 55, 72, 64, 80, 91,
    ],
    [
      127, 115, 110, 91, 100, 76, 85, 92, 88, 103, 88, 99, 85, 93, 79, 57, 69,
      78, 85, 66, 80, 52, 72, 86, 95,
    ],
    [
      145, 131, 120, 114, 111, 122, 117, 109, 105, 119, 109, 120, 112, 116, 101,
      88, 95, 79, 56, 76, 91, 105, 87, 96, 87,
    ],
    [
      146, 135, 131, 113, 118, 104, 112, 127, 123, 130, 136, 130, 138, 125, 119,
      114, 120, 119, 104, 109, 98, 82, 98, 93, 111,
    ],
  ];
  return (
    <svg
      className="art"
      viewBox="0 0 600 175"
      fill="none"
      stroke="currentColor"
      strokeWidth=".75"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="fade">
          <stop stopColor="white" stopOpacity="0" />
          <stop offset=".22" stopColor="white" />
          <stop offset=".82" stopColor="white" />
          <stop offset="1" stopColor="white" stopOpacity="0" />
        </linearGradient>
        <mask id="edge">
          <path fill="url(#fade)" stroke="none" d="M0 0H600V175H0Z" />
        </mask>
        <pattern id="lines" width="3" height="3" patternUnits="userSpaceOnUse">
          <path d="M0 1H3" strokeWidth="1.8" />
        </pattern>
        <radialGradient id="aura">
          <stop stopColor="currentColor" stopOpacity=".17" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g mask="url(#edge)">
        <circle cx="303" cy="85" r="107" stroke="none" fill="url(#aura)" />
        <circle cx="303" cy="85" r="47" fill="url(#lines)" />
        <circle cx="303" cy="85" r="53" opacity=".5" strokeDasharray="1 3" />
        <path
          d="M75 110Q300 -77 537 111M135 123Q360 -51 540 77"
          strokeDasharray="2 5"
          opacity=".45"
        />
        {Array.from({ length: 72 }, (_, i) => {
          let x = rnd() * 596,
            y = rnd() * 101;
          return i % 13 ? (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={rnd() * 0.94}
              fill="currentColor"
              stroke="none"
              opacity={rnd()}
            />
          ) : (
            <path key={i} d={`M${x - 3} ${y}h6m-3 -3v6`} />
          );
        })}
        {[0, 1, 2, 3].map((i) => (
          <path
            key={i}
            transform={`translate(${180 + i * 18} ${[44, 32, 41, 23][i]}) scale(${[1, 0.8, 0.6, 0.53][i]})`}
            d="M-10 -3Q-3 -3 0 0Q4 -6 12 -6Q5 -5 0 3Q-3 -1 -10 -3"
            fill="currentColor"
            stroke="none"
          />
        ))}
        {ranges.map((peaks, k) => {
          let outline = "",
            shade = "";
          for (let i = 0; i < 600; i++) {
            let j = Math.floor(i / 25),
              slope = (peaks[j + 1] - peaks[j]) / 25;
            let y =
              peaks[j] +
              slope * (i % 25) +
              rnd() * 2.6 +
              Math.sin(i * 0.62) * 1.3 +
              Math.sin(i * 0.25) * 1.7;
            outline += "L" + i + " " + Math.round(y);
            if (i % 2 === 0) {
              let n =
                1 +
                Math.round(
                  rnd() * ((slope > 0 ? 19 : 8) + 6 * Math.sin(i * 0.14)),
                );
              shade +=
                "M" +
                i +
                " " +
                Math.round(y + 1) +
                "l" +
                Math.round(-n * (0.45 + rnd() * 0.7)) +
                " " +
                n;
            }
          }
          return (
            <g key={k}>
              <path
                d={"M0 142" + outline + "L600 144Z"}
                fill="var(--bg)"
                stroke="none"
              />
              <path d={"M" + outline.slice(1)} opacity={0.4 + 0.15 * k} />
              <path d={shade} opacity={0.21 + k * 0.075} strokeWidth=".68" />
            </g>
          );
        })}
        {Array.from({ length: 115 }, (_, i) => {
          let x = i < 55 ? rnd() * 244 : 365 + rnd() * 240,
            y = 143 - Math.abs(305 - x) * 0.064,
            h = 2 + rnd() ** 3 * (Math.abs(305 - x) * 0.195);
          return (
            <path
              key={i}
              stroke="none"
              fill="currentColor"
              opacity={0.28 + rnd() * 0.55}
              transform={`translate(${x} ${y}) scale(${h / 32})`}
              d="M0 -34l-3 12 2 -1 -4 9 3 -2 -5 12 6 -2v7h2v-7l6 2 -5 -12 3 2 -4 -9 2 1Z"
            />
          );
        })}
        <path
          d="M4 116 160 131 216 137 272 144H352L455 132 600 118V175H0Z"
          fill="var(--bg)"
          stroke="none"
        />
        {Array.from({ length: 92 }, (_, i) => {
          let y = rnd() * 27;
          return (
            <path
              key={i}
              d={`M${290 + (rnd() - 0.5) * (500 - y * 13)} ${139 + y}h${rnd() * 67}`}
              opacity={rnd() * 0.57}
            />
          );
        })}
      </g>
    </svg>
  );
});
