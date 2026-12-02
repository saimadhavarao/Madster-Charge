import type {Event} from "./protocol";

export function summarize(events:Event[]) {
  const byStep = new Map<string, Event>();
  const rows:Event[] = [];
  for (const event of events) {
    if (event.tool && ["tool.started","tool.completed","tool.failed"].includes(event.type)) {
      const key = [event.trace_id,event.tool,event.attempt ?? 1].join(":");
      if (!byStep.has(key)) rows.push(event);
      byStep.set(key,{...byStep.get(key),...event});
    } else rows.push(event);
  }
  const steps = rows.map(event=>event.tool && ["tool.started","tool.completed","tool.failed"].includes(event.type)
    ? byStep.get([event.trace_id,event.tool,event.attempt ?? 1].join(":")) ?? event : event);
  const usage = events.filter(event=>event.type==="model.usage" && event.source==="provider");
  const sum = usage.reduce((total,event)=>total+(event.estimated_usd ?? 0),0);
  return {steps, input:usage.reduce((n,event)=>n+(event.input ?? 0),0),
    output:usage.reduce((n,event)=>n+(event.output ?? 0),0),
    usageCount:usage.length, priced:usage.filter(event=>event.estimated_usd != null).length, sum,
    duration:events.findLast(event=>event.type==="response.completed")?.elapsed_ms,
    visible:events.find(event=>event.type==="response.first_delta")?.elapsed_ms,
    first:events.find(event=>event.type==="model.first_token")?.elapsed_ms_from_model};
}

export function TraceInspector({events,current,close}:{events:Event[];current?:string;close:()=>void}) {
  const groups = new Map<string,Event[]>();
  for (const event of events) {
    const name = event.trace_id || "connection";
    const group = groups.get(name) ?? [];
    group.push(event);
    groups.set(name,group);
  }
  return <aside className="inspector" aria-label="Execution inspector">
    <div className="drawer-head"><strong>Execution inspector</strong><button aria-label="Close inspector" onClick={close}>×</button></div>
    <div className="timeline">
      {events.length===0 && <p>Start a support turn to see its execution timeline.</p>}
      {[...groups].reverse().map(([id,group])=>{
        const stats = summarize(group);
        return <details key={id} open={id===current || undefined}>
          <summary>{id===current ? "Current turn" : "Trace " + id.slice(0,8)}</summary>
          <p className="trace-metrics">{stats.duration!=null ? `${stats.duration} ms total` : "Total latency unavailable"}
            {stats.visible!=null && ` · ${stats.visible} ms first visible response (server SSE)`}
            {stats.first!=null && ` · ${stats.first} ms model first token`}</p>
          <p className="trace-metrics">{stats.usageCount ? `${stats.input} input / ${stats.output} output tokens reported by provider` : "Provider text usage unavailable"}
            {stats.priced > 0 && ` · $${stats.sum.toFixed(6)} estimated${stats.priced < stats.usageCount ? " (partial)" : ""}`}</p>
          <p className="trace-metrics">Text estimate excludes embeddings, transcription and Realtime audio. Realtime usage appears in playback events when reported.</p>
          {stats.steps.map(event=>{
            const tool = event.tool?.replaceAll("_"," ");
            const stage = event.type==="tool.started"?"running":event.type==="tool.completed"?"completed":event.type==="tool.failed"?"failed":undefined;
            return <details className="trace-step" key={event.id}>
              <summary><span>{stage ? `${tool} · ${stage}${(event.attempt ?? 0)>1 ? ` (attempt ${event.attempt})` : ""}` : event.type.replaceAll("."," ")}</span>
              {event.duration_ms!=null && <small>{event.duration_ms < .1 ? "<0.1" : event.duration_ms} ms</small>}</summary>
              <pre>{JSON.stringify(event,null,2)}</pre>
            </details>;
          })}
        </details>;
      })}
    </div>
  </aside>;
}
