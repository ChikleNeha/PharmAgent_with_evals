import {useEffect,useState} from "react";
import {motion,AnimatePresence,animate} from "framer-motion";
import {X} from "lucide-react";
const spring={type:"spring",stiffness:350,damping:26};

export function Btn({className="",onClick,children,...p}){
  const [ripples,setRipples]=useState([]);
  const click=e=>{const r=e.currentTarget.getBoundingClientRect();setRipples(v=>[...v,{id:Date.now(),x:e.clientX-r.left,y:e.clientY-r.top}]);onClick?.(e)};
  return <motion.button {...p} onClick={click} whileHover={{scale:1.02}} whileTap={{scale:.95}} transition={spring}
    className={"relative overflow-hidden inline-flex items-center justify-center gap-2 rounded-xl bg-[#047857] px-4 py-2 text-sm font-medium text-white disabled:opacity-50 "+className}>
    {children}
    {ripples.map(r=><motion.span key={r.id} aria-hidden className="pointer-events-none absolute h-8 w-8 rounded-full bg-white/40" style={{left:r.x-16,top:r.y-16}} initial={{scale:0,opacity:1}} animate={{scale:5,opacity:0}} transition={{duration:.45}} onAnimationComplete={()=>setRipples(v=>v.filter(x=>x.id!==r.id))}/>)}
  </motion.button>;
}

export function Words({as="h2",text,className=""}){
  const Tag=motion[as];
  return <Tag className={className} aria-label={text} initial="hide" whileInView="show" viewport={{once:true}} transition={{staggerChildren:.04}}>
    {text.split(" ").map((w,i)=><span key={i} aria-hidden className="inline-block overflow-hidden align-bottom mr-[.25em] pb-[.08em]">
      <motion.span className="inline-block" variants={{hide:{y:"110%"},show:{y:"0%"}}} transition={{duration:.45,ease:[.23,1,.32,1]}}>{w}</motion.span></span>)}
  </Tag>;
}

export function CountUp({value}){
  const m=value.match(/^([^\d]*)([\d,]+(?:\.\d+)?)(.*)$/);
  const [n,setN]=useState(0);
  const target=m?Number(m[2].replace(/,/g,"")):0, places=m?.[2].split(".")[1]?.length||0;
  useEffect(()=>{const a=animate(0,target,{type:"spring",duration:1.1,bounce:0,onUpdate:setN});return ()=>a.stop()},[target]);
  return m?<>{m[1]}{n.toLocaleString("en-IN",{minimumFractionDigits:places,maximumFractionDigits:places})}{m[3]}</>:value;
}

export const item={hide:{opacity:0,y:14},show:{opacity:1,y:0,transition:spring}};
export const Stagger=({children,...p})=><motion.div {...p} initial="hide" animate="show" variants={{show:{transition:{staggerChildren:.06}}}}>{children}</motion.div>;
export const Skeletons=()=><div className="grid grid-cols-2 md:grid-cols-4 gap-4" aria-label="Loading">{[0,1,2,3].map(i=><div key={i} className="shimmer h-56 rounded-2xl"/>)}</div>;

export const Tabs=({items,value,onChange})=><div className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-200 bg-white p-1">
  {items.map(t=><button key={t} onClick={()=>onChange(t)} aria-pressed={t===value} className={"relative px-3 py-1.5 text-sm "+(t===value?"text-white":"")}>
    {t===value&&<motion.span layoutId="activeTabPill" transition={spring} className="absolute inset-0 rounded-lg bg-[#0b0f14]"/>}<span className="relative">{t}</span></button>)}
</div>;

export const Drawer=({open,onClose,title,wide,children})=>{
  useEffect(()=>{if(!open)return;const k=e=>e.key==="Escape"&&onClose();addEventListener("keydown",k);return ()=>removeEventListener("keydown",k)},[open,onClose]);
  return <AnimatePresence>{open&&<motion.div className="fixed inset-0 z-20 bg-black/40 backdrop-blur-sm" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} onClick={onClose}>
    <motion.aside role="dialog" aria-label={title} onClick={e=>e.stopPropagation()} initial={{x:"100%"}} animate={{x:0}} exit={{x:"100%"}} transition={spring}
      className={"absolute right-0 top-0 flex h-full w-full flex-col bg-[#f7f6f2] p-5 shadow-2xl "+(wide?"sm:max-w-2xl":"sm:max-w-md")}>
      <header className="flex justify-between items-center mb-3"><b>{title}</b><button aria-label="Close" onClick={onClose}><X size={20}/></button></header>{children}
    </motion.aside></motion.div>}</AnimatePresence>;
};

export function Donut({parts,thick}){
  const total=parts.reduce((t,p)=>t+p[1],0)||1;let at=0;
  return <svg viewBox="0 0 100 100" className="mx-auto my-3 w-48 -rotate-90" role="img" aria-label={parts.map(p=>`${p[0]} ${p[1]}`).join(", ")}>
    <circle cx="50" cy="50" r={thick?25:40} fill="none" stroke="#e2e8f0" strokeWidth={thick?50:12}/>
    {parts.map(([name,n,color])=>{const start=at/total;at+=n;return n>0&&<motion.circle key={name} cx="50" cy="50" r={thick?25:40} fill="none" stroke={color} strokeWidth={thick?50:12} initial={{pathLength:0,pathOffset:start}} animate={{pathLength:n/total,pathOffset:start}} transition={{duration:.7,ease:"easeOut"}}/>})}
  </svg>;
}
