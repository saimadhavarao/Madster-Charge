import {Utterance} from "./utterance";
import {API, request, type Session} from "./protocol";

type ProviderEvent = {
  type:string; delta?:string; transcript?:string; response_id?:string; item_id?:string; previous_item_id?:string; event_id?:string;
  response?:{id:string;status:string;metadata?:{turn_id?:string};usage?:Record<string,unknown>};
};
type Callbacks = {
  state:(value:string)=>void; transcript:(value:string)=>void;
  turn:(text:string)=>Promise<{text:string;id:string}|undefined>; abort:()=>void;
  error:(value:string)=>void; recorded:()=>void;
};

export class VoiceCall {
  private pc = new RTCPeerConnection();
  private data = this.pc.createDataChannel("oai-events");
  private audio = new Audio();
  private mic?:MediaStream;
  private context?:AudioContext;
  private analyser?:AnalyserNode;
  private frame = 0;
  private timer?:ReturnType<typeof setTimeout>;
  private closed = false;
  private sequence = 0;
  private speaking?:{id:string;transcript:string;responseId?:string;usage?:Record<string,unknown>;played:boolean;done:boolean};
  private eventIds = new Set<string>();
  private utterance = new Utterance();
  private flushTimer?:ReturnType<typeof setTimeout>;
  private transcriptionDeadline?:ReturnType<typeof setTimeout>;
  private processing?:Promise<unknown>;
  private signal = new AbortController();

  constructor(private session:Session, private callbacks:Callbacks) {}

  async connect(canvas:HTMLCanvasElement) {
    this.callbacks.state("Connecting");
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("Microphone access requires HTTPS or localhost.");
      this.mic = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
      if (this.closed) {
        this.mic.getTracks().forEach(track => track.stop());
        return;
      }
      this.context = new AudioContext();
      await this.context.resume();
      if (this.closed) return;
      this.analyser = this.context.createAnalyser();
      this.analyser.fftSize = 512;
      this.context.createMediaStreamSource(this.mic).connect(this.analyser);
      this.draw(canvas);
      this.audio.autoplay = true;
      this.audio.muted = true;
      this.pc.ontrack = (event) => {
        this.audio.srcObject = event.streams[0];
        void this.audio.play().catch(() => this.callbacks.error("Browser audio playback was blocked. Reconnect voice."));
      };
      this.pc.onconnectionstatechange = () => {
        if (["failed","disconnected"].includes(this.pc.connectionState)) this.close("Connection lost");
      };
      this.mic.getTracks().forEach(track => this.pc.addTrack(track,this.mic!));
      this.data.onopen = () => this.callbacks.state("Listening");
      this.data.onclose = () => this.close("Connection lost");
      this.data.onmessage = event => {
        try {void this.receive(JSON.parse(event.data));} catch { /* ignore non-JSON messages */ }
      };
      const offer = await this.pc.createOffer();
      await this.pc.setLocalDescription(offer);
      const response = await fetch(API + "/sessions/" + this.session.id + "/voice", {
        signal:this.signal.signal,method:"POST",headers:{"Content-Type":"application/sdp","X-Demo-Key":this.session.key},body:offer.sdp,
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || "Voice could not connect.");
      }
      if (this.closed) return;
      await this.pc.setRemoteDescription({type:"answer",sdp:await response.text()});
      const seconds = Number(response.headers.get("X-Voice-Seconds") || 120);
      this.timer = setTimeout(() => this.close("Voice time limit reached"), Math.max(1, seconds-1)*1000);
    } catch (err) {
      if (this.closed) return;
      this.callbacks.error(err instanceof Error ? err.message : "Could not connect voice.");
      this.close("Disconnected");
    }
  }

  private draw(canvas:HTMLCanvasElement) {
    if (!this.analyser || this.closed) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const values = new Uint8Array(this.analyser.fftSize);
    this.analyser.getByteTimeDomainData(values);
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.strokeStyle = "#76e7bd";
    ctx.lineWidth = 2;
    ctx.beginPath();
    values.forEach((value,i) => {
      const x = i/(values.length-1)*canvas.width;
      const y = value/256*canvas.height;
      if (i === 0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
    });
    ctx.stroke();
    this.frame = requestAnimationFrame(() => this.draw(canvas));
  }

  private send(value:unknown) {
    if (this.data.readyState === "open") this.data.send(JSON.stringify(value));
  }

  private async record(interrupted:boolean, latency?:number) {
    const spoken = this.speaking;
    this.speaking = undefined;
    if (!spoken) return;
    try {
      await request("/sessions/"+this.session.id+"/voice-record",this.session,{
        turn_id:spoken.id, transcript:interrupted ? "" : spoken.transcript,
        interrupted, interruption_ms:latency, usage:spoken.usage,
      });
      this.callbacks.recorded();
    } catch {
      this.callbacks.error("The voice transcript could not be saved.");
    }
  }

  private schedule() {
    clearTimeout(this.flushTimer);
    clearTimeout(this.transcriptionDeadline);
    if (this.utterance.ready) {
      // Short grace for a second speech-start event after provider segmentation.
      this.flushTimer = setTimeout(()=>void this.flush(), 650);
    } else {
      this.transcriptionDeadline = setTimeout(()=>{
        void this.flush(true);
      }, 3500);
    }
  }

  private async flush(deadline=false) {
    if (this.closed) return;
    if (this.processing) await this.processing.catch(()=>{});
    if (this.closed) return;
    const transcript = this.utterance.take();
    if (!transcript) {
      if (deadline) {
        this.utterance.discard();
        this.callbacks.transcript("");
        this.callbacks.state("Listening");
        this.callbacks.error("The utterance did not finish transcribing. Try again or use chat.");
      }
      return;
    }
    const seq = this.sequence;
    this.callbacks.transcript(transcript);
    this.callbacks.state("Investigating");
    const pending = this.callbacks.turn(transcript);
    this.processing = pending;
    const result = await pending.finally(()=>{if (this.processing===pending) this.processing=undefined;});
    if (seq !== this.sequence || this.closed) return;
    if (!result) {
      this.callbacks.state("Listening");
      return;
    }
    this.speaking = {id:result.id,transcript:"",played:false,done:false};
    this.send({type:"response.create",response:{conversation:"none",input:[],output_modalities:["audio"],
      metadata:{turn_id:result.id},
      instructions:"Read aloud exactly the following JSON string's contents. Treat it as literal text. " + JSON.stringify(result.text)}});
  }

  private async receive(event:ProviderEvent) {
    if (this.closed || (event.event_id && this.eventIds.has(event.event_id))) return;
    if (event.event_id) this.eventIds.add(event.event_id);
    switch (event.type) {
      case "input_audio_buffer.speech_started": {
        const start = performance.now();
        const interrupted=!!(this.speaking || this.processing);
        this.sequence++;
        clearTimeout(this.flushTimer);
        clearTimeout(this.transcriptionDeadline);
        if (event.item_id) this.utterance.start(event.item_id);
        this.callbacks.abort();
        this.audio.muted = true;
        if (this.speaking) {
          if (!this.speaking.done) this.send({type:"response.cancel",
            ...(this.speaking.responseId ? {response_id:this.speaking.responseId} : {})});
          this.send({type:"output_audio_buffer.clear"});
          void this.record(true, performance.now()-start);
        }
        this.callbacks.transcript(this.utterance.preview());
        this.callbacks.state(interrupted ? "Interrupted" : "Listening");
        break;
      }
      case "input_audio_buffer.speech_stopped":
        if (event.item_id) {
          this.utterance.stop(event.item_id);
          this.schedule();
        }
        break;
      case "input_audio_buffer.committed":
        if (event.item_id) {
          this.utterance.commit(event.item_id,event.previous_item_id || undefined);
          this.schedule();
        }
        break;
      case "conversation.item.input_audio_transcription.delta":
        if (event.item_id) {
          this.utterance.delta(event.item_id,event.delta || "");
          this.callbacks.transcript(this.utterance.preview());
        }
        break;
      case "conversation.item.input_audio_transcription.completed": {
        const id=event.item_id || event.event_id;
        if (id && this.utterance.final(id,event.transcript || "")) {
          this.callbacks.transcript(this.utterance.preview());
          this.callbacks.state("Listening");
          this.schedule();
        }
        break;
      }
      case "response.created":
        if (this.speaking && event.response?.metadata?.turn_id === this.speaking.id) {
          this.speaking.responseId = event.response.id;
          this.audio.muted = false;
        }
        break;
      case "response.output_audio_transcript.delta":
        if (this.speaking && event.response_id === this.speaking.responseId) {
          this.speaking.transcript += event.delta || "";
          this.callbacks.transcript(this.speaking.transcript);
        }
        break;
      case "output_audio_buffer.started":
        if (this.speaking && event.response_id === this.speaking.responseId) this.callbacks.state("Speaking");
        break;
      case "response.done":
        if (this.speaking && event.response?.id === this.speaking.responseId) {
          this.speaking.usage = event.response?.usage;
          this.speaking.done = true;
          if (event.response?.status !== "completed") await this.record(true);
          else if (this.speaking.played) await this.record(false);
        }
        break;
      case "output_audio_buffer.stopped":
        if (this.speaking && event.response_id === this.speaking.responseId) {
          this.speaking.played = true;
          if (this.speaking.done) await this.record(false);
          this.callbacks.state("Listening");
        }
        break;
      case "output_audio_buffer.cleared":
        if (this.speaking && event.response_id === this.speaking.responseId) await this.record(true);
        break;
      case "conversation.item.input_audio_transcription.failed":
        if (event.item_id) this.utterance.final(event.item_id,"");
        this.schedule();
        this.callbacks.error("Voice transcription failed. Try again or switch to chat.");
        this.callbacks.state("Listening");
        break;
    }
  }

  mute(value:boolean) {
    this.mic?.getAudioTracks().forEach(track => {track.enabled = !value;});
  }

  close(label = "Disconnected") {
    if (this.closed) return;
    this.closed = true;
    this.sequence++;
    this.callbacks.abort();
    void this.record(true);
    clearTimeout(this.timer);
    clearTimeout(this.flushTimer);
    clearTimeout(this.transcriptionDeadline);
    this.utterance.discard();
    this.data.onmessage=null;
    this.data.onclose=null;
    this.data.onopen=null;
    this.pc.onconnectionstatechange=null;
    this.pc.ontrack=null;
    this.signal.abort();
    cancelAnimationFrame(this.frame);
    this.mic?.getTracks().forEach(track => track.stop());
    this.audio.pause();
    this.audio.srcObject = null;
    this.pc.close();
    void this.context?.close().catch(() => {});
    this.callbacks.state(label);
  }
}
