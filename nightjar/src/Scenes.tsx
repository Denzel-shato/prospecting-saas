import { memo } from "react";
import { Landscape } from "./art";
export const scenes = [
  "Alpine dusk",
  "Midnight city",
  "Signal atlas",
  "The study",
];
const city = [
  43, 27, 54, 58, 38, 75, 68, 43, 93, 107, 70, 61, 98, 123, 89, 83, 60, 48, 76,
  46, 54, 45, 32, 52, 40,
];
function City() {
  return (
    <>
      <defs>
        <pattern
          id="windows"
          width="5"
          height="7"
          patternUnits="userSpaceOnUse"
        >
          <path d="M1 1v3" opacity=".46" strokeWidth="2" />
        </pattern>
      </defs>
      <g opacity=".55">
        <circle cx="231" cy="72" r="37" />
        <circle cx="231" cy="72" r="41" strokeDasharray="1 3" />
        {Array.from({ length: 49 }, (_, i) => (
          <path
            key={i}
            d={`M${(117 * i) % 538} ${(43 * i) % 84}h2M1 ${(i % 10) * 8 + 46}h${(i * 41) % 250}`}
            opacity={i % 4 === 1 ? 0.5 : 0.2}
          />
        ))}
      </g>
      <g className="ship" fill="var(--bg)" transform="translate(126 33)">
        <path d="M0 0Q36-17 74-2L83-10V9L74 3Q33 17 0 0ZM30 8l3 5h12l3-5Z" />
        <path d="M2 0Q42-7 75 0Q35 6 2 0M2 0H80M60-6V6" fill="none" />
      </g>
      {city.map((h, i) => {
        let x = 15 + i * 21,
          y = 142 - h;
        return (
          <g key={i} transform={`translate(${x} ${y})`}>
            <path d={`M0 ${h}V0H21V${h}`} fill="var(--bg)" />
            {h > 65 && (
              <path d="M3 0v-6h4v-4h3v-9 9h4v4h4v6Z" fill="var(--bg)" />
            )}
            <rect
              x="3"
              y="3"
              width="15"
              height={h - 5}
              stroke="none"
              fill="url(#windows)"
            />
            <path d={`M2 ${h} V2h17V${h}`} opacity=".45" />
            <path
              className="lights"
              style={{ animationDelay: -i * 0.37 + "s" }}
              d={`M6 ${h / 3}h3m4 6h3m-10 12h3`}
              strokeWidth="3"
            />
          </g>
        );
      })}
      <path
        d="M15 144H565M44 144Q128 138 167 99Q230 156 357 99Q409 144 550 144M165 144V92h5v52m185 0V92h5v52"
        strokeWidth="2"
        fill="var(--bg)"
      />
      <path d="M15 135H565" strokeWidth="3" />
      <path
        className="train"
        d="M15 132H550"
        strokeDasharray="2 3 12 3 12 502"
        strokeWidth="3"
      />
      {city.map((h, i) => (
        <path
          className="lights"
          style={{ animationDelay: -i * 0.4 + "s" }}
          key={i}
          d={`M${i * 19 + 46} ${148 + (i % 5) * 4}h${h / 2}m-20 4h13`}
          opacity=".4"
        />
      ))}
    </>
  );
}
function Atlas() {
  return (
    <>
      <defs>
        <clipPath id="orb">
          <circle cx="286" cy="102" r="87" />
        </clipPath>
        <pattern width="4" height="4" patternUnits="userSpaceOnUse" id="land">
          <circle cx="2" cy="2" r="1.2" stroke="none" fill="currentColor" />
        </pattern>
      </defs>
      <g fill="none" opacity=".4">
        {[0, 1, 2].map((i) => (
          <ellipse
            key={i}
            cx="286"
            cy="98"
            rx={165 + i * 42}
            ry={42 + i * 6}
            transform={`rotate(${i * 12 - 13} 286 96)`}
            strokeDasharray="2 4"
          />
        ))}
      </g>
      <circle cx="286" cy="102" r="87" fill="var(--bg)" strokeWidth="1.4" />
      <g clipPath="url(#orb)">
        <g opacity=".4">
          {[20, 47, 68, 80].map((x) => (
            <ellipse key={x} cx="286" cy="102" rx={x} ry="87" />
          ))}
          {[15, 34, 54, 72].map((y) => (
            <ellipse key={y} cx="286" cy="102" rx="117" ry={y} />
          ))}
        </g>
        <g className="earth" fill="url(#land)" strokeWidth=".55">
          {[0, 320].map((x) => (
            <g key={x} transform={`translate(${x} 0)`}>
              <path d="M156 35l24-9 46 16-8 19-16 5-18 21-10-5 3 15-20-20-12-22-29-18ZM178 95l30 8 15 14-24 30-12 29-9-35-10-21ZM249 71l28-3 13 14 21 5 11 21-16 4-14 38-11 8-10-31-3-14-21-1-12-16ZM246 64l13-14 8-16 45-8 61 12 42 18-18 5-7 20-22 9-5 24-16-19-13-14-10 21-16-28-21-8-8-7-10 7-7-5ZM381 123l34-12 12 24-11 9-27-4-9 3ZM217 30l20-12 14 4-18 25-11 3Z" />
            </g>
          ))}
        </g>
      </g>
      {[
        "M57 109Q191 -33 281 78",
        "M281 78Q350 4 488 86",
        "M125 68Q263 164 337 96",
        "M337 96Q425 145 524 118",
      ].map((d, i) => (
        <g key={i}>
          <path d={d} opacity=".48" />
          <path
            d={d}
            className="route"
            pathLength="100"
            style={{ animationDelay: -i * 0.96 + "s" }}
          />
        </g>
      ))}
      {[
        [57, 109],
        [281, 78],
        [488, 86],
        [125, 68],
        [337, 96],
        [524, 118],
      ].map(([cx, cy], i) => (
        <g key={i}>
          <circle cx={cx} cy={cy} r="3.5" fill="currentColor" />
          <circle className="pulse" cx={cx} cy={cy} r="8" />
        </g>
      ))}
    </>
  );
}
function Study() {
  return (
    <>
      <defs>
        <linearGradient id="light" x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".4" />
          <stop offset="1" stopColor="currentColor" stopOpacity=".02" />
        </linearGradient>
      </defs>
      <g opacity=".42">
        <path d="M143 144V10H455V144M267 10V144M398 10V144" strokeWidth="2" />
        {Array.from({ length: 12 }, (_, i) => (
          <path key={i} d={`M144 ${i * 10 + 16}h310`} strokeWidth="2" />
        ))}
        <g className="rain">
          {Array.from({ length: 45 }, (_, i) => (
            <path
              key={i}
              d={`M${154 + ((i * 71) % 300)} ${((i * 63) % 126) + (i % 7) * 6 - 30}l-2 5`}
            />
          ))}
        </g>
      </g>
      <path d="M40 149H537M55 153H536M86 159H478" />
      <path
        className="beam"
        d="M228 64 266 50 377 148H171Z"
        fill="url(#light)"
        stroke="none"
      />
      <g strokeWidth="1.5" fill="var(--bg)">
        <path d="M102 148h72l-6-6h-61ZM138 142 106 79l7-2 32 65ZM104 74l109-43 2 5-106 44ZM206 32l16-7 9 12-18 7Z" />
        <circle cx="108" cy="77" r="7" />
        <circle cx="108" cy="77" r="3" fill="currentColor" />
        <path d="M216 72Q205 29 239 29L266 43Q255 64 216 72Z" />
        <ellipse
          cx="241"
          cy="57"
          rx="29"
          ry="5"
          transform="rotate(-30 241 57)"
          fill="currentColor"
        />
        <path d="M176 147l21-14 84 5-11 9Zm5-6 14-13 78 8M194 140l54 3M270 148l17-23 63 5-14 18Z" />
        <g transform="rotate(-10 310 91)">
          <path d="M276 117V73h23l5 7h44v37Z" />
          <path d="M281 84h60v28h-60Z" />
          <path d="M288 91h22m-22 6h43m-43 6h34" opacity=".7" />
        </g>
        <path d="M379 122q-24-4-14 10l16 4ZM375 116h44q-2 24-14 28h-18q-11-7-12-28ZM364 144h65l-14 4h-39Z" />
        <ellipse cx="397" cy="116" rx="22" ry="3" />
        <path d="M449 148V87h12v61m3 0V76h15v72m3-54 10-3 19 53-10 4Z M449 99h12m4-9h14m-30 47h12m4-5h14" />
      </g>
      {[391, 400].map((x, i) => (
        <path
          className="steam"
          style={{ animationDelay: -i * 1.4 + "s" }}
          key={i}
          d={`M${x} 109q-9-13 1-22t-1-23`}
          strokeWidth="1.6"
        />
      ))}
    </>
  );
}
export const Scene = memo(({ id }: { id: number }) =>
  id === 0 ? (
    <Landscape />
  ) : (
    <svg
      viewBox="0 0 570 175"
      aria-hidden="true"
      stroke="currentColor"
      fill="none"
      strokeWidth=".88"
      className="art alternative"
    >
      {id === 1 ? <City /> : id === 2 ? <Atlas /> : <Study />}
    </svg>
  ),
);
