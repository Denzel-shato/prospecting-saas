import { useEffect, useRef } from "react";

// An independent lens samples the same drawing at a larger scale.
export function Detective({
  onDone,
  mode,
  still,
}: {
  onDone?: () => void;
  mode?: string;
  still?: boolean;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const skip = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const svg = ref.current!;
    const get = (id: string) => svg.querySelector<SVGGElement>("#" + id)!;
    const [face, eyes, glass, zoom, arm, blink, shine, hand] = [
      "portrait",
      "pupils",
      "lens",
      "enlarged",
      "forearm",
      "blink",
      "glint",
      "glove",
    ].map(get);
    const began = performance.now();
    let frame = 0;
    skip.current?.focus({ preventScroll: true });
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") onDone?.();
    };
    if (!mode) window.addEventListener("keydown", key);
    function tick(now: number) {
      const elapsed = (now - began) / 1000;
      const t = mode
        ? still
          ? 1.6
          : 1.08 +
            0.94 *
              Math.sin(
                elapsed *
                  (mode === "Thinking"
                    ? 3
                    : mode === "Listening"
                      ? 1.35
                      : 0.72),
              )
        : elapsed;
      const ease = (a: number, b: number) => {
        const n = Math.min(1, Math.max(0, (t - a) / (b - a)));
        return n * n * (3 - 2 * n);
      };
      const look = -ease(0.04, 0.36) + 2 * ease(0.82, 1.27) - ease(1.87, 2.16);
      const pan = -ease(0.09, 0.55) + 2 * ease(0.88, 1.48);
      const x =
        140 + 29 * pan + 57 * (1 - ease(0, 0.55)) + 11 * ease(2.08, 2.37);
      const y =
        120 +
        49 * (1 - ease(0, 0.54)) +
        9 * Math.sin(Math.PI * ease(0.84, 1.43)) +
        13 * ease(2.04, 2.38);
      const tilt =
        3 * look +
        (mode === "Speaking" && !still ? 1.6 * Math.sin(elapsed * 8) : 0);
      const motion =
        "translate(" + look * 5 + " 0) rotate(" + tilt + " 140 165)";
      face.setAttribute("transform", motion);
      eyes.setAttribute("transform", "translate(" + look * 4 + " 0)");
      blink.setAttribute(
        "transform",
        "translate(0 120) scale(1 " +
          (1 - 0.95 * Math.max(0, 1 - Math.abs(t - 1.97) * 14)) +
          ") translate(0 -120)",
      );
      glass.setAttribute("transform", "translate(" + x + " " + y + ")");
      zoom.setAttribute(
        "transform",
        "scale(1.52) translate(" + -x + " " + -y + ")",
      );
      const angle = 39 - 16 * pan;
      const hx = x + Math.sin((angle * Math.PI) / 180) * 58,
        hy = y + Math.cos((angle * Math.PI) / 180) * 58;
      hand.setAttribute(
        "transform",
        "translate(" + x + " " + y + ") rotate(" + -angle + ")",
      );
      arm.setAttribute("d", "M212 223 Q222 209 " + hx + " " + hy);
      shine.setAttribute("opacity", String(ease(1.4, 1.58) - ease(1.58, 1.86)));
      if (t >= 2.55) {
        onDone?.();
        return;
      }
      if (!mode || !still) frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("keydown", key);
    };
  }, [onDone, mode, still]);
  return (
    <div
      className={mode ? "spectre-art" : "entrance"}
      role={mode ? undefined : "dialog"}
      aria-label={mode ? undefined : "ProspectR introduction"}
      aria-modal={mode ? undefined : true}
    >
      <svg
        viewBox="0 0 280 274"
        width="295"
        ref={ref}
        aria-label="A tuxedoed detective scans the room through a gold magnifying glass"
        role="img"
      >
        <defs>
          <linearGradient id="brass" x2=".84" y2=".72">
            <stop stopColor="#a7692f" />
            <stop offset=".26" stopColor="#ffedbd" />
            <stop offset=".56" stopColor="#d09a52" />
            <stop offset=".83" stopColor="#ffdb92" />
            <stop offset="1" stopColor="#ac6d35" />
          </linearGradient>
          <linearGradient id="suit">
            <stop stopColor="#3e4045" />
            <stop offset=".5" stopColor="#141519" />
            <stop offset="1" stopColor="#2e2c2c" />
          </linearGradient>
          <radialGradient id="halo">
            <stop stopColor="#ab773d" stopOpacity=".24" />
            <stop offset="1" stopColor="#c2874c" stopOpacity="0" />
          </radialGradient>
          <clipPath id="iris">
            <circle r="29" />
          </clipPath>
          <clipPath id="bust">
            <circle cx="140" cy="138" r="111" />
          </clipPath>
        </defs>
        <circle cx="140" cy="138" r="135" fill="url(#halo)" />
        <g stroke="#ecc586" fill="none">
          <circle cx="140" cy="138" r="111" opacity=".48" />
          <circle
            className="dial"
            cx="140"
            cy="138"
            r="120"
            strokeDasharray="1 7"
            strokeWidth="4"
            opacity=".52"
          />
          {[-1, 1].map((n) => (
            <path key={n} d={`M${140 + 112 * n} 138h${18 * n}`} />
          ))}
        </g>
        <g clipPath="url(#bust)" fill="#101113" strokeLinejoin="round">
          <path
            d="M35 249Q44 194 70 191L116 171H166L213 191Q237 203 249 250"
            fill="url(#suit)"
            stroke="#e2b376"
            strokeWidth="1.5"
          />
          <path fill="#f8e9ce" d="m109 172 31 72 32-72-11-7h-41Z" />
          <path
            stroke="#a18861"
            fill="#16171b"
            d="m109 170-27 17 14 7-13 9 51 44ZM172 170l26 17-14 7 14 9-52 44Z"
          />
          <path
            d="m137 194-16-6q-7 0-3 16l20-5h5l19 6q4-8 0-17l-19 6Z"
            stroke="#a67b42"
          />
          <rect
            x="135"
            y="192"
            width="10"
            height="9"
            rx="3"
            fill="url(#brass)"
          />
          <circle cx="140" cy="213" r="2" />
          <circle cx="140" cy="225" r="2" />
          <path fill="#fff2d5" d="m68 223 11-8 3 3 6-3 6 7Z" />
        </g>
        <g id="portrait" strokeLinejoin="round">
          <path
            d="M88 118Q73 114 82 134L94 141M192 118Q207 114 198 134L186 141"
            fill="#b87c54"
            stroke="#171413"
            strokeWidth="3"
          />
          <path
            fill="#171619"
            stroke="#e3b574"
            strokeWidth="1.3"
            d="M86 94Q83 148 108 167Q140 198 171 168Q197 148 194 94Z"
          />
          <path
            fill="#343031"
            d="M92 107Q93 157 125 172L109 143Q103 124 108 110L179 104Z"
          />
          <path
            fill="#f1c790"
            d="M90 111Q91 135 102 143L99 114ZM190 110Q189 133 178 142L181 111Z"
          />
          <g id="blink">
            <path
              fill="#f9e6bc"
              d="M101 115q11-4 27 3-13 18-27-3M179 115q-11-4-27 3 13 18 27-3"
            />
            <g id="pupils" fill="#171518">
              {[114, 166].map((x) => (
                <g key={x}>
                  <circle cx={x} cy="120" r="5.5" />
                  <circle fill="white" cx={x + 2} cy="118" r="1.5" />
                </g>
              ))}
            </g>
          </g>
          <path
            fill="#edd098"
            d="m99 109 11-5 20 8-2 2-17-5ZM180 109l-11-5-20 8 2 2 17-5Z"
          />
          <path
            d="m140 119-6 16 8 2"
            fill="none"
            stroke="#d79965"
            strokeWidth="2"
          />
          <path
            fill="url(#brass)"
            d="M140 143C128 131 116 158 105 141Q109 166 140 149Q171 166 175 141C162 159 154 131 140 143Z"
          />
          <path fill="none" stroke="#c18c61" d="M134 161q6 3 12 0" />
          <g transform="rotate(-5 140 95)">
            <path
              d="M82 90 94 43Q97 32 113 36Q139 45 163 36Q181 30 186 45L197 88Z"
              fill="url(#suit)"
              stroke="#efc386"
              strokeWidth="1.8"
            />
            <path
              d="M98 62 104 41Q142 56 176 40L150 55 127 51Z"
              fill="#0e0f12"
            />
            <path
              d="M86 71Q144 84 194 71L198 87Q140 101 82 86Z"
              fill="url(#brass)"
            />
            <path d="M170 79 181 76 185 89 174 90Z" fill="#73532a" />
            <path
              d="M49 79Q134 101 231 79C222 105 81 119 49 79Z"
              fill="#121315"
              stroke="#f0c68b"
              strokeWidth="2"
            />
          </g>
        </g>
        <path
          id="forearm"
          stroke="#343538"
          fill="none"
          strokeWidth="30"
          strokeLinecap="round"
        />
        <g id="glove">
          <path
            d="M-5 30h10v48q-5 8-10 0Z"
            fill="url(#brass)"
            stroke="#191513"
            strokeWidth="1.5"
          />
          <path d="M-12 70 14 67 17 80-9 82Z" fill="#dbceb9" stroke="#222" />
          <path
            d="M-13 57Q-17 46-7 46L5 46Q15 46 14 54L13 66Q10 75-6 71L-14 64Z"
            stroke="#26231d"
            strokeWidth="2"
            fill="#faf0d9"
          />
          <path
            d="M-12 54H2M-13 60H2M-11 66H2M11 51Q1 48-3 56"
            fill="none"
            stroke="#8c7558"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <circle cx="9" cy="76" r="3" fill="url(#brass)" />
        </g>
        <g id="lens">
          <circle r="34" stroke="#15120f" strokeWidth="4" fill="#1a1918" />
          <g clipPath="url(#iris)">
            <g id="enlarged">
              <use href="#portrait" />
            </g>
            <circle r="29" fill="#9dd0df" opacity=".12" />
            <path
              d="M-34 8 4-34H15L-28 12ZM-32 22 18-34H21L-28 22Z"
              fill="#fff"
              opacity=".23"
            />
          </g>
          <circle r="31.5" fill="none" stroke="url(#brass)" strokeWidth="5" />
          <path
            d="M-24 -8Q-19 -22 -7 -24"
            stroke="#ffeec5"
            strokeWidth="2"
            fill="none"
          />
          <path
            id="glint"
            d="M24-41 27-24 42-21 27-19 24-2 21-19 6-21 21-24Z"
            fill="#fff5d3"
          />
        </g>
      </svg>
      {!mode && (
        <>
          <div className="word">
            Prospect<b>R</b>
          </div>
          <div className="intro-label">Prospect intelligence</div>
          <button ref={skip} onClick={onDone}>
            Skip intro <kbd>Esc</kbd>
          </button>
        </>
      )}
    </div>
  );
}
