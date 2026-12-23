import {useState} from "react";
import {motion} from "framer-motion";
import {Leaf,ShoppingCart,User,ArrowLeftRight,RefreshCw,LayoutDashboard,ClipboardList,BarChart3,Package,Users,LifeBuoy,PanelLeftClose,PanelLeftOpen} from "lucide-react";
const spring={type:"spring",stiffness:350,damping:30};
const Icon=({label,children,...p})=><motion.button whileTap={{scale:.9}} aria-label={label} title={label} {...p}>{children}</motion.button>;

export function UserNav({page,go}){
  return <header className="sticky top-3 z-10 my-3 flex items-center gap-1 rounded-full bg-[#0b0f14] p-1.5 text-white shadow-[0_18px_30px_-16px_rgba(11,15,20,.6)] sm:gap-2">
    <Icon label="PharmAgent home" onClick={()=>go("home")} className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-white text-[#047857]"><Leaf size={20}/></Icon>
    <nav className="flex flex-1 justify-center gap-1 text-xs font-medium sm:text-sm">{[["home","Home"],["chat","Chat with AI"],["orders","Orders"]].map(([p,t])=><button key={p} onClick={()=>go(p)} className="relative whitespace-nowrap rounded-full px-2 py-2 sm:px-5">{page===p&&<motion.span layoutId="userNav" transition={spring} className="absolute inset-0 rounded-full bg-white/15"/>}<span className={"relative "+(page===p?"text-[#00e599]":"")}>{t}</span></button>)}</nav>
    <Icon label="Cart" onClick={()=>go("cart")} className="p-1.5"><ShoppingCart size={18}/></Icon>
    <Icon label="Switch role" onClick={()=>go("role")} className="p-1.5"><ArrowLeftRight size={18}/></Icon>
    <Icon label="Profile" onClick={()=>go("profile")} className="flex h-10 items-center gap-2 rounded-full bg-white px-3 text-sm font-medium text-[#0b0f14] sm:px-5"><User size={18}/><span className="hidden sm:inline">Profile</span></Icon>
  </header>;
}

export function AdminNav({sub,go,onRefresh,onSwitch}){
  const [open,setOpen]=useState(true),[spin,setSpin]=useState(0);
  return <aside className={"flex shrink-0 gap-1 overflow-x-auto rounded-2xl bg-[#0b0f14] p-3 text-slate-300 md:sticky md:top-3 md:h-[calc(100dvh-1.5rem)] md:flex-col "+(open?"md:w-60":"md:w-[4.5rem]")}>
    <div className="hidden items-center gap-3 px-1 pb-4 md:flex"><span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-[#047857] text-white"><Leaf size={18}/></span>{open&&<b className="text-white">PharmAgent</b>}</div>
    {[["dashboard",LayoutDashboard],["orders",ClipboardList],["analytics",BarChart3],["inventory",Package],["customers",Users],["support",LifeBuoy]].map(([p,I])=><button key={p} title={p} aria-label={p} onClick={()=>go("admin/"+p)} className={"relative flex shrink-0 items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium capitalize "+(sub===p?"text-[#00e599]":"hover:text-white")}>{sub===p&&<motion.span layoutId="adminNav" transition={spring} className="absolute inset-0 rounded-xl bg-[#00e599]/10"/>}<I size={18} className="relative shrink-0"/>{open&&<span className="relative">{p}</span>}</button>)}
    <div className={"ml-auto flex shrink-0 items-center gap-1 md:ml-0 md:mt-auto md:border-t md:border-white/10 md:pt-3 "+(open?"md:flex-row":"md:flex-col")}>
      <Icon label="Refresh" className="p-2.5 hover:text-white" onClick={()=>{setSpin(spin+360);onRefresh()}}><motion.span className="block" animate={{rotate:spin}}><RefreshCw size={18}/></motion.span></Icon>
      <Icon label="Switch role" className="p-2.5 hover:text-white" onClick={onSwitch}><ArrowLeftRight size={18}/></Icon>
      <Icon label={open?"Collapse sidebar":"Expand sidebar"} className="hidden p-2.5 hover:text-white md:block" onClick={()=>setOpen(!open)}>{open?<PanelLeftClose size={18}/>:<PanelLeftOpen size={18}/>}</Icon>
    </div>
  </aside>;
}
