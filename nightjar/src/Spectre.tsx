import { useRef, useState, useEffect } from "react";
import { createPortal } from "react-dom";
import {
  AudioLines,
  Mic,
  MicOff,
  PhoneOff,
  Keyboard,
  ArrowUp,
  Minus,
  X,
  Volume2,
  VolumeX,
} from "lucide-react";
import { Detective } from "./Detective";
import { connected, type State, type Row } from "./store";
import type { Mailbox } from "./Conversations";
import { brief, type Answer } from "./brief";
import "./spectre.css";

export function Launcher({ launch }: { launch: () => void }) {
  return (
    <button className="summon" title="Ask Spectre" onClick={launch}>
      <AudioLines />
      <span>Ask Spectre</span>
    </button>
  );
}
type Listener = {
  lang: string;
  start(): void;
  abort(): void;
  onstart: () => void;
  onend: () => void;
  onerror: (e: { error: string }) => void;
  onresult: (e: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>;
  }) => void;
};
const engine = window as Window & {
  SpeechRecognition?: new () => Listener;
  webkitSpeechRecognition?: new () => Listener;
};
const Recognizer = engine.SpeechRecognition || engine.webkitSpeechRecognition;
type Props = {
  state: State;
  rows: Row[];
  current?: Row;
  page: string;
  motion: boolean;
  host: HTMLElement | null;
  close: () => void;
  navigate: (page: number, row?: Row) => boolean;
};
export function Spectre(props: Props) {
  const latest = useRef(props);
  latest.current = props;
  const [mini, fold] = useState(false),
    [typing, type] = useState(!Recognizer),
    [input, set] = useState(""),
    [mode, status] = useState("Ready"),
    [error, warn] = useState(""),
    [live, active] = useState(false),
    [sound, audio] = useState(true),
    [ai, enable] = useState(false);
  const [log, record] = useState<{ q: string; a: Answer }[]>([]);
  const history = useRef<HTMLDivElement>(null),
    listener = useRef<Listener | null>(null),
    session = useRef(false),
    serial = useRef(0),
    timer = useRef(0),
    muted = useRef(false),
    cloud = useRef(false),
    request = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      session.current = false;
      cancel();
    },
    [],
  );
  useEffect(() => {
    const h = history.current;
    if (h) h.scrollTop = h.scrollHeight;
  }, [log, mini, props.host]);
  function cancel() {
    serial.current++;
    clearTimeout(timer.current);
    request.current?.abort();
    const rec = listener.current;
    listener.current = null;
    rec?.abort();
    window.speechSynthesis?.cancel();
  }
  function stop() {
    session.current = false;
    active(false);
    cancel();
    status("Ready");
  }
  function listen() {
    if (!Recognizer) {
      type(true);
      return;
    }
    cancel();
    warn("");
    session.current = true;
    active(true);
    status("Starting");
    const rec = new Recognizer();
    listener.current = rec;
    rec.lang = "en-GB";
    function fail(message: string) {
      if (listener.current !== rec) return;
      stop();
      warn(message);
      type(true);
    }
    rec.onstart = () => {
      if (listener.current === rec) status("Listening");
    };
    rec.onerror = (e) =>
      fail(
        e.error === "no-speech"
          ? "I didn’t catch that. Tap the mic to try again."
          : "Voice unavailable (" +
              e.error +
              "). Check microphone access or type below.",
      );
    rec.onend = () => fail("Listening ended. Tap the mic to resume.");
    rec.onresult = (e) => {
      if (listener.current !== rec) return;
      const q = e.results[0][0].transcript.trim();
      if (/^(stop|goodbye|stop listening|end call)[.!]?$/i.test(q)) {
        stop();
        return;
      }
      if (q) void ask(q);
      else fail("Try again.");
    };
    try {
      rec.start();
    } catch {
      fail("Couldn’t start your microphone.");
    }
  }
  async function ask(q: string, exact?: Row) {
    q = q.trim();
    if (!q) return;
    cancel();
    const id = serial.current;
    status("Thinking");
    set("");
    warn("");
    const ctrl = new AbortController();
    request.current = ctrl;
    let box: Mailbox | undefined;
    if (connected) {
      const timeout = setTimeout(() => ctrl.abort(), 2200);
      try {
        const res = await fetch("/api/mail", { signal: ctrl.signal });
        if (res.ok) box = await res.json();
      } catch {
      } finally {
        clearTimeout(timeout);
      }
    }
    if (id !== serial.current) return;
    const { rows, state, current, page, navigate } = latest.current;
    const a = exact
      ? ({ row: exact, text: exact.company + ". " + exact.problem } as Answer)
      : brief(q, rows, state, current, page, connected, box);
    if (a.row || a.page !== undefined) {
      if (!navigate(a.page ?? 1, a.row)) {
        a.text = "Finish your open edit or close the dialog first.";
        a.row = undefined;
      }
    }
    if (
      cloud.current &&
      a.page === undefined &&
      !exact &&
      !/^(pull up|open|find|show me|go to|switch to|brief me)|contact|draft|repl(y|ies|ied)|follow.up|outbox|sent|delivery|mailbox|approval|scheduled|activity|pipeline|status|who.*first/i.test(
        q,
      ) &&
      !a.text.startsWith("Finish") &&
      !a.text.startsWith("I couldn") &&
      connected &&
      !a.choices &&
      !a.text.startsWith("I can inspect")
    ) {
      const pending = new AbortController();
      request.current = pending;
      const timeout = setTimeout(() => pending.abort(), 16000);
      try {
        const res = await fetch("/api/spectre", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: pending.signal,
          body: JSON.stringify({
            question: q,
            domain: a.row?.domain || current?.domain || "",
            page,
          }),
        });
        if (!res.ok) throw Error();
        a.text = (await res.json()).answer;
      } catch {
        if (id === serial.current)
          warn("Gemini unavailable. Using local lookup.");
      } finally {
        clearTimeout(timeout);
      }
    }
    if (id !== serial.current) return;
    record((old) => [...old.slice(-11), { q, a }]);
    function resume() {
      if (id !== serial.current) return;
      status("Ready");
      if (session.current) timer.current = window.setTimeout(listen, 350);
    }
    if (session.current && !muted.current && window.speechSynthesis) {
      status("Speaking");
      const u = new SpeechSynthesisUtterance(a.text.slice(0, 900));
      u.lang = "en-GB";
      u.rate = 1.03;
      u.onend = resume;
      u.onerror = () => {
        if (id === serial.current) {
          stop();
          warn("Audio unavailable. Read the answer below.");
        }
      };
      window.speechSynthesis.speak(u);
    } else resume();
  }
  function end() {
    stop();
    props.close();
  }
  const last = log.at(-1);
  const panel = mini ? (
    <button className="sp-mini" onClick={() => fold(false)}>
      <AudioLines />
      Spectre · {mode}
    </button>
  ) : (
    <div
      className={"spectre " + (last ? "answered" : "")}
      role="dialog"
      aria-label="Spectre"
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === "Escape") {
          e.preventDefault();
          end();
        }
      }}
    >
      <div className="sp-bar">
        <strong>SPECTRE / {typing ? "CHAT" : "VOICE"}</strong>
        <button
          title={typing ? "Voice mode" : "Type instead"}
          onClick={() => {
            stop();
            type(!typing);
          }}
        >
          {typing ? <AudioLines /> : <Keyboard />}
        </button>
        <button title="Minimize" onClick={() => fold(true)}>
          <Minus />
        </button>
        <button title="Close Spectre" onClick={end}>
          <X />
        </button>
      </div>
      <div className="sp-stage" data-state={mode}>
        <Detective mode={mode} still={!props.motion} />
        <div className="sp-wave">
          {Array.from({ length: 23 }, (_, i) => (
            <i
              key={i}
              style={{
                animationDelay: -i * 0.156 + "s",
                height: 4 + 14 * Math.sin((i * Math.PI) / 22) ** 2,
              }}
            />
          ))}
        </div>
        <div className="sp-title">{mode}</div>
      </div>
      {!last ? (
        <div className="sp-prompts">
          {(props.current
            ? [
                "Explain this company",
                "Who is their contact?",
                "What are the risks?",
              ]
            : ["Brief me", "Who should I review first?", "Open Outbox"]
          ).map((x) => (
            <button key={x} onClick={() => ask(x)}>
              {x}
            </button>
          ))}
        </div>
      ) : (
        <div className="sp-log" ref={history} aria-live="polite">
          {log.map(({ q, a }, i) => (
            <div key={i}>
              <div className="sp-q">{q}</div>
              <div>{a.text}</div>
              {a.row && (
                <button
                  onClick={() => {
                    if (!props.navigate(1, a.row))
                      warn("Finish your edit first.");
                  }}
                >
                  {a.row.domain} ↗
                </button>
              )}
              {a.choices?.map((r) => (
                <button key={r.domain} onClick={() => ask(r.company, r)}>
                  {r.company}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
      {error && <div role="alert">{error}</div>}
      {typing && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void ask(input);
          }}
        >
          <input
            autoFocus
            aria-label="Ask Spectre"
            placeholder="Ask about a company…"
            maxLength={600}
            value={input}
            onChange={(e) => set(e.target.value)}
          />
          <button title="Ask" disabled={!input.trim()}>
            <ArrowUp />
          </button>
        </form>
      )}
      <div className="sp-controls">
        <button
          title={sound ? "Mute replies" : "Unmute replies"}
          onClick={() => {
            muted.current = sound;
            audio(!sound);
            if (mode === "Speaking") listen();
          }}
        >
          {sound ? <Volume2 /> : <VolumeX />}
        </button>
        <button
          disabled={!Recognizer}
          title={
            mode === "Speaking"
              ? "Interrupt"
              : live
                ? "Pause listening"
                : "Start voice"
          }
          onClick={mode === "Speaking" ? listen : live ? stop : listen}
        >
          {live && mode !== "Speaking" ? <MicOff /> : <Mic />}
        </button>
        <button title="End session" onClick={end}>
          <PhoneOff />
        </button>
      </div>
      <div className="sp-note">
        {mode === "Speaking"
          ? "Tap mic to interrupt"
          : live
            ? "Say “stop listening” to pause"
            : Recognizer
              ? "Tap mic to talk · Browser may process audio online"
              : "Voice input unavailable · Use text"}
      </div>
      {connected && (
        <label className="sp-note">
          <input
            type="checkbox"
            checked={ai}
            onChange={(e) => {
              cloud.current = e.target.checked;
              enable(cloud.current);
            }}
          />{" "}
          Share question + research with Gemini for analysis
        </label>
      )}
    </div>
  );
  return props.host ? createPortal(panel, props.host) : panel;
}
