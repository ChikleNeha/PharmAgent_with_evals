import {useEffect,useRef,useState} from "react";
import {motion,AnimatePresence} from "framer-motion";
import {SquarePen,Trash2,CheckCircle2,PanelLeft,Search,ShieldCheck,Truck} from "lucide-react";
import {Btn} from "./ui.jsx";
const Steps=({list})=><ol className="space-y-1 border-l-2 border-emerald-200 pl-3 text-xs text-slate-600"><AnimatePresence mode="popLayout">{list.map((t,i)=><motion.li layout key={i+t} initial={{opacity:0,x:-8}} animate={{opacity:1,x:0}} className="flex gap-2"><CheckCircle2 size={14} className="shrink-0 text-[#047857]"/><span>{t}</span></motion.li>)}</AnimatePresence></ol>;
const EXAMPLES=[[Search,"Find a medicine","I need something for a fever"],[ShieldCheck,"Check safety","Is ibuprofen safe for me?"],[Truck,"Track an order","Where is my order?"]];

export default function ChatView({full,chats,chatId,openChat,remove,log,busy,live,composer,card,ask,onHistory}){
  const end=useRef(),[panel,setPanel]=useState(()=>window.innerWidth>=768);
  useEffect(()=>{end.current?.scrollIntoView({block:"nearest"})},[log,live,busy]);
  const empty=!log.length&&!busy;
  const messages=<div aria-live="polite" className="flex-1 overflow-y-auto pb-3"><div className="mx-auto max-w-3xl space-y-4">
    {log.map((m,i)=><motion.div key={i} initial={{opacity:0,y:6}} animate={{opacity:1,y:0}} className="space-y-2">
      {m.thoughts?.length>0&&<details className="text-xs"><summary className="cursor-pointer text-slate-600">How I worked this out ({m.thoughts.length} steps)</summary><div className="mt-2"><Steps list={m.thoughts}/></div></details>}
      <p className={"w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2 "+(m.role==="user"?"ml-auto bg-[#0b0f14] text-white":"card")}>{m.content}</p>
      {m.need_history&&i===log.length-1&&<Btn onClick={()=>onHistory(log[i-1]?.content||"")}>Add medical history</Btn>}
      {m.products?.length>0&&<div className="grid max-w-xl gap-3 sm:grid-cols-2">{m.products.map(card)}</div>}
    </motion.div>)}
    {busy&&<div className="space-y-3"><Steps list={live.steps}/><p className="whitespace-pre-wrap">{live.chunks.map((c,i)=><motion.span key={i} initial={{opacity:0}} animate={{opacity:1}}>{c}</motion.span>)}<motion.span className="ml-1 inline-block h-4 w-2 bg-[#00e599] align-middle" animate={{opacity:[1,.2,1]}} transition={{repeat:Infinity,duration:1}}/></p></div>}
    <div ref={end}/></div></div>;
  if(!full)return <section className="flex min-h-0 flex-1 flex-col">{messages}{composer}</section>;
  const tool=(label,I,onClick,off)=><button aria-label={label} title={label} disabled={off} onClick={onClick} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 disabled:opacity-30"><I size={18}/></button>;
  return <div className="flex h-[calc(100dvh-6rem)] gap-2">
    <AnimatePresence initial={false}>{panel&&<motion.aside aria-label="Past chats" initial={{width:0,opacity:0}} animate={{width:232,opacity:1}} exit={{width:0,opacity:0}} transition={{type:"spring",stiffness:350,damping:34}} className="shrink-0 overflow-hidden">
      <div className="h-full w-[232px] space-y-0.5 overflow-y-auto py-2 pr-2">{chats.map(c=><button key={c.id} disabled={busy} onClick={()=>{openChat(c.id);if(window.innerWidth<768)setPanel(false)}} className={"block w-full truncate rounded-lg px-3 py-2 text-left text-sm "+(c.id===chatId?"bg-black/[.06] font-medium":"text-slate-700 hover:bg-black/[.04]")}>{c.title}</button>)}</div>
    </motion.aside>}</AnimatePresence>
    <section className="flex min-w-0 flex-1 flex-col rounded-2xl border border-black/10 bg-white p-3 shadow-sm">
      <div className="flex gap-1">{tool(panel?"Close chat list":"Open chat list",PanelLeft,()=>setPanel(!panel))}{tool("New chat",SquarePen,()=>openChat(null),busy)}<span className="ml-auto">{chatId&&tool("Delete this chat",Trash2,()=>remove(chatId),busy)}</span></div>
      {empty?<div className="flex-1 overflow-y-auto"><div className="mx-auto flex min-h-full max-w-3xl flex-col justify-center gap-6 py-4">
          <div className="text-center"><h1 className="text-2xl font-bold">Welcome to PharmAgent</h1><p className="mt-1 text-slate-600">Ask anything or tell PharmAgent what you need</p></div>
          {composer}
          <div><p className="mb-2 text-sm text-slate-600">Get started with some examples</p><div className="grid gap-2 sm:grid-cols-3">{EXAMPLES.map(([I,t,q],i)=><motion.button key={t} initial={{opacity:0,y:10}} animate={{opacity:1,y:0}} transition={{delay:i*.06}} whileHover={{y:-4}} whileTap={{scale:.97}} onClick={()=>ask(q)} className="rounded-xl border border-black/10 p-4 text-left"><I size={18} className="text-[#047857]"/><b className="mt-4 block text-sm">{t}</b><span className="text-sm text-slate-600">{q}</span></motion.button>)}</div></div>
        </div></div>
      :<>{messages}<div className="mx-auto w-full max-w-3xl">{composer}</div></>}
    </section>
  </div>;
}
