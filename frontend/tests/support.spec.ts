import {Utterance} from "../app/utterance";
import {expect,test,type Page} from "@playwright/test";
import {summarize} from "../app/inspector";

async function session(page:Page,persona="plus") {
  await page.goto("/");
  await page.getByLabel("Demo customer").selectOption(persona);
  await page.getByRole("button",{name:"New session"}).click();
  await page.getByRole("button",{name:"Verify",exact:true}).click();
  await expect(page.getByText("Verified demo account")).toBeVisible();
}
async function send(page:Page,text:string) {
  await page.getByRole("textbox",{name:"Support message"}).fill(text);
  await page.getByRole("button",{name:"Send message"}).click();
}

test("recovery renders live events, confirmation and verified outcome",async({page})=>{
  await session(page);
  await page.getByRole("button",{name:"Inspector"}).click();
  await page.getByRole("button",{name:"Failed charging"}).click();
  await expect(page.getByRole("button",{name:"Confirm action"})).toBeVisible();
  await expect(page.locator("summary").filter({hasText:"verify identity · completed"})).toHaveCount(1);
  await page.getByRole("button",{name:"Confirm action"}).click();
  await expect(page.getByRole("main").getByText(/Recovery is verified/)).toBeVisible();
  await expect(page.getByText("Outcome · resolved")).toBeVisible();
  if (process.env.MADSTER_CAPTURE) await page.screenshot({path:"../screenshots/recovery.png"});
});

test("failed reset retains battery facts and ranks compatible options",async({page})=>{
  await session(page,"flex");
  await send(page,"My charging session failed. I have 8% battery.");
  await page.getByRole("button",{name:"Confirm action"}).click();
  await expect(page.getByText("Outcome · recovery unsuccessful")).toBeVisible();
  await expect(page.getByRole("heading",{name:"Simulated nearby options"})).toBeVisible();
  await expect(page.getByText("River Market",{exact:true})).toBeVisible();
});

test("refund reference survives reopening the session",async({page})=>{
  await session(page);
  await page.getByRole("button",{name:"Duplicate billing"}).click();
  await page.getByRole("button",{name:"Confirm action"}).click();
  await expect(page.getByText(/Reference RF-/)).toBeVisible();
  await page.reload();
  await page.getByRole("button",{name:/Mira Chen/}).click();
  await expect(page.getByText(/Reference RF-/)).toBeVisible();
});

test("fleet contract denial and insufficient policy evidence",async({page})=>{
  await session(page,"fleet");
  await page.getByRole("button",{name:"Manage membership"}).click();
  await expect(page.getByText(/require support review and a fleet administrator/)).toBeVisible();
  await send(page,"What is the migratory route of monarch butterflies?");
  await expect(page.getByText(/couldn't verify enough policy evidence/)).toBeVisible();
});

test("invalid demo code surfaces an error",async({page})=>{
  await page.goto("/");
  await page.getByRole("button",{name:"New session"}).click();
  await page.getByLabel("Demo verification code").fill("wrong");
  await page.getByRole("button",{name:"Verify",exact:true}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Invalid synthetic verification code");
});

test("support workspace fits a narrow phone",async({page})=>{
  await page.setViewportSize({width:360,height:780});
  await session(page);
  const widths = await page.evaluate(()=>({page:document.documentElement.scrollWidth,viewport:window.innerWidth}));
  expect(widths.page).toBeLessThanOrEqual(widths.viewport);
  await expect(page.getByRole("textbox",{name:"Support message"})).toBeVisible();
});

test("mock realtime events test playback interruption and shared turns",async({page})=>{
  await page.route("**/health",route=>route.fulfill({json:{status:"ok",ai_mode:"openai"}}));
  await page.route("**/voice",route=>route.fulfill({body:"v=0\r\n",contentType:"application/sdp"}));
  await page.addInitScript(()=>{
    const channel = {
      readyState:"open",
      onopen:()=>{},
      onmessage:(_event:{data:string})=>{},
      send:(raw:string)=>{
        const value = JSON.parse(raw);
        if (value.type==="response.create") {
          channel.onmessage({data:JSON.stringify({type:"response.created",response:{id:"mock-response",metadata:value.response.metadata}})});
          channel.onmessage({data:JSON.stringify({type:"output_audio_buffer.started",response_id:"mock-response"})});
          channel.onmessage({data:JSON.stringify({type:"response.output_audio_transcript.delta",response_id:"mock-response",delta:"Mock playback"})});
        }
      },
    };
    class FakePeer {
      connectionState = "connected";
      onconnectionstatechange?:()=>void;
      constructor() {
        window.addEventListener("test-transport-failed",()=>{
          this.connectionState = "failed";
          this.onconnectionstatechange?.();
        },{once:true});
      }
      createDataChannel() {return channel;}
      addTrack() {}
      async createOffer() {return {sdp:"v=0\r\n",type:"offer"};}
      async setLocalDescription() {}
      async setRemoteDescription() {channel.onopen();}
      close() {}
    }
    Object.defineProperty(window,"RTCPeerConnection",{value:FakePeer});
    Object.defineProperty(navigator.mediaDevices,"getUserMedia",{value:async()=>{
      const context = new AudioContext();
      return context.createMediaStreamDestination().stream;
    }});
    window.addEventListener("test-realtime",event=>{
      channel.onmessage({data:JSON.stringify((event as CustomEvent).detail)});
    });
  });
  await session(page,"flex");
  await page.getByRole("button",{name:"Connect voice"}).click();
  await expect(page.getByText("Listening",{exact:true})).toBeVisible();
  await send(page,"Find another station. I have 8% battery.");
  await expect(page.getByText(/River Market is the recommended/)).toBeVisible();
  await page.evaluate(()=>{
    const final = (item_id:string,transcript:string) => window.dispatchEvent(
      new CustomEvent("test-realtime",{detail:{type:"conversation.item.input_audio_transcription.completed",item_id,transcript}}));
    const send = (detail:Record<string,unknown>)=>window.dispatchEvent(new CustomEvent("test-realtime",{detail}));
    send({type:"input_audio_buffer.speech_started",item_id:"fragment-a"});
    send({type:"conversation.item.input_audio_transcription.delta",item_id:"fragment-a",delta:"Compare both"});
    send({type:"input_audio_buffer.committed",item_id:"fragment-a"});
    send({type:"input_audio_buffer.speech_started",item_id:"fragment-b"});
    send({type:"input_audio_buffer.committed",item_id:"fragment-b",previous_item_id:"fragment-a"});
    final("fragment-b","including distance, charging speed and cost.");
    final("fragment-b","including distance, charging speed and cost.");
    final("fragment-a","Compare both charging stations in detail,");
  });
  await expect(page.getByText("Speaking",{exact:true})).toBeVisible();
  await expect(page.locator(".message.user").filter({hasText:"Compare both charging stations in detail, including distance, charging speed and cost."})).toHaveCount(1);
  const recording = page.waitForResponse(response=>response.url().endsWith("/voice-record") && response.ok());
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent("test-realtime",{detail:{
    type:"input_audio_buffer.speech_started",item_id:"interrupt",
  }})));
  expect((await (await recording).json()).recorded).toBe(true);
  await expect(page.getByText("Interrupted",{exact:true})).toBeVisible();
  const closer = page.waitForResponse(response=>response.url().endsWith("/turn") && response.ok());
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent("test-realtime",{detail:{
    type:"conversation.item.input_audio_transcription.completed",item_id:"interrupt",
    transcript:"Wait, just tell me which one is closer.",
  }})));
  expect(await (await closer).text()).toContain("River Market is closer, at 2.4 miles.");
  await expect(page.getByText("Speaking",{exact:true})).toBeVisible();
  await page.getByText("Reviewer controls",{exact:true}).click();
  await page.getByLabel("Inject a demo fault").selectOption("voice_disconnect");
  await expect(page.getByText("Disconnected",{exact:true})).toBeVisible();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Text chat is available");
  await send(page,"I prefer fast charging.");
  await expect(page.getByText(/Foundry Plaza is the fastest listed option/)).toBeVisible();
  await expect(page.getByText(/River Market is the recommended option/)).toBeVisible();
  await page.getByLabel("Inject a demo fault").selectOption("");
  await page.getByRole("button",{name:"Connect voice"}).click();
  await expect(page.getByText("Listening",{exact:true})).toBeVisible();
  await page.evaluate(()=>window.dispatchEvent(new Event("test-transport-failed")));
  await expect(page.getByText("Connection lost",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Connect voice"}).click();
  await expect(page.getByText("Listening",{exact:true})).toBeVisible();
  await page.route("**/turn",route=>route.fulfill({status:429,json:{detail:"This session reached its turn limit."}}));
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent("test-realtime",{detail:{
    type:"conversation.item.input_audio_transcription.completed",item_id:"limited",
    transcript:"How far is River Market?",
  }})));
  await expect(page.getByText("Voice turn limit reached",{exact:true})).toBeVisible();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("reached its turn limit");
  await expect(page.locator(".message.user").filter({hasText:"How far is River Market?"})).toHaveCount(0);

});


test("historical diagnosis is collapsed and unrelated requests retire actions",async({page})=>{
  await session(page);
  await page.getByRole("button",{name:"Failed charging"}).click();
  await expect(page.getByRole("button",{name:"Confirm action"})).toBeVisible();
  await send(page,"Why is equipment offline?");
  await expect(page.getByRole("button",{name:"Confirm action"})).toHaveCount(0);
  await expect(page.getByRole("heading",{name:"Session initialization failure"})).not.toBeVisible();
  await page.getByText("Previous turn evidence",{exact:true}).click();
  await expect(page.getByRole("heading",{name:"Session initialization failure"})).toBeVisible();
});

test("inspector pairs measured tool attempts and totals provider usage",()=>{
  const base = {trace_id:"T",elapsed_ms:10};
  const result = summarize([
    {...base,id:"1",type:"tool.started",tool:"read",attempt:1},
    {...base,id:"2",type:"tool.failed",tool:"read",attempt:1,duration_ms:.2},
    {...base,id:"3",type:"tool.started",tool:"read",attempt:2},
    {...base,id:"4",type:"tool.completed",tool:"read",attempt:2,duration_ms:.5},
    {...base,id:"5",type:"model.usage",source:"provider",input:50,output:12,estimated_usd:.001},
    {...base,id:"6",type:"model.usage",source:"provider",input:30,output:6,estimated_usd:.002},
    {...base,id:"7",type:"response.completed",elapsed_ms:100},
  ]);
  expect(result.steps.filter(event=>event.tool).map(event=>event.duration_ms)).toEqual([.2,.5]);
  expect(result.input).toBe(80);
  expect(result.output).toBe(18);
  expect(result.sum).toBeCloseTo(.003);
  expect(result.duration).toBe(100);
});

test("microphone permission denial leaves chat available",async({page})=>{
  await page.route("**/health",route=>route.fulfill({json:{status:"ok",ai_mode:"openai"}}));
  await page.addInitScript(()=>{
    Object.defineProperty(navigator.mediaDevices,"getUserMedia",{
      value:async()=>{throw new DOMException("Microphone permission denied","NotAllowedError");},
    });
  });
  await session(page);
  await page.getByRole("button",{name:"Connect voice"}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Microphone permission denied");
  await send(page,"What is my current charging rate per kWh?");
  await expect(page.getByText(/\$0.36 per kWh/)).toBeVisible();
  await expect(page.getByRole("button",{name:"Confirm action"})).toHaveCount(0);
});


test("speech lifecycle assembles reordered final events and ignores partials and replays",()=>{
  const utterance=new Utterance();
  utterance.start("a");
  utterance.delta("a","Compare both");
  expect(utterance.take()).toBe("");
  utterance.commit("a");
  utterance.start("b");
  utterance.commit("b","a");
  utterance.final("b","including distance, charging speed and cost.");
  expect(utterance.take()).toBe("");
  utterance.final("a","Compare both charging stations in detail,");
  expect(utterance.take()).toBe("Compare both charging stations in detail, including distance, charging speed and cost.");
  expect(utterance.final("a","Compare both")).toBe(false);
  utterance.final("c","Madster Charge, River Market, Foundry Plaza, NACS, CCS1.");
  expect(utterance.take()).toBe("");
});
