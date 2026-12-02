export type Session = {id:string;key:string;persona:string};
export type Citation = {id:string;title:string;clause:string;version:string;score:number};
export type Message = {role:"user"|"assistant";text:string;channel:"chat"|"voice";turn_id:string;citations?:Citation[]};
export type Action = {id:string;kind:string;label:string;expiry:string;status?:string;trace_id?:string};
export type Station = {id:string;name:string;miles:number;kw:number;connector:string;cost_20kwh:number;marginal?:boolean;headroom?:number};
export type Event = {id:string;type:string;trace_id:string;elapsed_ms:number;tool?:string;workflow?:string;
  message?:string;text?:string;delta?:string;citations?:Citation[];action?:Action;
  stations?:Station[];recommended?:Station|null;nearest?:Station|null;fastest?:Station|null;
  attempt?:number;input?:number;output?:number;source?:string;estimated_usd?:number|null;elapsed_ms_from_model?:number;cause?:string;evidence?:string[];outcome?:string;duration_ms?:number};
export type State = {verified:boolean;customer:{name:string;tier:string;status:string;role:string};
  vehicle:{connector:string;range_mi:number};charge:{id:string;started:boolean};pending:Action|null;
  messages:Message[];events:Event[];current_trace?:string;outcome:string|null;fault:string};
export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function request(path:string, session?:Session, payload?:unknown, extra?:Record<string,string>) {
  const response = await fetch(API + path, {
    method: payload === undefined ? "GET" : "POST",
    headers: { ...(session ? {"X-Demo-Key":session.key} : {}),
      ...(payload === undefined ? {} : {"Content-Type":"application/json"}), ...extra },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "The service could not complete this request.");
  }
  return response.json();
}

export async function consumeTurn(session:Session, payload:unknown, signal:AbortSignal, handle:(event:Event)=>void) {
  const response = await fetch(API + "/sessions/" + session.id + "/turn", {
    method:"POST", headers:{"Content-Type":"application/json","X-Demo-Key":session.key},
    body:JSON.stringify(payload), signal,
  });
  if (!response.ok || !response.body) {
    const error = await response.json().catch(() => ({}));
    const message=typeof error.detail === "string" ? error.detail : "The stream could not start.";
    throw Object.assign(new Error(message), {status:response.status});
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const seen = new Set<string>();
  let buffer = "";
  try {
    for (;;) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value,{stream:true});
      let end = buffer.indexOf("\n\n");
      while (end !== -1) {
        const line = buffer.slice(0,end).split("\n").find((item) => item.startsWith("data: "));
        buffer = buffer.slice(end+2);
        if (line) {
          const event:Event = JSON.parse(line.slice(6));
          if (!seen.has(event.id)) {
            seen.add(event.id);
            handle(event);
          }
        }
        end = buffer.indexOf("\n\n");
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
