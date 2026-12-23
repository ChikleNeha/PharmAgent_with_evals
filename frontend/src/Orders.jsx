import {useState} from "react";
import {motion} from "framer-motion";
import {Btn,Tabs,Stagger,item} from "./ui.jsx";
const STATE={"Approved by LLM":["On its way",2,"bg-[#047857]"],"Approved by Admin":["On its way",2,"bg-[#047857]"],"Pending review":["Waiting for pharmacist review",0,"bg-amber-500"],"Rejected":["Order not approved",0,"bg-red-600"]};
export default function Orders({orders,tickets,Img,go,buyAgain,help}){
  const [tab,setTab]=useState("All"),[q,setQ]=useState("");
  const shown=orders.filter(o=>(tab==="All"||(tab==="On the way"?o.status.startsWith("Approved"):tab==="In review"?o.status==="Pending review":o.status==="Rejected"))&&o.med_name.toLowerCase().includes(q.toLowerCase()));
  return <div className="mx-auto max-w-4xl space-y-4">
    <h1 className="text-3xl font-bold">Your orders</h1>
    <div className="flex flex-wrap justify-between gap-3"><Tabs items={["All","On the way","In review","Not approved"]} value={tab} onChange={setTab}/><input aria-label="Search orders" placeholder="Search your orders" value={q} onChange={e=>setQ(e.target.value)}/></div>
    {!shown.length&&<div className="card p-10 text-center"><p>No orders to show.</p><Btn className="mt-3" onClick={()=>go("home")}>Start shopping</Btn></div>}
    <Stagger key={tab} className="space-y-4">{shown.map(o=>{const [title,step,color]=STATE[o.status];return <motion.article variants={item} key={o.id} className="overflow-hidden rounded-2xl border border-black/10 bg-white">
      <header className="flex flex-wrap gap-x-10 gap-y-2 border-b border-black/10 bg-black/[.03] px-5 py-3 text-sm">
        {[["Order placed",o.created],["Total","₹"+(o.price*o.qty).toFixed(2)]].map(([k,v])=><div key={k}><p className="text-xs text-slate-600">{k}</p><p className="money">{v}</p></div>)}
        <div className="sm:ml-auto sm:text-right"><p className="text-xs text-slate-600">Order number</p><p className="money">PA-{String(o.id).padStart(5,"0")}</p></div>
      </header>
      <div className="grid gap-4 p-5 sm:grid-cols-[6rem_1fr_11rem]">
        <button className="group w-24" onClick={()=>go("product/"+o.drug_id)} aria-label={"View "+o.med_name}><Img src={o.img} alt={o.med_name} h="h-24"/></button>
        <div className="min-w-0"><h2 className="font-bold">{title}</h2><button className="text-left text-[#047857] hover:underline" onClick={()=>go("product/"+o.drug_id)}>{o.med_name}</button><p className="text-sm text-slate-600">Qty: {o.qty}{o.variant?", "+o.variant:""}</p>
          {o.note&&<p className="text-sm">Pharmacist note: {o.note}</p>}{o.refill&&<p className="text-sm text-slate-600">Refill due {o.refill.next_refill}</p>}
          {o.status!=="Rejected"&&<div className="mt-3"><div className="h-1.5 rounded-full bg-slate-200"><motion.div className={"h-full rounded-full "+color} initial={{width:0}} animate={{width:["8%","50%","100%"][step]}} transition={{duration:.6,ease:"easeOut"}}/></div><div className="mt-1 flex justify-between text-xs text-slate-600"><span>Ordered</span><span>Approved</span><span>On its way</span></div></div>}</div>
        <div className="flex flex-col gap-2"><Btn onClick={()=>buyAgain(o)}>Buy again</Btn><Btn className="!bg-white !text-[#0b0f14] border border-black/15" onClick={()=>help(o)}>{o.status==="Rejected"?"Get help":"Track order"}</Btn></div>
      </div></motion.article>})}</Stagger>
    {tickets.length>0&&<section className="space-y-2 pt-4"><h2 className="text-xl font-bold">Support requests</h2>{tickets.map(t=><div key={t.id} className="card p-4"><b>#{t.id} {t.status}</b><p className="text-sm">{t.query}</p>{t.reply&&<p className="text-sm text-[#047857]">Pharmacist: {t.reply}</p>}</div>)}</section>}
  </div>;
}
