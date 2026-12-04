import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Job } from "./main";

type Shot = { shot_id: string; duration_frames: number; image_approval_id: string };
type Audio = { approval_id: string; shot_id: string | null; start_frame: number; gain_db: number };
type AudioOption = { approval_id: string; shot_id: string | null; role: string; duration_frames: number };
type Edit = { shots: Shot[]; audio: Audio[] };
type Draft = {
  version: { draft_id: string; source_revision_id: string; source_sha256: string; parent_sha256: string | null; edit: Edit };
  version_sha256: string; starts: Record<string, number>; total_frames: number;
};
type Candidate = { candidate_id: string; shot_id: string; image_sha256: string };
type Request = <T>(path: string, payload?: object, signal?: AbortSignal, method?: string) => Promise<T>;
const message = (error: unknown) => error instanceof Error ? error.message : "Timeline operation failed.";

export function TimelineEditor({ projectId, request }: { projectId: string; request: Request }) {
  const key = `studio-timeline:${projectId}`;
  const [draftId, setDraftId] = useState(() => localStorage.getItem(key) ?? "");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [edit, setEdit] = useState<Edit | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [candidate, setCandidate] = useState<Candidate | null>(null);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const [revision, setRevision] = useState("");
  const [digest, setDigest] = useState("");
  const [exportId, setExportId] = useState("");
  const [audioPlan, setAudioPlan] = useState("");
  const [audioId, setAudioId] = useState("");
  const [audioOptions, setAudioOptions] = useState<AudioOption[]>([]);
  const [reload, setReload] = useState(0);
  const url = draft ? `/timelines/${draft.version.draft_id}` : "";
  const storage = draft ? `${key}:preview:${draft.version_sha256}` : "";
  const versionDigest = draft?.version_sha256;
  const saved = draft !== null && JSON.stringify(draft.version.edit) === JSON.stringify(edit);

  useEffect(() => {
    const remembered = localStorage.getItem(key);
    if (!remembered) return;
    const controller = new AbortController();
    request<Draft>(`/timelines/${remembered}`, undefined, controller.signal).then(value => {
      if (!controller.signal.aborted) apply(value);
    }, error => { if (!controller.signal.aborted) setError(message(error)); });
    return () => controller.abort();
  }, [key, reload, request]);

  useEffect(() => {
    setAudioId("");
    setAudioOptions([]);
    if (!versionDigest) return;
    const ctrl = new AbortController();
    request<AudioOption[]>(`${url}/audio-options?version_sha256=${versionDigest}`, undefined, ctrl.signal)
      .then(options => { if (!ctrl.signal.aborted) setAudioOptions(options); },
        error => { if (!ctrl.signal.aborted) setError(message(error)); });
    return () => ctrl.abort();
  }, [url, versionDigest, request]);

  useEffect(() => {
    if (!jobId) return;
    const ctrl = new AbortController();
    let timer: number | undefined;
    async function poll() {
      try {
        const value = await request<Job>(`/render-jobs/${jobId}`, undefined, ctrl.signal);
        if (ctrl.signal.aborted) return;
        setJob(value);
        if (value.state === "accepted" || value.state === "running") timer = window.setTimeout(poll, 1000);
      } catch (error) { if (!ctrl.signal.aborted) setError(message(error)); }
    }
    void poll();
    return () => { ctrl.abort(); window.clearTimeout(timer); };
  }, [jobId, request]);

  function apply(value: Draft) {
    setDraft(value); setEdit(value.version.edit); setDraftId(value.version.draft_id);
    localStorage.setItem(key, value.version.draft_id);
    setJob(null); setJobId(localStorage.getItem(`${key}:preview:${value.version_sha256}`));
    setSelected(value.version.edit.shots[0].shot_id); setCandidate(null);
  }
  async function run(label: string, action: () => Promise<void>) {
    setBusy(label); setError(""); setNote("");
    try { await action(); }
    catch (error) { setError(message(error)); }
    finally { setBusy(""); }
  }
  function move(index: number, position: number) {
    if (!edit) return;
    const shots = [...edit.shots];
    [shots[index], shots[position]] = [shots[position], shots[index]];
    setEdit({...edit, shots});
  }
  const total = edit?.shots.reduce((sum, shot) => sum + shot.duration_frames, 0) ?? 0;
  let frame = 0;

  return <div className="workspace-grid timeline-workspace">
    <section className="card full">
      <header><h2>Timeline draft</h2><p>Start from an approved storyboard and image export, or open a saved draft.</p></header>
      <form className="timeline-open" onSubmit={(event: FormEvent) => {
        event.preventDefault();
        void run("Open", async () => apply(await request<Draft>(`/timelines/${encodeURIComponent(draftId.trim())}`)));
      }}>
        <div><label htmlFor="draft-id">Saved draft ID</label><input id="draft-id" value={draftId} onChange={event => setDraftId(event.target.value)} required /></div>
        <button className="secondary" disabled={Boolean(busy)}>Open draft</button>
      </form>
      <details>
        <summary>Create from production assets</summary>
        <form className="timeline-create" onSubmit={event => {
          event.preventDefault();
          void run("Create", async () => apply(await request<Draft>("/timelines", {
            source_revision_id: revision.trim(), source_sha256: digest.trim(), image_export_id: exportId.trim(),
            audio_plan_sha256: audioPlan.trim() || null,
          })));
        }}>
          <div><label htmlFor="revision">Creative revision ID</label><input id="revision" value={revision} onChange={e => setRevision(e.target.value)} required /></div>
          <div><label htmlFor="digest">Creative content SHA-256</label><input id="digest" value={digest} onChange={e => setDigest(e.target.value)} required /></div>
          <div><label htmlFor="export">Image export ID</label><input id="export" value={exportId} onChange={e => setExportId(e.target.value)} required /></div>
          <div><label htmlFor="audio-plan">Audio plan SHA-256 (optional)</label><input id="audio-plan" value={audioPlan} onChange={e => setAudioPlan(e.target.value)} /></div>
          <button disabled={Boolean(busy)}>Create draft</button>
        </form>
      </details>
      {busy && <p role="status" className="muted">{busy} in progress…</p>}
      {error && <p role="alert" className="notice">{error}</p>}
      {note && <p role="status" className="muted">{note}</p>}
    </section>
    {draft && edit && <>
      <section className="card full">
        <header className="timeline-heading"><div><h2>Shot order</h2><p>{total} frames · {(total / 24).toFixed(2)} s at 24 fps</p></div><span className="pill">{saved ? "Saved version" : "Unsaved changes"}</span></header>
        <div className="shot-strip" aria-hidden="true">{edit.shots.map(shot => <span key={shot.shot_id} style={{ flexGrow: Math.max(1, shot.duration_frames) }}>{shot.shot_id}</span>)}</div>
        <ol className="timeline-shots">{edit.shots.map((shot, index) => {
          const start = frame; frame += shot.duration_frames;
          return <li key={shot.shot_id}>
            <div><strong>{shot.shot_id}</strong><small>Frames {start}–{frame} · end exclusive</small><small>Image approval <code>{shot.image_approval_id}</code></small></div>
            <div><label htmlFor={`duration-${shot.shot_id}`}>Duration (frames)</label>
              <input id={`duration-${shot.shot_id}`} type="number" min="1" max="2880" value={shot.duration_frames}
                onChange={e => setEdit({...edit, shots: edit.shots.map(item => item.shot_id === shot.shot_id ? {...item, duration_frames: Number(e.target.value)} : item)})} /></div>
            <div className="actions">
              <button className="secondary" aria-label={`Move ${shot.shot_id} earlier`} disabled={index === 0} onClick={() => move(index, index - 1)}>Earlier</button>
              <button className="secondary" aria-label={`Move ${shot.shot_id} later`} disabled={index === edit.shots.length - 1} onClick={() => move(index, index + 1)}>Later</button>
            </div>
          </li>;
        })}</ol>
        <div className="actions">
          <button disabled={Boolean(busy) || saved} onClick={() => void run("Save", async () => {
            apply(await request<Draft>(url, {base_sha256:draft.version_sha256, edit}, undefined, "PUT"));
            setNote("Timeline saved.");
          })}>Save timeline</button>
          <button className="secondary" disabled={Boolean(busy)} onClick={() => setReload(value => value+1)}>Reload saved version</button>
        </div>
      </section>
      <section className="card">
        <header><h2>Audio placement</h2><p>Dialogue offsets follow their shot. Other clips use absolute frame positions.</p></header>
        {edit.audio.map((clip, index) => <div className="timeline-audio" key={clip.approval_id}>
          <div><strong>{clip.shot_id ?? "Absolute"}</strong><code>{clip.approval_id}</code></div>
          <div><label htmlFor={`audio-${index}`}>Start frame</label><input id={`audio-${index}`} type="number" min="0" max="2879" value={clip.start_frame} onChange={e => setEdit({...edit,audio:edit.audio.map((entry,i)=>i===index?{...entry,start_frame:Number(e.target.value)}:entry)})}/></div>
          <button className="secondary" aria-label={`Remove audio ${clip.approval_id}`} onClick={() => setEdit({...edit, audio:edit.audio.filter(entry=>entry.approval_id!==clip.approval_id)})}>Remove</button>
        </div>)}
        <form onSubmit={event => {
          event.preventDefault();
          const option = audioOptions.find(item => item.approval_id === audioId);
          if (!option || edit.audio.some(clip => clip.approval_id === audioId)) return;
          setEdit({...edit,audio:[...edit.audio,{approval_id:option.approval_id,shot_id:option.shot_id,start_frame:0,gain_db:0}]});
          setAudioId("");
        }}>
          <label htmlFor="audio-add">Approved audio</label>
          <select id="audio-add" required value={audioId} onChange={e=>setAudioId(e.target.value)}>
            <option value="">Choose approved audio</option>
            {audioOptions.filter(option => !edit.audio.some(clip => clip.approval_id === option.approval_id)).map(option =>
              <option key={option.approval_id} value={option.approval_id}>{option.approval_id} · {option.role} · {option.shot_id ?? "Absolute"} · {option.duration_frames} frames</option>
            )}
          </select>
          <button className="secondary" disabled={!audioId}>Add placement</button>
        </form>
      </section>
      <section className="card">
        <header><h2>Local preview</h2><p>Render the saved version with its current image and audio placements.</p></header>
        <button disabled={!saved || Boolean(busy) || job?.state==="running" || job?.state==="accepted"} onClick={() => void run("Preview", async () => {
          const started = await request<Job>(`${url}/previews`, {version_sha256:draft.version_sha256});
          localStorage.setItem(storage, started.job_id);setJob(started);setJobId(started.job_id);
        })}>Render preview</button>
        {job && <div className="timeline-preview" role="status"><p>{job.state} · {job.completed_frames} / {job.total_frames} frames</p>
          {job.state === "completed" && <><video controls preload="metadata" src={`/v1${url}/previews/${job.job_id}/video?version_sha256=${draft.version_sha256}`} />
            <a href={`/v1${url}/previews/${job.job_id}/captions?version_sha256=${draft.version_sha256}`}>Download captions</a></>}
          {job.error_code && <p>{job.error_code.replaceAll("_", " ")}</p>}
        </div>}
      </section>
      <section className="card full">
        <header><h2>Shot alternate</h2><p>Generate an alternate from the approved source shot and review it before changing the draft.</p></header>
        <label htmlFor="regenerate-shot">Source shot</label>
        <select id="regenerate-shot" value={selected} onChange={e=>{setSelected(e.target.value);setCandidate(null);}}>
          {edit.shots.map(shot=><option key={shot.shot_id}>{shot.shot_id}</option>)}
        </select>
        <div className="actions"><button className="secondary" disabled={Boolean(busy) || !saved} onClick={() => void run("Image generation", async () => {
          const pendingKey = `${key}:alternate:${draft.version_sha256}:${selected}`;
          const pending = localStorage.getItem(pendingKey);
          const operation = pending ? JSON.parse(pending) as {id:string;seed:number} : {
            id: `timeline-image-${crypto.randomUUID().replaceAll("-", "")}`,
            seed: Math.floor(Math.random()*2**31),
          };
          localStorage.setItem(pendingKey, JSON.stringify(operation));
          setCandidate(await request<Candidate>(`${url}/regenerations`, {
            version_sha256:draft.version_sha256, shot_id:selected, operation_id:operation.id, seed:operation.seed,
          }));
          localStorage.removeItem(pendingKey);
        })}>Generate alternate</button></div>
        {candidate && <div className="timeline-preview">
          <img alt={`Alternate candidate for ${candidate.shot_id}`} src={`/v1${url}/candidates/${candidate.candidate_id}?version_sha256=${draft.version_sha256}`}/>
          <button disabled={Boolean(busy)} onClick={() => void run("Image approval", async () => {
            const approved = await request<{approval_id:string}>(`${url}/image-approvals`, {
              version_sha256:draft.version_sha256, candidate_id:candidate.candidate_id,
              image_sha256:candidate.image_sha256, confirm:true,
            });
            setEdit({...edit, shots:edit.shots.map(shot=>shot.shot_id===candidate.shot_id?{...shot,image_approval_id:approved.approval_id}:shot)});
            setCandidate(null);setNote("Alternate selected. Save the draft to keep it.");
          })}>Approve and select</button>
        </div>}
      </section>
    </>}
  </div>;
}
