"use client";

import {Activity, ArrowDownRight, ArrowUp, AudioLines, BatteryCharging, CheckCircle2, ChevronDown, CircleHelp, Gauge, Mic, MicOff, Plus, Radio, Square, Zap} from "lucide-react";
import {useEffect, useRef, useState, type FormEvent} from "react";
import {API, consumeTurn, request, type Event, type Message, type Session, type State} from "./protocol";
import {VoiceCall} from "./voice";
import {TraceInspector} from "./inspector";

const personas = [
  ["plus","Mira Chen · Plus"],
  ["flex","Jules Rivera · Flex"],
  ["fleet","Robin Singh · Fleet"],
  ["expired","Sam Reed · Expired"],
];
const scenarios = [
  {label:"Failed charging",text:"My charging session failed to start.",icon:Zap,detail:"Diagnose a charger fault"},
  {label:"Duplicate billing",text:"I was charged twice for one session.",icon:CircleHelp,detail:"Review a disputed charge"},
  {label:"Find another station",text:"Find an alternative station. I have 8% battery.",icon:BatteryCharging,detail:"Check estimated reachability"},
  {label:"Manage membership",text:"I'd like to cancel my membership.",icon:Gauge,detail:"Review plan and contract options"},
];

export default function Home() {
  const [saved,setSaved] = useState<Session[]>([]);
  const [session,setSession] = useState<Session>();
  const [state,setState] = useState<State>();
  const [profile,setProfile] = useState("plus");
  const [reviewer,setReviewer] = useState("");
  const [requiresReviewer,setRequiresReviewer] = useState(false);
  const [code,setCode] = useState("7164");
  const [input,setInput] = useState("");
  const [messages,setMessages] = useState<Message[]>([]);
  const [events,setEvents] = useState<Event[]>([]);
  const [delta,setDelta] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [drawer,setDrawer] = useState(false);
  const [mode,setMode] = useState("");
  const [voiceState,setVoiceState] = useState("");
  const [voiceText,setVoiceText] = useState("");
  const [muted,setMuted] = useState(false);
  const [switching,setSwitching] = useState(false);
  const abort = useRef<AbortController|null>(null);
  const turnChannel = useRef<"chat"|"voice">("chat");
  const voice = useRef<VoiceCall|null>(null);
  const activeSessionId = useRef<string|undefined>(undefined);
  const canvas = useRef<HTMLCanvasElement>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch(API+"/health").then(r=>r.json()).then(x=>setMode(x.ai_mode)).catch(()=>setError("The support service is offline."));
    try {setSaved(JSON.parse(localStorage.getItem("madster-sessions") || "[]"));} catch {setSaved([]);}
    return () => {abort.current?.abort();voice.current?.close();};
  },[]);
  useEffect(() => {end.current?.scrollIntoView({block:"nearest"});},[messages,delta]);

  function display(data:State) {
    setState(data);setMessages(data.messages);setEvents(data.events);
  }

  async function open(existing?:Session) {
    if (switching || busy) return;
    setSwitching(true);setError("");setVoiceText("");setDelta("");
    voice.current?.close();voice.current=null;setVoiceState("");
    try {
      if (existing) {
        const data = await request("/sessions/"+existing.id,existing);
        activeSessionId.current=existing.id;setSession(existing);setProfile(existing.persona);display(data);
      } else {
        const data = await request("/sessions",undefined,{persona:profile},{"X-Reviewer-Key":reviewer});
        const item:Session = {id:data.id,key:data.key,persona:profile};
        const next = [item,...saved].slice(0,12);
        localStorage.setItem("madster-sessions",JSON.stringify(next));
        setSaved(next);activeSessionId.current=item.id;setSession(item);display(data.state);
      }
    } catch (err) {
      const msg = (err as Error).message;
      setRequiresReviewer(msg.includes("Reviewer"));
      setError(msg);
    } finally {setSwitching(false);}
  }

  async function update(endpoint:string,payload:unknown) {
    const disconnecting = endpoint === "fault" && (payload as {kind?:string})?.kind === "voice_disconnect";
    if (!session || (!disconnecting && busy) || switching) return;
    if (disconnecting) {
      if (turnChannel.current === "voice") abort.current?.abort();
      voice.current?.close("Disconnected");
      setVoiceText("");
    }
    setError("");setSwitching(true);
    try {
      const data = await request("/sessions/"+session.id+"/"+endpoint,session,payload);
      if (disconnecting && data.fault === "voice_disconnect") {
        setVoiceText("");
        setError("Simulated voice disconnection. Text chat is available. Clear the fault to reconnect.");
      }
      display(data);
    }
    catch (err) {setError((err as Error).message);}
    finally {setSwitching(false);}
  }

  async function turn(text:string, channel:"chat"|"voice" = "chat", action?:string) {
    if (!session || abort.current || switching || (!text.trim() && !action)) return;
    const controller = new AbortController();
    abort.current = controller;turnChannel.current=channel;setBusy(true);setError("");setDelta("");
    setMessages(previous=>[...previous,{role:"user",text:text || "Confirm proposed action",channel,turn_id:crypto.randomUUID()}]);
    let finished:{text:string;id:string}|undefined;
    let completed = false;
    try {
      await consumeTurn(session,{message:text,channel,action_id:action},controller.signal,event=>{
        if (event.type === "response.delta") setDelta(old=>old+(event.delta || ""));
        else setEvents(old=>[...old,event]);
        if (event.type === "response.completed" && event.text) {
          completed = true;
          finished = {text:event.text,id:event.trace_id};
        }
        if (event.type === "error") setError(event.message || "Turn unavailable.");
      });
      if (!completed) setError("The turn ended before a reply was completed.");
    } catch (err) {
      if (!controller.signal.aborted) {
        setError((err as Error).message);
        if (channel==="voice" && (err as {status?:number}).status===429) voice.current?.close("Voice turn limit reached");
      }
    } finally {
      try {display(await request("/sessions/"+session.id,session));}
      catch {setError("Couldn't refresh the session. Reopen it from Recent sessions.");}
      setDelta("");setBusy(false);abort.current=null;
    }
    return finished;
  }

  function submit(event:FormEvent) {
    event.preventDefault();
    if (!session || busy || !input.trim()) return;
    const text=input;setInput("");void turn(text);
  }

  function toggleVoice() {
    if (voice.current) {
      voice.current.close();voice.current=null;setMuted(false);setVoiceText("");setVoiceState("");
      if (session) void request("/sessions/"+session.id,session).then(display).catch(()=>{});
      return;
    }
    if (!session || !canvas.current || mode !== "openai") return;
    if (state?.fault === "voice_disconnect") {
      setError("Clear the simulated disconnection fault before reconnecting.");
      return;
    }
    setMuted(false);
    voice.current = new VoiceCall(session,{
      state:label=>{
        setVoiceState(label);
        if (!["Connecting","Investigating","Speaking","Listening","Interrupted"].includes(label)) {
          voice.current=null;
          void request("/sessions/"+session.id,session).then(data=>{
            if (!abort.current && activeSessionId.current===session.id) display(data);
          }).catch(()=>{});
        }
      },
      transcript:setVoiceText,turn:text=>turn(text,"voice"),
      abort:()=>{if(turnChannel.current==="voice") abort.current?.abort();},error:setError,
      recorded:()=>void request("/sessions/"+session.id,session).then(data=>{
        if (!abort.current && activeSessionId.current===session.id) display(data);
      }).catch(()=>{}),
    });
    void voice.current.connect(canvas.current);
  }

  const voiceActive = ["Connecting","Investigating","Speaking","Listening","Interrupted"].includes(voiceState);
  const latest = events.at(-1);
  const currentTrace = busy ? latest?.trace_id || state?.current_trace : state?.current_trace;
  const currentEvents = events.filter(event=>event.trace_id===currentTrace);
  const activeAction = state?.pending && Date.parse(state.pending.expiry) > Date.now() ? state.pending : null;
  const summary = state?.outcome;
  function evidence(items:Event[]) {
    const diagnosis = items.findLast(event=>event.type==="diagnosis");
    const stationEvent = items.findLast(event=>event.type==="stations");
    return <>
      {diagnosis && <section className="case"><h2>{diagnosis.cause}</h2><p>{diagnosis.evidence?.join(" · ")}</p></section>}
      {stationEvent?.stations && <section className="case"><h2>Simulated nearby options</h2>
        {stationEvent.stations.length===0?<p>No compatible options within estimated range.</p>:
          stationEvent.stations.map(station=><div className="station" key={station.id}><div><strong>{station.name}</strong>
            <p>{[station.id===stationEvent.recommended?.id && "Recommended",station.id===stationEvent.nearest?.id && "Nearest",
              station.id===stationEvent.fastest?.id && "Fastest",station.marginal && "Marginal estimate"].filter(Boolean).join(" · ")}</p></div>
            <span>{station.miles} mi · {station.connector} · {station.kw} kW · ${station.cost_20kwh.toFixed(2)} / 20 kWh</span></div>)}
      </section>}
    </>;
  }
  return <div className={"shell "+(drawer?"inspecting":"")}>
    <aside className="sidebar">
      <div className="brand"><span className="mark"><Zap size={21} fill="currentColor"/></span><div>madster<span>charge</span></div></div>
      <div className="side-body">
        <section className="profile">
          <label htmlFor="persona">Demo customer</label>
          <div className="select-wrap"><select id="persona" value={profile} onChange={e=>setProfile(e.target.value)}>
            {personas.map(([id,name])=><option key={id} value={id}>{name}</option>)}
          </select><ChevronDown size={15}/></div>
          {requiresReviewer && <label>Reviewer code<input type="password" value={reviewer} onChange={e=>setReviewer(e.target.value)}/></label>}
          <button className="new" onClick={()=>void open()} disabled={busy||switching}><Plus size={17}/> New session</button>
        </section>
        {state && <section className="account">
          <div className="account-line"><span>{state.customer.name}</span><small>{state.customer.tier}</small></div>
          <div className="account-detail">{state.vehicle.connector} · {state.customer.status} · {state.customer.role}</div>
          {state.verified ? <p className="verified"><CheckCircle2 size={14}/> Verified demo account</p> :
            <form onSubmit={e=>{e.preventDefault();void update("verify",{code});}}>
              <input aria-label="Demo verification code" value={code} onChange={e=>setCode(e.target.value)}/>
              <button disabled={busy||switching}>Verify</button>
            </form>}
        </section>}
        <div className="history">
          <h2>Recent sessions</h2>
          {saved.length===0 && <p>No sessions yet</p>}
          {saved.map(item=><button key={item.id} className={item.id===session?.id?"selected":""}
            onClick={()=>void open(item)} disabled={busy||switching}>
            <Radio size={14}/> {personas.find(([id])=>id===item.persona)?.[1]} <code>{item.id.slice(0,4)}</code>
          </button>)}
        </div>
        {state && <details className="demo-controls">
          <summary>Reviewer controls</summary>
          <label htmlFor="fault">Inject a demo fault</label>
          <select id="fault" value={state.fault} disabled={switching || (busy && turnChannel.current !== "voice")} onChange={e=>void update("fault",{kind:e.target.value})}>
            <option value="">None</option><option value="llm_timeout">Model timeout</option>
            <option value="rate_limit">Provider rate limit</option><option value="reset_failure">Reset failure</option>
            <option value="retrieval_failure">Retrieval offline</option><option value="low_confidence">Low-confidence retrieval</option>
            <option value="voice_disconnect">Voice disconnection</option>
          </select>
          <button disabled={busy||switching} onClick={()=>{voice.current?.close();void update("reset",{});}}>Reset this demo session</button>
        </details>}
      </div>
      <div className="side-foot"><span className="dot"/> Synthetic charging network</div>
    </aside>
    <main>
      <header className="top">
        <div className="top-title"><Radio size={19}/><div><strong>Support workspace</strong><small>{mode==="openai"?"OpenAI mode":mode==="mock"?"Local deterministic mode":"Connecting to service"}</small></div></div>
        <button className={drawer?"active":""} aria-expanded={drawer} onClick={()=>setDrawer(!drawer)}><Activity size={17}/> <span>Inspector</span></button>
      </header>
      <div className="conversation">
        {!messages.length && <section className="welcome">
          <div className="welcome-icon"><BatteryCharging size={32} strokeWidth={1.6}/></div>
          <h1>Charging support</h1>
          <p>{session ? "Ask about a failed charge, an unfamiliar payment, or your next charging stop." :
            "Select a demo customer and start a session to investigate a charging issue."}</p>
          <div className="scenario-grid">{scenarios.map(({label,text,icon:Icon,detail})=>
            <button key={label} disabled={!session||busy} onClick={()=>void turn(text)}>
              <Icon size={19}/><span><strong>{label}</strong><small>{detail}</small></span><ArrowDownRight size={15}/>
            </button>)}</div>
        </section>}
        {messages.length>0 && <div className="message-list">
          {messages.map((message,i)=><div className="history-entry" key={message.turn_id+":"+i}><article key={message.turn_id+":"+i} className={"message "+message.role}>
            <small>{message.role==="user"?"You":"Madster Support"}{message.channel==="voice"?" · Voice":""}</small>
            <div>{message.text}</div>
            {message.citations?.length ? <div className="citations">{message.citations.map(c=>
              <button key={c.id} title={c.clause} onClick={()=>setDrawer(true)}>{c.id} · {c.title}</button>)}</div>:null}
          </article>
          {message.role==="user" && message.turn_id!==currentTrace &&
            events.some(event=>event.trace_id===message.turn_id && ["diagnosis","stations"].includes(event.type)) &&
            <details className="past-evidence"><summary>Previous turn evidence</summary>
              {evidence(events.filter(event=>event.trace_id===message.turn_id))}
            </details>}
          </div>)}
          {delta && <article className="message assistant" aria-live="polite"><small>Madster Support</small><div>{delta}</div></article>}
          {busy && <p className="progress" role="status"><span className="dot"/>{latest?.tool?.replaceAll("_"," ") || "Investigating"}</p>}
          {!busy && evidence(currentEvents)}
          {activeAction && !busy && <section className="case confirmation" aria-label="Pending action">
            <div><h2>{activeAction.label}</h2><p>Simulated action · confirmation required</p></div>
            <button onClick={()=>void turn("","chat",activeAction.id)}>Confirm action</button>
          </section>}
          {summary && !busy && <p className="outcome">Outcome · {summary}</p>}
        </div>}
        <div ref={end}/>
      </div>
      <div className="composer-area">
        {error && <div className="error" role="alert">{error}<button aria-label="Dismiss error" onClick={()=>setError("")}>×</button></div>}
        <div className={"voice-panel "+(voiceState?"":"hidden")}>
          <AudioLines size={20}/><canvas ref={canvas} width={250} height={36} aria-label="Live microphone waveform"/>
          <span>{voiceState}</span>
          <button disabled={!voiceActive} aria-label={muted?"Unmute microphone":"Mute microphone"} onClick={()=>{voice.current?.mute(!muted);setMuted(!muted);}}>
            {muted?<MicOff size={17}/>:<Mic size={17}/>}
          </button>
          {voiceText && <p aria-live="polite">{voiceText}</p>}
        </div>
        <form className="composer" onSubmit={submit}>
          <input aria-label="Support message" placeholder="Ask about your charging session…" value={input}
            onChange={e=>setInput(e.target.value)} maxLength={1500} disabled={!session}/>
          <button type="button" className={voiceActive?"active":""} aria-label={voiceActive?"Disconnect voice":"Connect voice"}
            title={mode==="mock"?"Live voice requires OpenAI mode":"Toggle live voice"} disabled={!session||mode!=="openai"}
            onClick={toggleVoice}>{voiceActive?<MicOff size={18}/>:<Mic size={18}/>}</button>
          {busy?<button className="send" type="button" aria-label="Stop response" onClick={()=>abort.current?.abort()}><Square size={16}/></button>:
            <button className="send" aria-label="Send message" disabled={!session||!input.trim()}><ArrowUp size={19}/></button>}
        </form>
        <p className="footnote">Demo data only. Charging, refunds and station availability are simulated.</p>
      </div>
    </main>
    {drawer && <TraceInspector events={events} current={currentTrace} close={()=>setDrawer(false)}/>}
  </div>;
}
