type Segment = {id:string; partial:string; final?:string; previous?:string};

const filler = /^(?:oh|uh|um|hmm|wait|hold on|okay|ok)[.!? ]*$/i;
const oldPrompt = /^madster charge[, .]+river market[, .]+foundry plaza[, .]+nacs[, .]+ccs1[.! ]*$/i;

export class Utterance {
  private segments = new Map<string,Segment>();
  private consumed = new Set<string>();
  private speaking = new Set<string>();

  private item(id:string) {
    const existing = this.segments.get(id);
    if (existing) return existing;
    const segment = {id,partial:""};
    this.segments.set(id,segment);
    return segment as Segment;
  }

  start(id:string) {
    if (this.consumed.has(id)) return;
    this.item(id);
    this.speaking.add(id);
  }

  stop(id:string) {
    this.speaking.delete(id);
  }

  commit(id:string,previous?:string) {
    if (this.consumed.has(id)) return;
    this.item(id).previous = previous;
    this.stop(id);
  }

  delta(id:string,text:string) {
    if (this.consumed.has(id)) return;
    const segment=this.item(id);
    if (segment.final===undefined) segment.partial+=text;
  }

  final(id:string,text:string) {
    if (this.consumed.has(id)) return false;
    const segment=this.item(id);
    if (segment.final!==undefined) return false;
    segment.final=text.trim();
    this.stop(id);
    return true;
  }

  private ordered() {
    const result:Segment[]=[];
    const visited=new Set<string>();
    const visit=(segment:Segment)=>{
      if (visited.has(segment.id)) return;
      visited.add(segment.id);
      const previous=segment.previous && this.segments.get(segment.previous);
      if (previous) visit(previous);
      result.push(segment);
    };
    this.segments.forEach(visit);
    return result;
  }

  preview() {
    return this.ordered().map(segment=>segment.final ?? segment.partial).filter(Boolean).join(" ");
  }

  get ready() {
    return !this.speaking.size && !!this.segments.size && [...this.segments.values()].every(segment=>
      segment.final!==undefined);
  }

  take() {
    if (!this.ready) return "";
    const normalized=new Set<string>();
    const text=this.ordered().flatMap(segment=>{
      this.consumed.add(segment.id);
      const phrase=segment.final ?? "";
      const key=phrase.toLowerCase().replace(/[^a-z0-9 ]/g,"").trim();
      if (!key || normalized.has(key) || filler.test(phrase) || oldPrompt.test(phrase)) return [];
      normalized.add(key);
      return [phrase];
    }).join(" ");
    this.segments.clear();
    return text;
  }

  discard() {
    this.segments.forEach(segment=>this.consumed.add(segment.id));
    this.segments.clear();
    this.speaking.clear();
  }
}
