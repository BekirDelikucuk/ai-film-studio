import { StrictMode, useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { TimelineEditor } from "./timeline";
import "./style.css";

type Project = { name: string; id: string };
type Storyboard = { storyboard_id: string; shots: number; frames: number };
export type Job = {
  job_id: string; state: "accepted" | "running" | "completed" | "failed" | "interrupted";
  completed_frames: number; total_frames: number; error_code: string | null;
  request: { storyboard: string; output: string };
};
type Stream = {
  index: number; codec_type: string; codec_name: string | null;
  width: number | null; height: number | null; average_frame_rate: string | null;
  counted_frame_count: number | null; sample_rate: number | null; channels: number | null;
};
type Media = { path: string; duration_seconds: string | null; file_size_bytes: number | null; streams: Stream[] };
type Entry = { id: string; title: string; kind: string; reference: string; sha256: string; approved: boolean | null };
type Inventory = { items: Entry[]; next_offset: number | null };
type View = "render" | "storyboards" | "characters" | "media" | "timeline";
const views: { id: View; label: string; icon: string }[] = [
  { id: "render", label: "Render desk", icon: "◫" },
  { id: "timeline", label: "Timeline", icon: "≡" },
  { id: "storyboards", label: "Storyboards", icon: "▤" },
  { id: "characters", label: "Characters", icon: "◎" },
  { id: "media", label: "Approved media", icon: "◇" },
];

export async function api<T>(path: string, payload?: object, signal?: AbortSignal, method = "POST"): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/v1${path}`, {
      signal,
      ...(payload ? { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) } : {}),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error("Cannot reach the local Studio API.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.error?.message ?? "The local Studio API is unavailable.");
  return data as T;
}
const failure = (error: unknown) => error instanceof Error ? error.message : "Operation failed.";
const terminal = (state?: Job["state"]) => state === "completed" || state === "failed" || state === "interrupted";
const stateLabel: Record<Job["state"], string> = {
  accepted: "Queued", running: "Rendering", completed: "Complete", failed: "Failed", interrupted: "Interrupted",
};
function Card({ title, detail, children }: { title: string; detail?: string; children: ReactNode }) {
  return <section className="card"><header><h2>{title}</h2>{detail && <p>{detail}</p>}</header>{children}</section>;
}
function Notice({ children }: { children: string }) {
  return children ? <p className="notice" role="alert">{children}</p> : null;
}
function InventoryView({ view }: { view: Exclude<View, "render" | "timeline"> }) {
  const [rows, setRows] = useState<Entry[]>([]);
  const [offset, setOffset] = useState(0);
  const [next, setNext] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api<Inventory>(`/inventory/${view}?offset=${offset}`, undefined, controller.signal).then(
      (value) => { setRows(value.items); setNext(value.next_offset); setLoading(false); },
      (reason: unknown) => { if (!controller.signal.aborted) { setError(failure(reason)); setLoading(false); } },
    );
    return () => controller.abort();
  }, [view, offset]);
  return <Card title={views.find(item => item.id === view)!.label}>
    <Notice>{error}</Notice>
    {loading ? <p role="status" className="muted">Loading local records…</p> :
      !error && (rows.length ? <>
        <div className="inventory">{rows.map(row => <article key={row.id}>
          <div><h3>{row.title}</h3><code>{row.reference}</code></div>
          <span className="pill">{row.approved === null ? row.kind : row.approved ? "Approved" : "Draft"}</span>
        </article>)}</div>
        <div className="actions">
          {offset > 0 && <button className="secondary" onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>}
          {next !== null && <button className="secondary" onClick={() => setOffset(next)}>Next</button>}
        </div>
      </> : <p className="empty">No records in this project.</p>)}
  </Card>;
}
function RenderDesk({ project }: { project: Project }) {
  const key = `studio-render:${project.id}`;
  const [story, setStory] = useState("storyboard.json");
  const [output, setOutput] = useState("episode.mp4");
  const [summary, setSummary] = useState<Storyboard | null>(null);
  const [jobId, setJobId] = useState(() => localStorage.getItem(key));
  const [job, setJob] = useState<Job | null>(null);
  const [mediaPath, setMediaPath] = useState("");
  const [media, setMedia] = useState<Media | null>(null);
  const [validationError, setValidationError] = useState("");
  const [renderError, setRenderError] = useState("");
  const [statusError, setStatusError] = useState("");
  const [mediaError, setMediaError] = useState("");
  const [pending, setPending] = useState<"validate" | "submit" | "inspect" | null>(null);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    if (!jobId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    const poll = async () => {
      try {
        const data = await api<Job>(`/render-jobs/${encodeURIComponent(jobId)}`, undefined, controller.signal);
        if (controller.signal.aborted) return;
        setJob(data);
        setStatusError("");
        if (data.state === "completed") setMediaPath(`output/${data.request.output.replaceAll("\\", "/")}`);
        if (!terminal(data.state)) timer = window.setTimeout(poll, 1000);
      } catch (error) {
        if (!controller.signal.aborted) setStatusError(failure(error));
      }
    };
    void poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [jobId, refresh]);

  async function validate() {
    setPending("validate"); setSummary(null); setValidationError("");
    try { setSummary(await api<Storyboard>("/storyboards/validate", { path: story })); }
    catch (error) { setValidationError(failure(error)); }
    finally { setPending(null); }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending("submit"); setRenderError(""); setStatusError("");
    try {
      const accepted = await api<Job>("/render-jobs", { storyboard: story, output });
      localStorage.setItem(key, accepted.job_id);
      setJob(accepted); setJobId(accepted.job_id); setMedia(null);
    } catch (error) { setRenderError(failure(error)); }
    finally { setPending(null); }
  }
  async function inspect(event: FormEvent) {
    event.preventDefault();
    setPending("inspect"); setMediaError(""); setMedia(null);
    try { setMedia(await api<Media>("/media/inspect", { path: mediaPath })); }
    catch (error) { setMediaError(failure(error)); }
    finally { setPending(null); }
  }
  const ongoing = job && !terminal(job.state);
  return <div className="workspace-grid">
    <Card title="Render setup" detail="Choose a storyboard and an MP4 filename for this project.">
      <form onSubmit={submit}>
        <label htmlFor="story">Storyboard path</label>
        <input id="story" value={story} required maxLength={512} onChange={e => {setStory(e.target.value); setSummary(null);}} />
        <button type="button" className="secondary" disabled={pending !== null || !story.trim()} onClick={validate}>{pending === "validate" ? "Validating…" : "Validate storyboard"}</button>
        <Notice>{validationError}</Notice>
        {summary && <div className="metrics" role="status"><span><b>{summary.shots}</b> shots</span><span><b>{summary.frames.toLocaleString()}</b> frames</span><code>{summary.storyboard_id}</code></div>}
        <label htmlFor="output">Output filename</label>
        <input id="output" value={output} required maxLength={512} onChange={e => setOutput(e.target.value)} />
        <button type="submit" disabled={pending !== null || Boolean(ongoing)}>{pending === "submit" ? "Submitting…" : "Start render"}</button>
        <Notice>{renderError}</Notice>
      </form>
    </Card>
    <Card title="Render activity">
      <Notice>{statusError}</Notice>
      {statusError && <button className="secondary" onClick={() => setRefresh(value => value + 1)}>Retry status</button>}
      {job ? <>
        <div className="job-heading"><h3>{job.request.output}</h3><span className={`pill ${job.state}`}>{stateLabel[job.state]}</span></div>
        <progress aria-label="Render progress" value={job.completed_frames} max={job.total_frames} />
        <div className="job-meta"><span>{job.completed_frames.toLocaleString()} / {job.total_frames.toLocaleString()} frames</span><code>{job.job_id}</code></div>
        {job.error_code && <Notice>{({
          render_interrupted: "Rendering was interrupted. The job record has been retained.",
          output_exists: "The output already exists.",
          tools_unavailable: "Required local media tools are unavailable.",
        } as Record<string, string>)[job.error_code] ?? "The render failed. Check the local renderer logs."}</Notice>}
      </> : !statusError && <div className="empty"><strong>{jobId ? "Loading render status…" : "No render job yet"}</strong><p>Progress appears here after submission.</p></div>}
    </Card>
    <div className="full"><Card title="Media inspection">
      <form onSubmit={inspect} className="inspect-form">
        <div><label htmlFor="media">Project-relative media path</label><input id="media" placeholder="output/episode.mp4" value={mediaPath} required maxLength={512} onChange={e => setMediaPath(e.target.value)} /></div>
        <button className="secondary" disabled={pending !== null}>{pending === "inspect" ? "Inspecting…" : "Inspect media"}</button>
      </form>
      <Notice>{mediaError}</Notice>
      {media && <div className="media-result"><h3>{media.path}</h3>
        <p className="muted">{media.duration_seconds !== null ? `${Number(media.duration_seconds).toFixed(2)} s` : ""}</p>
        <div className="streams">{media.streams.map(stream => <div key={stream.index}>
          <b>{stream.codec_type} · {stream.codec_name ?? "unknown codec"}</b>
          {stream.width && <span>{stream.width} × {stream.height} · {stream.average_frame_rate ?? "—"} fps</span>}
          {stream.counted_frame_count !== null && <span>{stream.counted_frame_count.toLocaleString()} counted frames</span>}
          {stream.sample_rate && <span>{stream.sample_rate.toLocaleString()} Hz · {stream.channels} channels</span>}
        </div>)}</div>
      </div>}
    </Card></div>
  </div>;
}
function App() {
  const [view, setView] = useState<View>("render");
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api<Project>("/project", undefined, controller.signal).then(
      setProject, (reason: unknown) => { if (!controller.signal.aborted) setError(failure(reason)); },
    );
    return () => controller.abort();
  }, [refresh]);
  return <div className="layout">
    <aside className="rail">
      <div className="brand"><span aria-hidden="true" className="logo">▰</span><span>AI Film Studio<small>Local workstation</small></span></div>
      <nav aria-label="Studio sections">{views.map(item => <button key={item.id} aria-current={view === item.id ? "page" : undefined} onClick={() => setView(item.id)}><span aria-hidden="true">{item.icon}</span>{item.label}</button>)}</nav>
      <div className="project"><span>Active project</span><strong>{project?.name ?? "—"}</strong></div>
    </aside>
    <main id="main">
      <div className="page-head"><h1>{views.find(item => item.id === view)!.label}</h1>{project && <span className="connection"><i /> Local project connected</span>}</div>
      {error ? <section className="card"><Notice>{error}</Notice><button className="secondary" onClick={() => setRefresh(value => value + 1)}>Reconnect</button></section> :
        !project ? <p className="muted" role="status">Connecting to the local project…</p> :
        view === "render" ? <RenderDesk key={project.id} project={project} /> :
        view === "timeline" ? <TimelineEditor key={project.id} projectId={project.id} request={api} /> :
        <InventoryView key={view} view={view} />}
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
