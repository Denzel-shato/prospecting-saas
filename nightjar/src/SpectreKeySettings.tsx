import { useEffect, useState } from "react";

type Status = { configured: boolean; saved: boolean };

export function SpectreKeySettings() {
  const [status, setStatus] = useState<Status | null>(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  useEffect(() => {
    fetch("/api/spectre/key").then(r => { if (!r.ok) throw Error(); return r.json(); })
      .then(setStatus).catch(() => setMessage("Could not load Gemini settings. Confirm the local server is running at 127.0.0.1:8765."))
      .finally(() => setLoading(false));
  }, []);
  async function action(path: string, body?: object) {
    setBusy(true); setMessage("");
    try {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body ?? {}),
      });
      const result = await response.json();
      if (!response.ok) throw Error(typeof result.detail === "string" ? result.detail : "Request failed");
      if (path.endsWith("/test")) setMessage("Text generation succeeded with " + result.model + ".");
      else { setStatus(result); setKey(""); setMessage(path.endsWith("/remove") ? "Saved key removed." : "Gemini key saved on this Mac."); }
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  }
  return <section>
    <h4>Spectre · Gemini connection</h4>
    <p>{status ? (status.saved ? "API key saved privately on this Mac." : status.configured ? "Gemini configured via environment variable." : "No Gemini key configured.") : "Checking local connection…"}</p>
    <label htmlFor="spectre-gemini-key">Gemini API key</label>
    <input id="spectre-gemini-key" type="password" value={key}
      autoComplete="off" spellCheck={false} placeholder="Paste a new Gemini API key"
      onChange={e => setKey(e.target.value)} />
    <div className="options">
      <button className="outline" disabled={busy || !key.trim()}
        onClick={() => action("/api/spectre/key", { api_key: key.trim() })}>Save key</button>
      <button className="outline" disabled={busy}
        onClick={() => action("/api/spectre/key/test")}>Test text chat</button>
      <button className="outline" disabled={busy || !status?.saved}
        onClick={() => { if (confirm("Remove Spectre's saved Gemini key from this Mac?")) action("/api/spectre/key/remove"); }}>Remove saved key</button>
    </div>
    {loading && <p role="status">Loading connection status…</p>}
    {busy && <p role="status">Working on your request…</p>}
    {message && <p role="alert" style={{ padding: "10px 0", overflowWrap: "anywhere" }}>{message}</p>}
    <p>The key is stored outside the project and never returned to the browser. This setting requires the local server.</p>
  </section>;
}
