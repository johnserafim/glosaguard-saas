import { useState, useRef, useCallback, useEffect } from "react";
import { authAPI, regrasAPI, guiasAPI, analiseAPI, relatorioAPI, anotacoesAPI, auth } from "./api.js";
const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");
import { AreaChart, Area, BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";

// ── Fora do App para evitar remount a cada keystroke ─────────────────────────
const TIPOS_ANOTACAO_CONST = [
  { value:"OBSERVACAO",    label:"Observação",    cor:"#64748b" },
  { value:"JUSTIFICATIVA", label:"Justificativa", cor:"#2563eb" },
  { value:"RECURSO",       label:"Recurso",       cor:"#ca8a04" },
  { value:"PENDENCIA",     label:"Pendência",     cor:"#dc2626" },
  { value:"RESOLUCAO",     label:"Resolução",     cor:"#16a34a" },
];

// ── Helpers de data ──────────────────────────────────────────────────────────
// Força parse como UTC (adiciona Z se não tiver) e formata em horário de Brasília
const fmtDateTime = (str) => {
  if (!str) return "";
  const utc = str.endsWith("Z") || str.includes("+") ? str : str + "Z";
  return new Date(utc).toLocaleString("pt-BR", {
    day:"2-digit", month:"2-digit", year:"numeric",
    hour:"2-digit", minute:"2-digit",
    timeZone:"America/Sao_Paulo"
  });
};
// Converte YYYY-MM-DD para DD/MM/AAAA
const fmtDate = (str) => {
  if (!str) return "";
  if (/^\d{4}-\d{2}-\d{2}/.test(str)) {
    const [y,m,d] = str.split("T")[0].split("-");
    return `${d}/${m}/${y}`;
  }
  return str;
};


function NovaAnotacaoForm({ guiaId, onSalvar, th }) {
  const [texto, setTexto] = useState("");
  const [tipo, setTipo]   = useState("OBSERVACAO");
  const handleSalvar = async () => {
    if (!texto.trim()) return;
    await onSalvar(guiaId, tipo, texto.trim());
    setTexto(""); setTipo("OBSERVACAO");
  };
  return (
    <div onClick={e=>e.stopPropagation()} style={{marginTop:4,display:"flex",flexDirection:"column",gap:6}}>
      <select className="sel" style={{fontSize:12,padding:"4px 10px",height:32,width:"100%"}}
        value={tipo} onChange={e=>setTipo(e.target.value)}>
        {TIPOS_ANOTACAO_CONST.map(t=><option key={t.value} value={t.value}>{t.label}</option>)}
      </select>
      <div style={{display:"flex",gap:6,alignItems:"flex-start"}}>
        <textarea className="inp" placeholder="Digite a anotação…" rows={3}
          style={{fontSize:12,flex:1,resize:"vertical",minHeight:70,lineHeight:1.5}}
          value={texto}
          onChange={e=>setTexto(e.target.value)}
          onKeyDown={e=>{if(e.key==="Enter"&&e.ctrlKey){e.preventDefault();handleSalvar();}}}/>
        <button className="btn btn-amber btn-sm"
          style={{flexShrink:0,height:70,width:80,fontSize:12}}
          disabled={!texto.trim()}
          onClick={e=>{e.stopPropagation();handleSalvar();}}>+ Salvar</button>
      </div>
      <div style={{fontSize:10,color:th?.textFaint}}>Ctrl+Enter para salvar</div>
    </div>
  );
}

function EditAnotacaoForm({ anotacao, onSalvar, onCancelar }) {
  const [texto, setTexto] = useState(anotacao.texto);
  const [tipo, setTipo]   = useState(anotacao.tipo);
  return (
    <div onClick={e=>e.stopPropagation()} style={{display:"flex",flexDirection:"column",gap:6}}>
      <select className="sel" style={{fontSize:12,padding:"4px 8px",height:28}} value={tipo}
        onChange={e=>setTipo(e.target.value)}>
        {TIPOS_ANOTACAO_CONST.map(t=><option key={t.value} value={t.value}>{t.label}</option>)}
      </select>
      <textarea className="inp" rows={3} style={{fontSize:12,resize:"vertical"}}
        value={texto} onChange={e=>setTexto(e.target.value)}/>
      <div style={{display:"flex",gap:6}}>
        <button className="btn btn-amber btn-sm"
          onClick={e=>{e.stopPropagation();onSalvar(anotacao.id,tipo,texto.trim());}}>Salvar</button>
        <button className="btn btn-ghost btn-sm"
          onClick={e=>{e.stopPropagation();onCancelar();}}>Cancelar</button>
      </div>

      {/* ── Modal Convênio ── */}
      {modalConvenio && (
        <div onClick={()=>setModalConvenio(null)} style={{position:"fixed",inset:0,background:"rgba(0,0,0,0.7)",zIndex:1000,display:"flex",alignItems:"center",justifyContent:"center",padding:20}}>
          <div onClick={e=>e.stopPropagation()} style={{width:"100%",maxWidth:860,maxHeight:"88vh",overflowY:"auto",background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:12,boxShadow:"0 32px 80px rgba(0,0,0,0.5)"}}>
            {/* Header */}
            <div style={{padding:"20px 24px",borderBottom:`1px solid ${th.borderSub}`,display:"flex",alignItems:"center",justifyContent:"space-between",position:"sticky",top:0,background:th.bgCard,zIndex:1}}>
              <div style={{display:"flex",alignItems:"center",gap:10}}>
                <span style={{width:12,height:12,borderRadius:"50%",background:modalConvenio.cor,boxShadow:`0 0 8px ${modalConvenio.cor}66`,display:"inline-block"}}/>
                <span style={{fontFamily:"'Inter',sans-serif",fontWeight:700,fontSize:17,color:th.text}}>{modalConvenio.nome}</span>
              </div>
              <button onClick={()=>setModalConvenio(null)} style={{background:"none",border:"none",cursor:"pointer",color:th.textFaint,fontSize:20,lineHeight:1}}>✕</button>
            </div>

            <div style={{padding:"20px 24px"}}>
              {convenioLoading && <div style={{textAlign:"center",padding:40,color:th.textDim,fontSize:13}} className="pulse">Carregando...</div>}

              {convenioDetalhe && (<>
                {/* Métricas */}
                <div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:10,marginBottom:20}}>
                  {[
                    {l:"Total de Guias",   v:convenioDetalhe.metricas.total_guias, c:th.text},
                    {l:"Valor Faturado",   v:`R$ ${convenioDetalhe.metricas.valor_total.toLocaleString("pt-BR",{minimumFractionDigits:2})}`, c:"#38bdf8"},
                    {l:"Valor em Risco",   v:`R$ ${convenioDetalhe.metricas.valor_risco.toLocaleString("pt-BR",{minimumFractionDigits:2})}`, c:"#fbbf24"},
                    {l:"Total de Riscos",  v:convenioDetalhe.metricas.total_riscos, c:"#f87171"},
                    {l:"Taxa de Glosa",    v:`${convenioDetalhe.metricas.taxa_glosa}%`, c:convenioDetalhe.metricas.taxa_glosa>50?"#f87171":convenioDetalhe.metricas.taxa_glosa>25?"#fbbf24":"#4ade80"},
                    {l:"Score Médio",      v:convenioDetalhe.metricas.score_medio, c:"#a78bfa"},
                  ].map((m,i)=>(
                    <div key={i} className="metric" style={{padding:"12px 14px"}}>
                      <div className="st" style={{fontSize:10}}>{m.l}</div>
                      <div style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,color:m.c,marginTop:4}}>{m.v}</div>
                    </div>
                  ))}
                </div>

                {/* Evolução Mensal */}
                <div style={{background:th.bg,border:`1px solid ${th.borderSub}`,borderRadius:8,padding:"16px 18px",marginBottom:16}}>
                  <div style={{fontWeight:700,fontSize:14,color:th.text,marginBottom:14}}>Evolução Mensal</div>
                  <div style={{display:"grid",gridTemplateColumns:"repeat(6,1fr)",gap:6}}>
                    {convenioDetalhe.evolucao.map((e,i)=>{
                      const maxVal = Math.max(...convenioDetalhe.evolucao.map(x=>x.valor_faturado),1);
                      const pct = Math.round((e.valor_faturado/maxVal)*100);
                      const pctRisco = e.valor_faturado>0?Math.round((e.valor_risco/e.valor_faturado)*100):0;
                      return (
                        <div key={i} style={{textAlign:"center"}}>
                          <div style={{fontSize:10,color:th.textFaint,marginBottom:6}}>{e.label}</div>
                          <div style={{height:60,display:"flex",flexDirection:"column",justifyContent:"flex-end",gap:2,marginBottom:4}}>
                            <div style={{borderRadius:"2px 2px 0 0",background:"rgba(56,189,248,0.3)",height:`${pct}%`,minHeight:2,position:"relative"}}>
                              <div style={{position:"absolute",bottom:0,left:0,right:0,borderRadius:"2px 2px 0 0",background:"#fbbf24",height:`${pctRisco}%`,minHeight:e.valor_risco>0?2:0}}/>
                            </div>
                          </div>
                          <div style={{fontSize:10,color:th.textMid,fontWeight:600}}>{e.guias}</div>
                          <div style={{fontSize:9,color:th.textFaint}}>guias</div>
                        </div>
                      );
                    })}
                  </div>
                  <div style={{display:"flex",gap:14,marginTop:10,fontSize:11,color:th.textFaint}}>
                    <span><span style={{display:"inline-block",width:10,height:10,background:"rgba(56,189,248,0.4)",borderRadius:2,marginRight:4}}/>Faturado</span>
                    <span><span style={{display:"inline-block",width:10,height:10,background:"#fbbf24",borderRadius:2,marginRight:4}}/>Em Risco</span>
                  </div>
                </div>

                <div className="gg-dash-grid" style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12,marginBottom:16}}>
                  {/* Top Regras */}
                  <div style={{background:th.bg,border:`1px solid ${th.borderSub}`,borderRadius:8,padding:"16px 18px"}}>
                    <div style={{fontWeight:700,fontSize:14,color:th.text,marginBottom:12}}>Regras Mais Disparadas</div>
                    {convenioDetalhe.top_regras.length===0
                      ? <div style={{color:th.textFaint,fontSize:12}}>Nenhum risco detectado</div>
                      : convenioDetalhe.top_regras.map((r,i)=>(
                        <div key={i} style={{display:"flex",alignItems:"center",gap:8,marginBottom:8}}>
                          <span style={{fontSize:10,fontWeight:700,padding:"1px 6px",borderRadius:3,background:r.cor+"20",color:r.cor,border:`1px solid ${r.cor}44`,flexShrink:0}}>{r.nivel}</span>
                          <span style={{fontSize:12,color:th.textMid,flex:1,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{r.nome}</span>
                          <span style={{fontSize:12,fontWeight:700,color:th.text,flexShrink:0}}>{r.total}×</span>
                        </div>
                      ))
                    }
                  </div>

                  {/* Guias Recentes */}
                  <div style={{background:th.bg,border:`1px solid ${th.borderSub}`,borderRadius:8,padding:"16px 18px"}}>
                    <div style={{fontWeight:700,fontSize:14,color:th.text,marginBottom:12}}>Guias Recentes</div>
                    <div style={{maxHeight:220,overflowY:"auto"}}>
                      {convenioDetalhe.guias.length===0
                        ? <div style={{color:th.textFaint,fontSize:12}}>Nenhuma guia</div>
                        : convenioDetalhe.guias.map((g,i)=>(
                          <div key={i} style={{display:"flex",alignItems:"center",gap:8,marginBottom:8,fontSize:12}}>
                            <span style={{fontFamily:"'JetBrains Mono',monospace",fontSize:10,color:th.textFaint,flexShrink:0}}>{g.numero_guia}</span>
                            <span style={{flex:1,color:th.textMid,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{g.paciente_nome}</span>
                            <span style={{fontWeight:600,color:th.text,flexShrink:0}}>R$ {g.valor_total.toLocaleString("pt-BR",{minimumFractionDigits:2})}</span>
                          </div>
                        ))
                      }
                    </div>
                  </div>
                </div>
              </>)}
            </div>
          </div>
        </div>
      )}
</div>
  );
}

// ─── TEMAS ────────────────────────────────────────────────────────────────────
const DARK = {
  bg:"#070b12", bgCard:"rgba(9,13,21,0.97)", bgInput:"#050810",
  bgHeader:"rgba(7,11,18,0.98)", border:"#192231", borderSub:"#0c1520",
  borderHead:"#111b28", text:"#e2e8f0", textMid:"#94a3b8",
  textDim:"#94afc4", textFaint:"#64748b", sideIcon:"#64748b",
  accent:"#f59e0b", scrollbar:"#1a2535", grid:"rgba(245,158,11,0.022)",
  modalBg:"rgba(0,0,0,0.75)", logBg:"#040710", logText:"#94a3b8",
  dangerText:"#fca5a5", tealText:"#5eead4",
};
const LIGHT = {
  bg:"#f0f4f8", bgCard:"#ffffff", bgInput:"#f8fafc",
  bgHeader:"rgba(255,255,255,0.98)", border:"#cbd5e1", borderSub:"#e2e8f0",
  borderHead:"#e2e8f0", text:"#0f172a", textMid:"#1e3a5f",
  textDim:"#334155", textFaint:"#52647a", sideIcon:"#475569",
  accent:"#d97706", scrollbar:"#cbd5e1", grid:"rgba(245,158,11,0.07)",
  modalBg:"rgba(15,23,42,0.6)", logBg:"#f1f5f9", logText:"#334155",
  dangerText:"#dc2626", tealText:"#0d9488",
};

// ─── CONSTANTS ────────────────────────────────────────────────────────────────
const NC = {
  CRITICO:{ bg:"rgba(220,38,38,0.12)",border:"#dc2626",text:"#fca5a5",badge:"#dc2626" },
  ALTO:   { bg:"rgba(234,88,12,0.12)", border:"#ea580c",text:"#fdba74",badge:"#ea580c" },
  MEDIO:  { bg:"rgba(202,138,4,0.12)",border:"#ca8a04",text:"#fde047",badge:"#ca8a04" },
  BAIXO:  { bg:"rgba(22,163,74,0.12)",border:"#16a34a",text:"#86efac",badge:"#16a34a" },
};
const NC_LIGHT = {
  CRITICO:{ bg:"rgba(220,38,38,0.08)",border:"#dc2626",text:"#b91c1c",badge:"#dc2626" },
  ALTO:   { bg:"rgba(234,88,12,0.08)", border:"#ea580c",text:"#c2410c",badge:"#ea580c" },
  MEDIO:  { bg:"rgba(202,138,4,0.08)",border:"#ca8a04",text:"#92400e",badge:"#ca8a04" },
  BAIXO:  { bg:"rgba(22,163,74,0.08)",border:"#16a34a",text:"#166534",badge:"#16a34a" },
};
const CAMPOS = ["tipoAtendimento","autorizacao","cid","valorTotal","diasInternacao","procedimentos.codigo","procedimentos.valor"];
const OPERADORES = ["igual","diferente","vazio","preenchido","prefixo","contem","maiorQue","menorQue"];
const NIVEIS = ["CRITICO","ALTO","MEDIO","BAIXO"];
const CATEGORIAS = ["Autorização","Compatibilidade","Duplicidade","Tempo de Internação","Sequência de Exames","Compatibilidade CID","Limite de Cobertura","Limite de Valor","Regime de Atendimento","Carência","OPME","Documentação","Prazo","Outro"];
// Status: valor interno (DB) → label exibido
const STATUS_LABEL = {
  "PENDENTE":   "Pendente",
  "EM_REVISAO": "Em revisão",
  "APROVADA":   "Aprovada",
  "GLOSADA":    "Glosada",
  "RECURSO":    "Recurso",
};
// label → valor interno (para envio ao backend)
const STATUS_VALUE = {
  "Pendente":   "PENDENTE",
  "Em revisão": "EM_REVISAO",
  "Aprovada":   "APROVADA",
  "Glosada":    "GLOSADA",
  "Recurso":    "RECURSO",
};
const TIPO_ICON = {
  "CONSULTA":"🩺", "Consulta":"🩺",
  "INTERNACAO":"🏥", "Internação":"🏥",
  "AMBULATORIAL":"💊", "Ambulatorial":"💊",
  "URGENCIA":"🚨", "Urgência":"🚨",
  "ELETIVO":"📋", "Eletivo":"📋",
};
const TIPO_COR = {
  "CONSULTA":"#38bdf8","Consulta":"#38bdf8",
  "INTERNACAO":"#818cf8","Internação":"#818cf8",
  "AMBULATORIAL":"#2dd4bf","Ambulatorial":"#2dd4bf",
  "URGENCIA":"#f87171","Urgência":"#f87171",
  "ELETIVO":"#a78bfa","Eletivo":"#a78bfa",
};
const EMPTY_RULE = { id:"",ativo:true,nome:"",categoria:"Autorização",nivel:"MEDIO",descricao:"",mensagem:"",peso:15,condicao:{campo:"tipoAtendimento",operador:"igual",valor:""},condicaoExtra:null };

// ─── MAIN APP ─────────────────────────────────────────────────────────────────
export default function App() {
  const [isDark, setIsDark] = useState(true);
  const th = isDark ? DARK : LIGHT;
  const nc = isDark ? NC : NC_LIGHT;

  // ── Auth state ─────────────────────────────────────────────────────────────
  const [user, setUser]               = useState(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [confirmState, setConfirmState] = useState(null); // null | "loading" | "ok" | "err"
  const [confirmMsg, setConfirmMsg] = useState("");
  const [novaSenhaState, setNovaSenhaState] = useState(null); // null | "form" | "loading" | "ok" | "err"
  const [novaSenhaToken, setNovaSenhaToken] = useState("");
  const [novaSenhaForm, setNovaSenhaForm] = useState({ password:"", confirm:"" });
  const [novaSenhaMsg, setNovaSenhaMsg] = useState("");
  const [loginForm, setLoginForm]     = useState({ email:"", password:"" });
  const [loginLoading, setLoginLoading] = useState(false);
  const [loginError, setLoginError]   = useState(null);
  const [loginMode, setLoginMode]     = useState("login"); // "login" | "reset" | "register" | "confirming"
  const [registerForm, setRegisterForm] = useState({ nome:"", email:"", password:"", tenant_nome:"", tenant_cnpj:"" });
  const [registerMsg, setRegisterMsg] = useState(null);
  const [resetEmail, setResetEmail]   = useState("");
  const [resetMsg, setResetMsg]       = useState(null);

  // ── App state ──────────────────────────────────────────────────────────────
  const [rulesDB, setRulesDB]         = useState({});
  const [convenios, setConvenios]     = useState([]);
  const [guias, setGuias]             = useState([]);
  const [guiasLoading, setGuiasLoading] = useState(false);
  const [page, setPage]               = useState("guias");
  const [activeConvenio, setActiveConvenio] = useState("global");
  const [selectedGuias, setSelectedGuias] = useState([]);
  const [manualAnalises, setManualAnalises] = useState(null);
  const [manualAnalisando, setManualAnalisando] = useState(false);
  const [manualMsgAnalise, setManualMsgAnalise] = useState("");
  const [manualProgresso, setManualProgresso] = useState(0);
  const manualInterval = useRef(null);
  const [expandedGuia, setExpandedGuia] = useState(null);
  const [pdfLoading, setPdfLoading]   = useState({});
  const [excelLoading, setExcelLoading] = useState(false);
  // ── Anotações ──────────────────────────────────────────────────────────────
  const [anotacoes, setAnotacoes]         = useState({});   // { [guia_id]: [...] }
  const [anotLoading, setAnotLoading]     = useState({});   // { [guia_id]: bool }
  const [anotForm, setAnotForm]           = useState({});   // { [guia_id]: {texto,tipo} }
  const [anotEditId, setAnotEditId]       = useState(null); // id da anotação em edição
  const [anotEditForm, setAnotEditForm]   = useState({});   // {texto,tipo}
  const [tissState, setTissState] = useState({
    step:"idle", xmlInput:"", parseResult:null,
    selectedIds:[], analises:null, progresso:0, erroMsg:null, fileName:null,
  });
  const uploadedFiles = useRef(new Set()); // guarda nomes já enviados na sessão
  const tissInterval = useRef(null);
  const dropRef      = useRef(null);
  const fileInputRef = useRef(null);
  const excelInputRef = useRef(null);
  const [modal, setModal]         = useState(null);
  const [formRegra, setFormRegra] = useState(null);
  const [toast, setToast]         = useState(null);
  const [seedLoading, setSeedLoading] = useState(false);
  const [limparLoading, setLimparLoading] = useState(false);

  // ── Dashboard ─────────────────────────────────────────────────────────────
  const [dash, setDash]           = useState(null);
  const [dashLoading, setDashLoading] = useState(false);
  const [dashLastUpdate, setDashLastUpdate] = useState(null);
  const [modalConvenio, setModalConvenio] = useState(null); // { id, nome, cor } | null
  const [convenioDetalhe, setConvenioDetalhe] = useState(null);
  const [convenioLoading, setConvenioLoading] = useState(false);
  const [isMobile, setIsMobile] = useState(typeof window !== "undefined" && window.innerWidth < 768);
  const [contratoIA, setContratoIA] = useState(null);   // { convenio_id, convenio_nome, regras, resumo }
  const [contratoLoading, setContratoLoading] = useState(false);
  const [contratoSelecionadas, setContratoSelecionadas] = useState({}); // { idx: bool }

  // ── Filtros & Ordenação ────────────────────────────────────────────────────
  const [guiasFiltro, setGuiasFiltro] = useState({ busca:"", tipo:"", convenio:"", auth:"", status:"" });
  const [guiasPag, setGuiasPag]       = useState({ page:1, pages:1, total:0, pageSize:25 });
  const [guiasSort,   setGuiasSort]   = useState({ col:"", dir:"asc" });
  const [analFiltro,  setAnalFiltro]  = useState({ busca:"", nivel:"", convenio:"" });
  const [analSort,    setAnalSort]    = useState({ col:"score", dir:"desc" });

  const toggleSort = (setter, col) => setter(p => ({ col, dir: p.col===col && p.dir==="asc" ? "desc" : "asc" }));

  const dashAPI = {
    get: (path) => fetch(
      API_BASE + "/dashboard/" + path,
      { headers: { Authorization: "Bearer " + auth.getToken() } }
    ).then(r => r.json()),
  };

  const abrirModalConvenio = async (cv) => {
    setModalConvenio(cv);
    setConvenioDetalhe(null);
    setConvenioLoading(true);
    try {
      const data = await dashAPI.get(`convenio/${cv.id}`);
      setConvenioDetalhe(data);
    } catch(e) {
      showToast("Erro ao carregar dados do convênio", "err");
    } finally {
      setConvenioLoading(false);
    }
  };

  const carregarDash = async () => {
    setDashLoading(true);
    try {
      const [resumo, porConvenio, porNivel, topRegras, porTipo, evolucao] = await Promise.all([
        dashAPI.get("resumo"),
        dashAPI.get("por-convenio"),
        dashAPI.get("por-nivel"),
        dashAPI.get("top-regras"),
        dashAPI.get("por-tipo"),
        dashAPI.get("evolucao-mensal"),
      ]);
      setDash({ resumo, porConvenio, porNivel, topRegras, porTipo, evolucao });
      setDashLastUpdate(new Date());
    } catch(e) { showToast("Erro ao carregar dashboard: " + e.message, "err"); }
    finally { setDashLoading(false); }
  };
  const SortIcon = ({sort, col}) => sort.col===col ? (sort.dir==="asc" ? " ↑" : " ↓") : " ⇅";

  const showToast = (msg, tipo="ok") => { setToast({msg,tipo}); setTimeout(()=>setToast(null),2800); };

  const limparGuias = async () => {
    const temSelecionadas = selectedGuias.length > 0;
    const msg = temSelecionadas
      ? `Excluir as ${selectedGuias.length} guia(s) selecionada(s)? Esta ação não pode ser desfeita.`
      : `Excluir TODAS as ${guias.length} guias? Esta ação não pode ser desfeita.`;
    if (!window.confirm(msg)) return;
    setLimparLoading(true);
    try {
      const body = temSelecionadas ? { guia_ids: selectedGuias } : {};
      const r = await fetch(`${API_BASE}/guias/limpar`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${auth.getToken()}`, "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Erro ao limpar");
      if (temSelecionadas) {
        setGuias(g => g.filter(x => !selectedGuias.includes(x.id)));
        // Limpar análises e anotações das guias excluídas
        setManualAnalises(prev => {
          if (!prev) return prev;
          const updated = { ...prev };
          selectedGuias.forEach(id => delete updated[id]);
          return Object.keys(updated).length > 0 ? updated : null;
        });
        setAnotacoes(prev => {
          const updated = { ...prev };
          selectedGuias.forEach(id => delete updated[id]);
          return updated;
        });
      } else {
        setGuias([]);
        setManualAnalises(null);
        setAnotacoes({});
      }
      setSelectedGuias([]);
      showToast(`✓ ${data.deletadas} guia(s) excluída(s)`, "ok");
    } catch(e) { showToast("Erro: " + e.message, "err"); }
    finally { setLimparLoading(false); }
  };

  // ── IA: Analisar contrato PDF ──────────────────────────────────────────────
  const analisarContrato = async (convenioId, file) => {
    setContratoLoading(true);
    setContratoIA(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const token = auth.getToken();
      const res = await fetch(`${API_BASE}/convenios/${convenioId}/analisar-contrato`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Erro desconhecido" }));
        throw new Error(typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail));
      }
      const data = await res.json();
      setContratoIA(data);
      // Selecionar todas por padrão
      const sel = {};
      data.regras.forEach((_, i) => { sel[i] = true; });
      setContratoSelecionadas(sel);
      setPage("contrato-revisao");
    } catch(e) {
      showToast("Erro ao analisar contrato: " + e.message, "err");
    } finally {
      setContratoLoading(false);
    }
  };

  const salvarRegrasContrato = async () => {
    if (!contratoIA) return;
    const regrasSelecionadas = contratoIA.regras.filter((_, i) => contratoSelecionadas[i]);
    if (!regrasSelecionadas.length) { showToast("Selecione ao menos uma regra", "err"); return; }
    let salvas = 0, erros = 0;
    for (const r of regrasSelecionadas) {
      try {
        await regrasAPI.criar({
          codigo: r.codigo,
          nome: r.nome,
          descricao: r.descricao || "",
          categoria: r.categoria,
          nivel: r.nivel,
          mensagem: r.mensagem,
          peso: r.peso,
          ativo: true,
          condicao: r.condicao,
          condicao_extra: r.condicao_extra || null,
          convenio_id: contratoIA.convenio_id,
        });
        salvas++;
      } catch(e) {
        erros++;
      }
    }
    await carregarRegras();
    showToast(`✓ ${salvas} regra(s) salva(s)${erros > 0 ? ` · ${erros} já existia(m)` : ""}`, salvas > 0 ? "ok" : "err");
    setContratoIA(null);
    setPage("regras");
  };

  const seedBancoRegras = async () => {
    setSeedLoading(true);
    try {
      const r = await fetch(`${API_BASE}/seed/banco-regras`, {
        method: "POST", headers: { Authorization: `Bearer ${auth.getToken()}` }
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Erro no seed");
      await carregarRegras();
      showToast(`✓ ${data.regras_novas} regras criadas para ${["Bradesco","Unimed","Amil","SulAmérica"].join(", ")}`, "ok");
    } catch(e) { showToast("Erro: " + e.message, "err"); }
    finally { setSeedLoading(false); }
  };

  // ── CSS dinâmico ───────────────────────────────────────────────────────────
  const css = `
html,body,#root{height:100%;width:100%;margin:0;padding:0}
*{box-sizing:border-box;margin:0;padding:0}
::-webkit-scrollbar{width:4px;height:4px}
::-webkit-scrollbar-track{background:${th.bg}}
::-webkit-scrollbar-thumb{background:${th.scrollbar};border-radius:2px}
.gg-grid{position:fixed;inset:0;pointer-events:none;z-index:0;
  background-image:linear-gradient(${th.grid} 1px,transparent 1px),linear-gradient(90deg,${th.grid} 1px,transparent 1px);
  background-size:36px 36px}
.card{background:${th.bgCard};border:1px solid ${th.border};border-radius:8px}
.card-hover{transition:border-color .2s,box-shadow .2s}
.card-hover:hover{border-color:${isDark?"#2d4058":"#94a3b8"};box-shadow:0 2px 24px rgba(0,0,0,.12)}
.btn{padding:8px 18px;border-radius:6px;font-family:'Inter',sans-serif;font-size:12px;font-weight:600;cursor:pointer;border:none;transition:all .18s;letter-spacing:.05em;text-transform:uppercase}
.btn-amber{background:linear-gradient(135deg,#f59e0b,#d97706);color:#000}
.btn-amber:hover{box-shadow:0 4px 20px rgba(245,158,11,.35);transform:translateY(-1px)}
.btn-amber:disabled{opacity:.3;cursor:not-allowed;transform:none;box-shadow:none}
.btn-danger{background:rgba(220,38,38,0.12);color:#f87171;border:1px solid rgba(220,38,38,0.35)}
.btn-danger:hover:not(:disabled){background:rgba(220,38,38,0.22);box-shadow:0 2px 12px rgba(220,38,38,.25)}
.btn-danger:disabled{opacity:.3;cursor:not-allowed}
.btn-ghost{background:transparent;border:1px solid ${th.border};color:${th.textMid}}
.btn-ghost:hover{border-color:#f59e0b66;color:#f59e0b}
.btn-danger{background:rgba(220,38,38,.1);border:1px solid rgba(220,38,38,.3);color:${th.dangerText}}
.btn-danger:hover{background:rgba(220,38,38,.2)}
.btn-teal{background:rgba(20,184,166,.1);border:1px solid rgba(20,184,166,.3);color:${th.tealText}}
.btn-teal:hover{background:rgba(20,184,166,.2)}
.btn-pdf{background:rgba(220,38,38,.08);border:1px solid rgba(220,38,38,.3);color:${th.dangerText}}
.btn-pdf:hover{background:rgba(220,38,38,.18)}
.btn-pdf:disabled{opacity:.35;cursor:not-allowed}
.btn-excel{background:rgba(22,163,74,.08);border:1px solid rgba(22,163,74,.3);color:#16a34a}
.btn-excel:hover{background:rgba(22,163,74,.18)}
.btn-excel:disabled{opacity:.35;cursor:not-allowed}
@keyframes spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
@keyframes fadeUp{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:translateY(0)}}
@keyframes shieldPulse{0%,100%{filter:drop-shadow(0 0 6px rgba(245,158,11,0.5))}50%{filter:drop-shadow(0 0 18px rgba(245,158,11,0.9))}}
@keyframes scanline{0%{transform:translateY(-100%)}100%{transform:translateY(100vh)}}
@keyframes floatDot{0%,100%{transform:translateY(0) scale(1);opacity:.3}50%{transform:translateY(-14px) scale(1.15);opacity:.7}}
@keyframes dots{0%,80%,100%{opacity:.2;transform:scale(.8)}40%{opacity:1;transform:scale(1)}}
@keyframes bar1{0%,100%{height:6px}50%{height:12px}}
@keyframes bar2{0%,100%{height:10px}50%{height:4px}}
@keyframes bar3{0%,100%{height:8px}50%{height:14px}}
.login-card{animation:fadeUp .55s cubic-bezier(.22,.68,0,1.2) forwards}
.shield-anim{animation:shieldPulse 2.8s ease-in-out infinite}
.spin{display:inline-block;animation:spin .7s linear infinite}
.btn-sm{padding:5px 11px;font-size:11px}
.badge{display:inline-flex;align-items:center;padding:2px 8px;border-radius:3px;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;font-family:'Inter',sans-serif}
.nav-tab{padding:8px 18px;background:transparent;border:none;border-bottom:2px solid transparent;color:${th.textDim};font-family:'Inter',sans-serif;font-size:12px;letter-spacing:.04em;text-transform:uppercase;cursor:pointer;transition:all .18s;white-space:nowrap}
.nav-tab.on{color:#f59e0b;border-bottom-color:#f59e0b}
.nav-tab:hover:not(.on){color:${th.textMid}}
.side-btn{width:44px;height:44px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:16px;cursor:pointer;border:1px solid transparent;transition:all .18s;color:${th.sideIcon}}
.side-btn.on{background:rgba(245,158,11,.12);border-color:rgba(245,158,11,.3);color:${th.accent}}
.side-btn:hover:not(.on){background:rgba(128,128,128,.08);color:${th.textMid}}
.inp{background:${th.bgInput};border:1px solid ${th.border};border-radius:5px;color:${th.text};font-family:'Inter',sans-serif;font-size:13px;padding:8px 10px;width:100%;outline:none;transition:border-color .18s}
.inp:focus{border-color:#f59e0b88}
.sel{background:${th.bgInput};border:1px solid ${th.border};border-radius:5px;color:${th.text};font-family:'Inter',sans-serif;font-size:13px;padding:8px 10px;width:100%;outline:none;cursor:pointer}
.sel:focus{border-color:#f59e0b88}
.lbl{font-size:11px;color:${th.textDim};text-transform:uppercase;letter-spacing:.1em;margin-bottom:5px;display:block;font-weight:700}
.rule-head{padding:10px 16px;border-bottom:1px solid ${th.borderSub};display:grid;grid-template-columns:52px 1fr 110px 70px 80px;align-items:center;gap:0 16px;font-size:11px;color:${th.textFaint};text-transform:uppercase;letter-spacing:0.1em;font-weight:700}
.rule-row{padding:14px 16px;border-bottom:1px solid ${th.borderSub};display:grid;grid-template-columns:52px 1fr 110px 70px 80px;align-items:center;gap:0 16px;transition:background .15s}
.rule-row:hover{background:rgba(245,158,11,.03)}
.rule-row:last-child{border-bottom:none}
.tog{width:36px;height:20px;border-radius:10px;cursor:pointer;position:relative;transition:background .2s;flex-shrink:0;border:none}
.tog.on{background:#f59e0b}
.tog.off{background:${th.border}}
.tog::after{content:'';position:absolute;top:3px;width:14px;height:14px;border-radius:50%;background:#fff;transition:left .2s}
.tog.on::after{left:19px}
.tog.off::after{left:3px}
.trow{padding:14px 16px;border-bottom:1px solid ${th.borderSub};display:grid;grid-template-columns:34px 1fr 130px 90px 120px 140px 100px;align-items:center;gap:0 20px;transition:background .18s}
.trow:hover{background:rgba(245,158,11,.04)}
.trow:last-child{border-bottom:none}
.chk{width:16px;height:16px;border:1px solid ${th.border};border-radius:3px;display:flex;align-items:center;justify-content:center;cursor:pointer;transition:all .18s;flex-shrink:0}
.chk.on{background:#f59e0b;border-color:#f59e0b}
.pbar{height:5px;background:${th.borderSub};border-radius:3px;overflow:hidden}
.pfill{height:100%;background:linear-gradient(90deg,#f59e0b,#fcd34d);border-radius:3px;transition:width .1s linear;box-shadow:0 0 10px rgba(245,158,11,.4)}
.fade{animation:fadeUp .28s ease}
@keyframes fadeUp{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
.pulse{animation:pulse 2s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
.modal-bg{position:fixed;inset:0;background:${th.modalBg};backdrop-filter:blur(5px);z-index:200;display:flex;align-items:center;justify-content:center;padding:16px}
.modal{background:${th.bgCard};border:1px solid ${th.border};border-radius:10px;padding:26px;width:640px;max-width:100%;max-height:90vh;overflow-y:auto;box-shadow:0 24px 80px rgba(0,0,0,.4)}
.score-ring{width:72px;height:72px;border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center;border:2.5px solid;flex-shrink:0}
.metric{padding:16px 18px;border-radius:8px;border:1px solid ${th.border};background:${th.bgCard};position:relative;overflow:hidden}
.m-accent{position:absolute;top:0;left:0;right:0;height:2px;opacity:.65}
.st{font-size:11px;color:${th.textDim};text-transform:uppercase;letter-spacing:.12em;margin-bottom:8px;font-weight:700}
.dropzone{border:2px dashed ${th.border};border-radius:10px;padding:40px 24px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;transition:all .2s;cursor:pointer;text-align:center}
.dropzone:hover{border-color:#f59e0b66;background:rgba(245,158,11,.04)}
.log-line{padding:5px 10px;border-radius:4px;font-size:12px;display:flex;align-items:flex-start;gap:8px;margin-bottom:3px}
.xml-ed{background:${th.logBg};border:1px solid ${th.border};border-radius:6px;padding:12px;font-family:'JetBrains Mono',monospace;font-size:12px;color:${th.logText};width:100%;resize:vertical;outline:none;min-height:180px;line-height:1.6}
/* ── MOBILE (max 768px) ─────────────────────────────────────────── */
@media (max-width: 768px) {
  .gg-sidebar     { display: none !important; }
  .gg-bottom-nav  { display: flex !important; }
  .gg-header-sub, .gg-header-rules { display: none !important; }
  .gg-content     { padding: 14px 12px 82px 12px !important; }
  .gg-header      { padding: 0 14px !important; height: 50px !important; }
  .gg-toast       { bottom: 76px !important; right: 12px !important; left: 12px !important; width: auto !important; }
  .gg-kpi-grid,
  .gg-metric-grid { grid-template-columns: 1fr 1fr !important; }
  .gg-dash-grid   { grid-template-columns: 1fr !important; }
  .gg-col2        { grid-template-columns: 1fr !important; }
  .gg-chart-wrap  { min-width: 0; overflow-x: auto; }
  .rule-head   { display: none !important; }
  .rule-row    { grid-template-columns: 44px 1fr 80px !important; }
  .rule-row > div:nth-child(4), .rule-row > div:nth-child(5) { display: none !important; }
  .trow        { grid-template-columns: 26px 1fr 90px !important; gap: 0 10px !important; padding: 10px 12px !important; }
  .trow > div:nth-child(3), .trow > div:nth-child(4),
  .trow > div:nth-child(6), .trow > div:nth-child(7) { display: none !important; }
  .modal       { width: 100% !important; padding: 16px !important; }
  .score-ring  { width: 54px !important; height: 54px !important; }
}
`;

  // ── Boot ───────────────────────────────────────────────────────────────────
  useEffect(() => {
    // Verificar se há token de confirmação ou reset na URL
    const params = new URLSearchParams(window.location.search);
    const confirmToken = params.get("token");
    const path = window.location.pathname;

    if (path === "/nova-senha" && confirmToken) {
      setNovaSenhaToken(confirmToken);
      setNovaSenhaState("form");
      setAuthChecked(true);
      return;
    }

    if (path === "/confirmar" && confirmToken) {
      setConfirmState("loading");
      setAuthChecked(true);
      fetch(`${API_BASE}/auth/confirm-email?token=${confirmToken}`, { method: "POST" })
        .then(r => r.json())
        .then(data => {
          if (data.ok) { setConfirmState("ok"); setConfirmMsg(data.msg); }
          else { setConfirmState("err"); setConfirmMsg(data.detail || "Erro ao confirmar."); }
        })
        .catch(() => { setConfirmState("err"); setConfirmMsg("Erro ao conectar ao servidor."); });
      return;
    }

    if (auth.isLogged()) {
      authAPI.me().then(u => setUser(u)).catch(() => auth.clear()).finally(() => setAuthChecked(true));
    } else { setAuthChecked(true); }
  }, []);

  useEffect(() => {
    if (user) {
      carregarRegras();
      carregarGuias();
      carregarAnalisesRecentes();
      carregarTodasAnotacoes();
    }
  }, [user]);
  useEffect(() => { if (user && page === "guias") carregarGuias(); }, [page]);
  useEffect(() => {
    const onResize = () => setIsMobile(window.innerWidth < 768);
    window.addEventListener("resize", onResize);
    let meta = document.querySelector("meta[name=viewport]");
    if (!meta) { meta = document.createElement("meta"); meta.name = "viewport"; document.head.appendChild(meta); }
    meta.content = "width=device-width, initial-scale=1, maximum-scale=1";
    return () => window.removeEventListener("resize", onResize);
  }, []);
  useEffect(() => { if (user && page === "dashboard" && !dash) carregarDash(); }, [page, user]);

  const carregarGuias = async (pageNum = 1) => {
    setGuiasLoading(true);
    try {
      const res = await guiasAPI.listar({ page: pageNum, page_size: guiasPag.pageSize });
      setGuias(res.items || res);
      if (res.total !== undefined) {
        setGuiasPag(p => ({ ...p, page: res.page ?? pageNum, pages: res.pages ?? 1, total: res.total ?? 0 }));
      }
    }
    catch(e) { showToast("Erro ao carregar guias: " + e.message, "err"); }
    finally { setGuiasLoading(false); }
  };

  const carregarAnalisesRecentes = async () => {
    try {
      // Busca analises e guias em paralelo para evitar problema de closure stale
      // Busca análises e todas as páginas de guias
      const primeiraPage = await guiasAPI.listar({ page: 1, page_size: 100 });
      const totalPages = primeiraPage.pages || 1;
      const todasGuiasPromises = [Promise.resolve(primeiraPage)];
      for (let p = 2; p <= totalPages; p++) {
        todasGuiasPromises.push(guiasAPI.listar({ page: p, page_size: 100 }));
      }
      const [analises, ...restPages] = await Promise.all([
        analiseAPI.recentes(),
        ...todasGuiasPromises.slice(1),
      ]);
      if (!analises || !analises.length) return;

      const todasGuias = [
        ...(primeiraPage.items || []),
        ...restPages.flatMap(r => r.items || []),
      ];
      const guiasMap = {};
      todasGuias.forEach(g => { guiasMap[g.id] = g; });

      const res = {};
      analises.forEach(a => {
        const guia = guiasMap[a.guia_id];
        if (!guia) return;
        const cv = convenios.find(c => c.id === guia.convenio_id);
        res[a.guia_id] = {
          guia: {
            id: guia.id,
            paciente: guia.paciente_nome,
            numero_guia: guia.numero_guia,
            convenio: cv?.nome || "",
            convenioId: guia.convenio_id,
            valorTotal: parseFloat(guia.valor_total || 0),
            dataAtendimento: guia.data_atendimento,
            tipoAtendimento: guia.tipo_atendimento,
            cid: guia.cid_principal,
            origem: guia.origem,
            autorizacao: guia.numero_autorizacao || null,
            diasInternacao: guia.dias_internacao || 0,
            procedimentos: (guia.procedimentos || []).map(p => ({
              codigo: p.codigo, descricao: p.descricao, valor: parseFloat(p.valor || 0)
            })),
          },
          riscos: a.riscos || [],
          score: a.score,
          nivel: a.nivel,
          analise_id: a.id,
        };
      });
      if (Object.keys(res).length > 0) {
        setManualAnalises(res);
      }
    } catch(e) {
      console.error("Erro ao carregar análises recentes:", e.message);
    }
  };

  const carregarTodasAnotacoes = async () => {
    try {
      const grupos = await anotacoesAPI.todas();
      if (grupos && Object.keys(grupos).length > 0) {
        setAnotacoes(prev => ({ ...prev, ...grupos }));
      }
    } catch(e) {
      console.warn("Erro ao carregar anotações:", e.message);
    }
  };

  const carregarRegras = async () => {
    try {
      const [regs, convs] = await Promise.all([
        regrasAPI.listar(),
        fetch(`${API_BASE}/convenios`, {
          headers: { Authorization: `Bearer ${auth.getToken()}` }
        }).then(r => r.ok ? r.json() : []),
      ]);
      setConvenios(convs);
      const db = { global: { id:"global", nome:"Regras Globais", cor:"#94a3b8", regras:[] } };
      convs.forEach(c => { db[c.id] = { id:c.id, nome:c.nome, cor:c.cor||"#94a3b8", regras:[] }; });
      regs.forEach(r => {
        const key = r.convenio_id || "global";
        if (db[key]) db[key].regras.push({ ...r, condicaoExtra: r.condicao_extra || null });
      });
      setRulesDB(db);
    } catch(e) { showToast("Erro ao carregar regras: " + e.message, "err"); }
  };

  // ── Login ──────────────────────────────────────────────────────────────────
  const handleRegister = async () => {
    if (!registerForm.nome || !registerForm.email || !registerForm.password || !registerForm.tenant_nome) {
      setRegisterMsg({ tipo:"err", txt:"Preencha todos os campos obrigatórios." });
      return;
    }
    setLoginLoading(true); setRegisterMsg(null);
    try {
      await authAPI.register(registerForm);
      setRegisterMsg({ tipo:"ok", txt:"Cadastro realizado! Verifique seu e-mail e clique no link de confirmação para ativar sua conta." });
      setRegisterForm({ nome:"", email:"", password:"", tenant_nome:"", tenant_cnpj:"" });
    } catch(e) {
      setRegisterMsg({ tipo:"err", txt: e.message });
    } finally { setLoginLoading(false); }
  };

  const handleLogin = async () => {
    setLoginLoading(true); setLoginError(null);
    try { await authAPI.login(loginForm.email, loginForm.password); setUser(await authAPI.me()); }
    catch(e) { setLoginError(e.message); }
    finally { setLoginLoading(false); }
  };

  const handleReset = async () => {
    if (!resetEmail) { setResetMsg({tipo:"err", txt:"Informe o e-mail cadastrado."}); return; }
    const apiUrl = API_BASE + "/auth/reset-password";
    try {
      await fetch(apiUrl, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({email: resetEmail}),
      });
      setResetMsg({tipo:"ok", txt:"Se o e-mail estiver cadastrado, você receberá as instruções em breve."});
    } catch(e) {
      setResetMsg({tipo:"err", txt:"Erro ao solicitar redefinição."});
    }
  };

  // ── TISS ───────────────────────────────────────────────────────────────────
  const _processarUmXML = async (file) => {
    const xmlText = await file.text();
    const isTISS = xmlText.includes("mensagemTISS") || xmlText.includes("ans:") ||
                   xmlText.includes("prestadorParaOperadora") || xmlText.includes("loteGuias") ||
                   xmlText.includes("guiaSP-SADT") || xmlText.includes("guiaInternacao") ||
                   xmlText.includes("guiaHonorario") || xmlText.includes("guiaConsulta");
    if (!isTISS) throw new Error(`"${file.name}" não está no padrão TISS/ANS.`);

    const uploadResult = await guiasAPI.uploadTISS(file);
    if (!uploadResult.guia_ids?.length) throw new Error(`Nenhuma guia extraída de "${file.name}"`);

    return uploadResult;
  };

  const handleFileDrop = useCallback(async (e) => {
    e.preventDefault();
    const files = Array.from(e.dataTransfer?.files || e.target?.files || []).filter(f => f.name.toLowerCase().endsWith(".xml"));
    if (!files.length) return;

    // Reset file input so the same files can be selected again
    if (fileInputRef.current) fileInputRef.current.value = "";

    // Filtrar arquivos já enviados nesta sessão
    const novos = files.filter(f => {
      if (uploadedFiles.current.has(f.name)) {
        showToast(`"${f.name}" já foi importado nesta sessão. Clique em ↺ Novo lote para reimportar.`, "err");
        return false;
      }
      return true;
    });
    if (!novos.length) return;
    const filesToProcess = novos;

    // ── Upload de 1 ou múltiplos XMLs — sem análise automática ─────────────────
    let totalGuias = 0, erros = [];

    for (let i = 0; i < filesToProcess.length; i++) {
      const file = filesToProcess[i];
      const prog = Math.round(10 + (i / filesToProcess.length) * 85);
      setTissState(p => ({ ...p, step:"analyzing", progresso: prog,
        fileName: filesToProcess.length > 1
          ? `${file.name} (${i+1}/${filesToProcess.length})`
          : file.name }));
      try {
        const uploadResult = await _processarUmXML(file);
        uploadedFiles.current.add(file.name);
        totalGuias += uploadResult.guias_salvas || 0;
      } catch(e) {
        erros.push(`${file.name}: ${e.message}`);
      }
    }

    setTissState(p => ({ ...p, step:"idle", progresso:0, fileName:null }));
    await carregarGuias();
    setDash(null); carregarDash();

    if (erros.length && totalGuias === 0) {
      showToast(`Erro: ${erros[0]}`, "err");
    } else {
      const dupMsg = erros.length ? ` · ${erros.length} erro(s)` : "";
      showToast(`✓ ${totalGuias} guia(s) importadas${dupMsg} — selecione e clique em Analisar`, "ok");
      setPage("guias"); // redireciona para Fila Manual
    }
  }, [rulesDB, convenios]);

  const handleExcelUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!excelInputRef.current) return;
    excelInputRef.current.value = "";
    if (!file) return;
    setExcelLoading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(`${API_BASE}/guias/upload-excel`, {
        method: "POST",
        headers: { Authorization: `Bearer ${auth.getToken()}` },
        body: form,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Erro ao importar planilha");
      }
      const data = await res.json();
      const dup = data.guias_extraidas - data.guias_salvas;
      const msg = dup > 0
        ? `${data.guias_salvas} guia(s) importadas · ${dup} duplicada(s) ignorada(s)`
        : `✓ ${data.guias_salvas} guia(s) importadas da planilha`;
      showToast(msg, data.guias_salvas > 0 ? "ok" : "err");

      // Executar análise automática nas guias importadas (igual ao XML TISS)
      if (data.guia_ids && data.guia_ids.length > 0) {
        try {
          const analise = await analiseAPI.executar(data.guia_ids);
          const res2 = {};
          analise.analises.forEach(a => {
            res2[a.guia_id] = {
              guia: { id: a.guia_id, paciente: a.paciente_nome || a.guia_id, convenioId: a.convenio_id || "global",
                dataAtendimento: a.data_atendimento || "", tipoAtendimento: a.tipo_atendimento || "", cid: a.cid_principal || "",
                procedimentos: a.procedimentos || [], autorizacao: a.numero_autorizacao || null,
                diasInternacao: a.dias_internacao || 0, valorTotal: parseFloat(a.valor_total || 0), origem: "manual" },
              riscos: a.riscos, score: a.score, nivel: a.nivel, analise_id: a.id,
            };
          });
          // Enriquece com detalhes completos das guias (valor_total, convenio, etc.)
          const detalhes = await Promise.allSettled(data.guia_ids.map(id => guiasAPI.obter(id)));
          detalhes.forEach((r, i) => {
            if (r.status === "fulfilled") {
              const g = r.value; const id = data.guia_ids[i];
              if (res2[id]) {
                const cv = rulesDB[g.convenio_id] || convenios.find(c => c.id === g.convenio_id);
                res2[id].guia = { id: g.id, paciente: g.paciente_nome, convenio: cv?.nome || "", convenioId: g.convenio_id,
                  dataAtendimento: g.data_atendimento, tipoAtendimento: g.tipo_atendimento, cid: g.cid_principal,
                  procedimentos: (g.procedimentos || []).map(p => ({ codigo: p.codigo, descricao: p.descricao, valor: parseFloat(p.valor) })),
                  autorizacao: g.numero_autorizacao || null, diasInternacao: g.dias_internacao || 0,
                  valorTotal: parseFloat(g.valor_total || 0), numero_guia: g.numero_guia, origem: "manual" };
              }
            }
          });
          setManualAnalises(prev => ({ ...(prev || {}), ...res2 }));
          showToast(`\u2713 Análise concluída: ${analise.analises.length} guia(s)`, "ok");
        } catch(e) {
          showToast("Guias importadas, mas erro na análise: " + e.message, "err");
        }
      }

      await carregarGuias();
      setDash(null); carregarDash();
    } catch(e) {
      showToast("Erro: " + e.message, "err");
    } finally {
      setExcelLoading(false);
    }
  };

  const downloadExcelTemplate = async () => {
    try {
      const token = auth.getToken();
      const res = await fetch(`${API_BASE}/guias/template-excel`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Erro ao baixar template");
      const arrayBuffer = await res.arrayBuffer();
      const blob = new Blob([arrayBuffer], {
        type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "GlosaGuard_Template.xlsx";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast("Template baixado com sucesso", "ok");
    } catch(e) {
      showToast("Erro ao baixar template: " + e.message, "err");
    }
  };

  const tissReset = () => { clearInterval(tissInterval.current); uploadedFiles.current.clear(); setTissState({ step:"idle", xmlInput:"", parseResult:null, selectedIds:[], analises:null, progresso:0, erroMsg:null, fileName:null }); };

  // ── Manual analisar ────────────────────────────────────────────────────────
  const manualAnalisar = async () => {
    if (!selectedGuias.length) return;
    setManualAnalisando(true); setManualProgresso(0); setManualAnalises(null);
    const MSGS = [
      "Carregando guias selecionadas...",
      "Aplicando regras globais...",
      "Verificando autorizações...",
      "Checando compatibilidade CID...",
      "Analisando valores e limites...",
      "Calculando scores de risco...",
      "Consolidando resultados...",
    ];
    let prog = 0; let msgIdx = 0;
    setManualMsgAnalise(MSGS[0]);
    manualInterval.current = setInterval(() => {
      prog = Math.min(prog + 8, 85);
      setManualProgresso(prog);
      msgIdx = Math.min(Math.floor(prog / 14), MSGS.length - 1);
      setManualMsgAnalise(MSGS[msgIdx]);
    }, 140);
    try {
      const resultado = await analiseAPI.executar(selectedGuias);
      clearInterval(manualInterval.current); setManualProgresso(100);
      const res = {};
      resultado.analises.forEach(a => {
        const guia = guias.find(g => g.id === a.guia_id) || { id: a.guia_id };
        const cv = rulesDB[guia.convenio_id] || convenios.find(c => c.id === guia.convenio_id);
        res[a.guia_id] = { guia:{ id:guia.id, paciente:guia.paciente_nome||guia.id, convenio:cv?.nome||"",
          convenioId:guia.convenio_id, dataAtendimento:guia.data_atendimento, tipoAtendimento:guia.tipo_atendimento,
          cid:guia.cid_principal, procedimentos:(guia.procedimentos||[]).map(p=>({codigo:p.codigo,descricao:p.descricao,valor:parseFloat(p.valor)})),
          autorizacao:guia.numero_autorizacao||null, diasInternacao:guia.dias_internacao||0,
          valorTotal:parseFloat(guia.valor_total||0), numero_guia:guia.numero_guia, origem:guia.origem },
          riscos:a.riscos, score:a.score, nivel:a.nivel, analise_id:a.id };
      });
      setManualAnalises(res); setManualAnalisando(false); setPage("analise");
      setDash(null); carregarDash(); // auto-refresh dashboard
    } catch(e) { clearInterval(manualInterval.current); showToast("Erro: " + e.message, "err"); setManualAnalisando(false); }
  };

  // ── PDF ────────────────────────────────────────────────────────────────────
  const exportarPDF = async (guia, analise) => {
    if (!analise.analise_id) { showToast("Execute a análise primeiro", "err"); return; }
    setPdfLoading(p => ({...p, [guia.id]: true}));
    try { await relatorioAPI.downloadPDF(analise.analise_id, `GlosaGuard_${guia.numero_guia||guia.id}.pdf`); showToast("PDF baixado", "ok"); }
    catch(e) { showToast("Erro PDF: " + e.message, "err"); }
    finally { setPdfLoading(p => ({...p, [guia.id]: false})); }
  };

  const exportarLotePDF = async (analises) => {
    const ids = Object.values(analises).map(a => a.analise_id).filter(Boolean);
    if (!ids.length) { showToast("Nenhuma análise disponível", "err"); return; }
    try { await relatorioAPI.downloadLote(ids, "GlosaGuard_Lote.zip"); showToast("ZIP baixado", "ok"); }
    catch(e) { showToast("Erro lote: " + e.message, "err"); }
  };

  const exportarExcel = async () => {
    setExcelLoading(true);
    try {
      await relatorioAPI.downloadExcel(`GlosaGuard_Relatorio_${new Date().toISOString().slice(0,10)}.xlsx`);
      showToast("Excel baixado", "ok");
    } catch(e) { showToast("Erro Excel: " + e.message, "err"); }
    finally { setExcelLoading(false); }
  };

  // ── Anotações ──────────────────────────────────────────────────────────────
  const TIPOS_ANOTACAO = [
    { value:"OBSERVACAO",   label:"Observação",    cor:"#64748b" },
    { value:"JUSTIFICATIVA",label:"Justificativa", cor:"#2563eb" },
    { value:"RECURSO",      label:"Recurso",       cor:"#ca8a04" },
    { value:"PENDENCIA",    label:"Pendência",     cor:"#dc2626" },
    { value:"RESOLUCAO",    label:"Resolução",     cor:"#16a34a" },
  ];

  const carregarAnotacoes = async (guiaId) => {
    setAnotLoading(p => ({...p,[guiaId]:true}));
    try {
      const data = await anotacoesAPI.listar(guiaId);
      setAnotacoes(p => ({...p,[guiaId]:data}));
    } catch(e) { showToast("Erro ao carregar anotações", "err"); }
    finally { setAnotLoading(p => ({...p,[guiaId]:false})); }
  };

  const salvarAnotacao = async (guiaId, tipo, texto) => {
    if (!texto?.trim()) return;
    try {
      const nova = await anotacoesAPI.criar({ guia_id: guiaId, tipo: tipo||"OBSERVACAO", texto: texto.trim() });
      setAnotacoes(p => ({...p,[guiaId]:[nova,...(p[guiaId]||[])]}));
      showToast("Anotação salva", "ok");
    } catch(e) { showToast("Erro: " + e.message, "err"); }
  };

  const salvarEdicao = async (anotId, tipo, texto) => {
    if (!texto?.trim()) return;
    const guiaId = Object.keys(anotacoes).find(gid=>(anotacoes[gid]||[]).some(a=>a.id===anotId));
    try {
      const upd = await anotacoesAPI.atualizar(anotId, { tipo, texto: texto.trim() });
      if (guiaId) setAnotacoes(p => ({...p,[guiaId]:(p[guiaId]||[]).map(a=>a.id===anotId?upd:a)}));
      setAnotEditId(null);
      showToast("Anotação atualizada", "ok");
    } catch(e) { showToast("Erro: " + e.message, "err"); }
  };

  const excluirAnotacao = async (anotId, guiaId) => {
    if (!window.confirm("Excluir esta anotação?")) return;
    try {
      await anotacoesAPI.deletar(anotId);
      setAnotacoes(p => ({...p,[guiaId]:(p[guiaId]||[]).filter(a=>a.id!==anotId)}));
      showToast("Anotação excluída", "ok");
    } catch(e) { showToast("Erro: " + e.message, "err"); }
  };

  // ── Rules CRUD ─────────────────────────────────────────────────────────────
  const openNew = (cid) => {
    // Gerar prefixo baseado no nome do convênio
    let pfx;
    if (cid === "global") {
      pfx = "GL";
    } else {
      const nomeConv = rulesDB[cid]?.nome || "";
      // Pegar até 2 letras significativas do nome (ignorar artigos)
      const palavras = nomeConv.replace(/\b(de|do|da|dos|das|e|em|a|o|an)\b/gi, "").trim().split(/\s+/);
      if (palavras.length >= 2) {
        pfx = (palavras[0][0] + palavras[1][0]).toUpperCase();
      } else {
        pfx = nomeConv.slice(0, 2).toUpperCase();
      }
    }
    const n = (rulesDB[cid]?.regras.length||0)+1;
    setFormRegra({ ...JSON.parse(JSON.stringify(EMPTY_RULE)), id:`${pfx}-${String(n).padStart(3,"0")}` });
    setModal({ mode:"new", convenioId:cid });
  };
  const openEdit = (cid, r) => { setFormRegra(JSON.parse(JSON.stringify(r))); setModal({ mode:"edit", convenioId:cid }); };
  const saveRegra = async () => {
    if (!formRegra.id||!formRegra.nome) { showToast("ID e nome obrigatórios","err"); return; }
    try {
      const p = { codigo:formRegra.id, nome:formRegra.nome, descricao:formRegra.descricao||"",
        categoria:formRegra.categoria, nivel:formRegra.nivel, mensagem:formRegra.mensagem,
        peso:formRegra.peso, ativo:formRegra.ativo, condicao:formRegra.condicao,
        condicao_extra:formRegra.condicaoExtra||null, convenio_id:modal.convenioId==="global"?null:modal.convenioId };
      if (modal.mode==="new") await regrasAPI.criar(p); else await regrasAPI.atualizar(formRegra.id, p);
      await carregarRegras(); setModal(null); setFormRegra(null);
      showToast(modal.mode==="new"?"Regra criada":"Regra atualizada","ok");
    } catch(e) { showToast("Erro: " + e.message, "err"); }
  };
  const deleteRegra = async (cid, rid) => { try { await regrasAPI.deletar(rid); await carregarRegras(); showToast("Regra removida","ok"); } catch(e) { showToast("Erro: "+e.message,"err"); } };
  const toggleRegra = async (cid, rid) => { try { await regrasAPI.toggle(rid); await carregarRegras(); } catch(e) { showToast("Erro: "+e.message,"err"); } };
  const updCond = (which, key, val) => setFormRegra(p => {
    if(which==="p") return {...p,condicao:{...p.condicao,[key]:val}};
    return {...p,condicaoExtra:{...(p.condicaoExtra||{campo:"tipoAtendimento",operador:"igual",valor:""}),[key]:val}};
  });

  // ── Derived ────────────────────────────────────────────────────────────────
  const totalRegras = Object.values(rulesDB).reduce((a,c)=>a+c.regras.length,0);
  const regraAtivas = Object.values(rulesDB).reduce((a,c)=>a+c.regras.filter(r=>r.ativo).length,0);
  const mRiscos     = manualAnalises ? Object.values(manualAnalises).reduce((a,r)=>a+r.riscos.length,0) : 0;
  const mGuiasRisco = manualAnalises ? Object.values(manualAnalises).filter(r=>r.riscos.length>0).length : 0;
  const mValorRisco = manualAnalises ? Object.values(manualAnalises).filter(r=>r.riscos.length>0).reduce((a,r)=>a+r.guia.valorTotal,0) : 0;
  const mCriticos   = manualAnalises ? Object.values(manualAnalises).filter(r=>r.nivel==="CRITICO").length : 0;

  // ── Guias filtradas/ordenadas ──────────────────────────────────────────────
  const guiasFiltradas = (() => {
    let list = [...guias];
    const {busca, tipo, convenio, auth: authF} = guiasFiltro;
    if (busca)    list = list.filter(g => g.paciente_nome?.toLowerCase().includes(busca.toLowerCase()) || g.numero_guia?.toLowerCase().includes(busca.toLowerCase()));
    if (tipo)     list = list.filter(g => g.tipo_atendimento === tipo);
    if (convenio) list = list.filter(g => g.convenio_id === convenio);
    if (authF === "sim")  list = list.filter(g => g.numero_autorizacao);
    if (authF === "nao")  list = list.filter(g => !g.numero_autorizacao);
    const {status: statusF} = guiasFiltro;
    if (statusF) list = list.filter(g => (g.status||"PENDENTE") === statusF);
    const {col, dir} = guiasSort;
    if (col) {
      list.sort((a, b) => {
        let va = col==="valor" ? parseFloat(a.valor_total||0) : col==="paciente" ? (a.paciente_nome||"") : col==="tipo" ? (a.tipo_atendimento||"") : col==="cid" ? (a.cid_principal||"") : col==="status" ? (a.status||"PENDENTE") : 0;
        let vb = col==="valor" ? parseFloat(b.valor_total||0) : col==="paciente" ? (b.paciente_nome||"") : col==="tipo" ? (b.tipo_atendimento||"") : col==="cid" ? (b.cid_principal||"") : col==="status" ? (b.status||"PENDENTE") : 0;
        if (typeof va === "string") return dir==="asc" ? va.localeCompare(vb) : vb.localeCompare(va);
        return dir==="asc" ? va-vb : vb-va;
      });
    }
    return list;
  })();

  // ── Analises filtradas/ordenadas ───────────────────────────────────────────
  const analFiltradas = (() => {
    if (!manualAnalises) return [];
    let list = Object.values(manualAnalises);
    const {busca, nivel, convenio} = analFiltro;
    if (busca)    list = list.filter(a => a.guia?.paciente?.toLowerCase().includes(busca.toLowerCase()) || a.guia?.numero_guia?.toLowerCase().includes(busca.toLowerCase()));
    if (nivel)    list = list.filter(a => a.nivel === nivel);
    if (convenio) list = list.filter(a => a.guia?.convenioId === convenio);
    const {col, dir} = analSort;
    const NIVEL_ORD = {"CRITICO":4,"ALTO":3,"MEDIO":2,"BAIXO":1,"":0};
    list.sort((a, b) => {
      let va = col==="score" ? (a.score||0) : col==="valor" ? (a.guia?.valorTotal||0) : col==="nivel" ? (NIVEL_ORD[a.nivel]||0) : col==="paciente" ? (a.guia?.paciente||"") : (a.score||0);
      let vb = col==="score" ? (b.score||0) : col==="valor" ? (b.guia?.valorTotal||0) : col==="nivel" ? (NIVEL_ORD[b.nivel]||0) : col==="paciente" ? (b.guia?.paciente||"") : (b.score||0);
      if (typeof va === "string") return dir==="asc" ? va.localeCompare(vb) : vb.localeCompare(va);
      return dir==="asc" ? va-vb : vb-va;
    });
    return list;
  })();
  const tAn   = tissState.analises;
  const tRiscos     = tAn ? Object.values(tAn).reduce((a,r)=>a+r.riscos.length,0) : 0;
  const tGuiasRisco = tAn ? Object.values(tAn).filter(r=>r.riscos.length>0).length : 0;
  const tValorRisco = tAn ? Object.values(tAn).filter(r=>r.riscos.length>0).reduce((a,r)=>a+r.guia.valorTotal,0) : 0;
  const tCriticos   = tAn ? Object.values(tAn).filter(r=>r.nivel==="CRITICO").length : 0;

  // ── Subcomponentes ─────────────────────────────────────────────────────────
  const MetricCard = ({l,v,c,s}) => (
    <div className="metric">
      <div className="m-accent" style={{background:c}}/>
      <div className="st">{l}</div>
      <div style={{fontFamily:"'Sora',sans-serif",fontSize:30,fontWeight:800,color:c,marginBottom:4}}>{v}</div>
      {s && <div style={{fontSize:13,color:th.text,opacity:0.7,marginTop:4,fontWeight:500}}>{s}</div>}
    </div>
  );

  const BtnPDF = ({guia, analise}) => {
    const loading = !!pdfLoading[guia.id];
    return (
      <button className="btn btn-pdf btn-sm" disabled={loading} title="Exportar PDF"
        onClick={e => { e.stopPropagation(); exportarPDF(guia, analise); }}>
        {loading ? <span className="spin">◌</span> : "↓"} PDF
      </button>
    );
  };

  const GuiaExpandida = ({guia, riscos, score, nivel, analise_id}) => {
    const ncv = nc[nivel] || nc.BAIXO;
    const cv = rulesDB[guia.convenioId] || convenios.find(c=>c.id===guia.convenioId);
    const exp = expandedGuia === guia.id;
    // Carrega anotações automaticamente ao expandir
    if (exp && !anotacoes[guia.id] && !anotLoading[guia.id]) {
      carregarAnotacoes(guia.id);
    }
    return (
      <div id={`guia-card-${guia.id}`} className="card card-hover" style={{cursor:"pointer"}} onClick={()=>setExpandedGuia(exp?null:guia.id)}>
        <div style={{padding:"14px 18px",display:"flex",alignItems:"center",gap:13}}>
          <div className="score-ring" style={{borderColor:ncv.border,color:ncv.text,boxShadow:`0 0 12px ${ncv.border}30`}}>
            <div style={{fontFamily:"'Sora',sans-serif",fontSize:22,fontWeight:800,lineHeight:1}}>{score}</div>
            <div style={{fontSize:10,opacity:0.6,letterSpacing:"0.05em"}}>SCORE</div>
          </div>
          <div style={{flex:1,minWidth:0}}>
            <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:3,flexWrap:"wrap"}}>
              <span style={{fontFamily:"'Inter',sans-serif",fontWeight:600,fontSize:15,color:th.text}}>{guia.paciente}</span>
              <span className="badge" style={{background:ncv.badge+"22",color:ncv.text,border:`1px solid ${ncv.badge}55`}}>{nivel}</span>
              {cv && <span className="badge" style={{background:(cv.cor||"#94a3b8")+"18",color:cv.cor||"#94a3b8",border:`1px solid ${cv.cor||"#94a3b8"}44`}}>{cv.nome}</span>}
              {guia.origem==="tiss" && <span className="badge" style={{background:"#14b8a618",color:"#0d9488",border:"1px solid #14b8a633"}}>TISS</span>}
            </div>
            <div style={{fontSize:13,color:th.textDim}}>{guia.numero_guia||guia.id} · CID {guia.cid} · {guia.tipoAtendimento} · {fmtDate(guia.dataAtendimento)}</div>
          </div>
          <div style={{textAlign:"right",flexShrink:0}}>
            <div style={{fontFamily:"'Inter',sans-serif",fontSize:16,fontWeight:700,color:th.text}}>R$ {(guia.valorTotal||0).toLocaleString("pt-BR",{minimumFractionDigits:2})}</div>
            <div style={{fontSize:13,color:th.textDim,marginTop:2}}>{riscos.length} risco(s) · {(guia.procedimentos||[]).length} proc.</div>
          </div>
          <BtnPDF guia={guia} analise={{riscos,score,nivel,analise_id}}/>
          <div style={{color:th.textFaint,fontSize:13,marginLeft:2}}>{exp?"▲":"▼"}</div>
        </div>
        {exp && (
          <div style={{borderTop:`1px solid ${th.borderSub}`,padding:"14px 18px",background:isDark?"rgba(0,0,0,0.2)":"rgba(0,0,0,0.02)"}} className="fade">
            {riscos.length===0 ? (
              <div style={{display:"flex",alignItems:"center",gap:10,color:"#16a34a",fontSize:13}}>✅ Nenhum risco detectado. Guia aprovada para envio.</div>
            ) : (
              <>
                {/* Mini-painel de resumo */}
                {(()=>{
                  const nCrit  = riscos.filter(r=>r.nivel==="CRITICO").length;
                  const nAlto  = riscos.filter(r=>r.nivel==="ALTO").length;
                  const nMedio = riscos.filter(r=>r.nivel==="MEDIO").length;
                  const nBaixo = riscos.filter(r=>r.nivel==="BAIXO").length;
                  return (
                    <div className="gg-metric-grid" style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:8,marginBottom:14,padding:"12px 14px",borderRadius:8,background:isDark?"rgba(0,0,0,0.25)":"rgba(0,0,0,0.04)",border:`1px solid ${th.borderSub}`}}>
                      {[["CRITICO","Crítico",nCrit,"#dc2626"],["ALTO","Alto",nAlto,"#ea580c"],["MEDIO","Médio",nMedio,"#ca8a04"],["BAIXO","Baixo",nBaixo,"#16a34a"]].map(([k,label,n,cor])=>(
                        <div key={k} style={{textAlign:"center",padding:"8px 0",borderRadius:6,background:n>0?cor+"15":"transparent",border:n>0?`1px solid ${cor}33`:`1px solid ${th.borderSub}`}}>
                          <div style={{fontFamily:"'Sora',sans-serif",fontSize:22,fontWeight:800,color:n>0?cor:th.textFaint,lineHeight:1}}>{n}</div>
                          <div style={{fontSize:11,color:n>0?cor:th.textFaint,marginTop:3,fontWeight:600,textTransform:"uppercase",letterSpacing:"0.06em"}}>{label}</div>
                        </div>
                      ))}
                    </div>
                  );
                })()}
                <div className="st">Ocorrências Detectadas</div>
                {riscos.map((r,i)=>{
                  const rc = nc[r.nivel]||nc.MEDIO;
                  const origemCv = rulesDB[r.origemId]||convenios.find(c=>c.id===r.origemId);
                  const origemCor = origemCv?.cor||"#94a3b8";
                  return (
                    <div key={i} style={{padding:"10px 12px",borderRadius:6,borderLeft:`3px solid ${rc.border}`,background:rc.bg,marginBottom:7}}>
                      <div style={{display:"flex",alignItems:"center",gap:7,marginBottom:4,flexWrap:"wrap"}}>
                        <span className="badge" style={{background:rc.badge+"33",color:rc.text,border:`1px solid ${rc.badge}55`}}>{r.nivel}</span>
                        <span style={{fontSize:11,color:th.textDim}}>{r.categoria}</span>
                        <span style={{fontSize:12,color:th.textFaint,marginLeft:"auto"}}>{r.codigo_regra||r.id}</span>
                        <span style={{fontSize:11,padding:"1px 7px",borderRadius:3,background:origemCor+"18",color:origemCor,border:`1px solid ${origemCor}33`}}>{r.origem}</span>
                      </div>
                      <div style={{fontSize:13,fontWeight:600,marginBottom:3,color:th.text}}>{r.nome_regra||r.nome}</div>
                      <div style={{fontSize:13,color:th.textDim,lineHeight:1.5}}>{r.mensagem}</div>
                    </div>
                  );
                })}
              </>
            )}
            <div style={{marginTop:13}}>
              <div className="st">Procedimentos</div>
              {(guia.procedimentos||[]).length === 0
                ? <div style={{fontSize:12,color:th.textFaint,fontStyle:"italic",paddingTop:4}}>Nenhum procedimento informado nesta guia.</div>
                : (guia.procedimentos||[]).map((p,i)=>(
                  <div key={i} style={{display:"flex",justifyContent:"space-between",alignItems:"center",padding:"6px 0",borderBottom:i<(guia.procedimentos.length-1)?`1px solid ${th.borderSub}`:"none",fontSize:13}}>
                    <div style={{display:"flex",alignItems:"center",gap:10}}>
                      <span style={{color:th.textFaint,fontFamily:"monospace"}}>{p.codigo||"—"}</span>
                      <span style={{color:th.textMid}}>{p.descricao||"Sem descrição"}</span>
                    </div>
                    <span style={{color:th.text,fontWeight:600}}>R$ {(p.valor||0).toLocaleString("pt-BR",{minimumFractionDigits:2})}</span>
                  </div>
                ))
              }
            </div>
            {/* ── Painel de Anotações ── */}
            {(()=>{
              const gid = guia.id;
              const anots = anotacoes[gid];
              const loadingAnot = anotLoading[gid];
              const form = anotForm[gid] || {texto:"",tipo:"OBSERVACAO"};
              return (
                <div style={{marginTop:16,borderTop:`1px solid ${th.borderSub}`,paddingTop:14}}>
                  <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:10}}>
                    <div className="st" style={{margin:0}}>Anotações {anots?`(${anots.length})`:""}</div>
                    {!anots && !loadingAnot && (
                      <button className="btn btn-ghost btn-sm" style={{fontSize:11}} onClick={e=>{e.stopPropagation();carregarAnotacoes(gid);}}>
                        Carregar
                      </button>
                    )}
                  </div>
                  {loadingAnot && <div style={{fontSize:12,color:th.textFaint}}>Carregando…</div>}
                  {anots && (
                    <>
                      {/* Lista */}
                      {anots.length===0 && <div style={{fontSize:12,color:th.textFaint,marginBottom:10}}>Nenhuma anotação ainda.</div>}
                      {anots.map(a=>{
                        const tc = TIPOS_ANOTACAO.find(t=>t.value===a.tipo)||TIPOS_ANOTACAO[0];
                        const editing = anotEditId===a.id;
                        return (
                          <div key={a.id} onClick={e=>e.stopPropagation()} style={{marginBottom:8,padding:"10px 12px",borderRadius:6,background:isDark?"rgba(255,255,255,0.03)":"rgba(0,0,0,0.02)",border:`1px solid ${th.borderSub}`}}>
                            {editing ? (
                              <EditAnotacaoForm
                                anotacao={a}
                                onSalvar={salvarEdicao}
                                onCancelar={()=>setAnotEditId(null)}
                              />
                            ) : (
                              <>
                                <div style={{display:"flex",alignItems:"center",gap:7,marginBottom:5}}>
                                  <span style={{fontSize:10,fontWeight:700,padding:"1px 7px",borderRadius:3,background:tc.cor+"20",color:tc.cor,border:`1px solid ${tc.cor}44`,textTransform:"uppercase",letterSpacing:"0.08em"}}>{tc.label}</span>
                                  <span style={{fontSize:11,color:th.textFaint,marginLeft:"auto"}}>{a.autor_nome}</span>
                                  <span style={{fontSize:11,color:th.textFaint}}>{a.criado_em?fmtDateTime(a.criado_em):""}</span>
                                  <button title="Editar" onClick={e=>{e.stopPropagation();setAnotEditId(a.id);setAnotEditForm({texto:a.texto,tipo:a.tipo});}}
                                    style={{background:"none",border:"none",cursor:"pointer",color:th.textFaint,fontSize:13,padding:"0 2px",lineHeight:1}}>✏</button>
                                  <button title="Excluir" onClick={e=>{e.stopPropagation();excluirAnotacao(a.id,gid);}}
                                    style={{background:"none",border:"none",cursor:"pointer",color:"#dc262688",fontSize:13,padding:"0 2px",lineHeight:1}}>✕</button>
                                </div>
                                <div style={{fontSize:13,color:th.textMid,lineHeight:1.5,whiteSpace:"pre-wrap"}}>{a.texto}</div>
                                {a.criado_em!==a.atualizado_em && <div style={{fontSize:10,color:th.textFaint,marginTop:3}}>editado</div>}
                              </>
                            )}
                          </div>
                        );
                      })}
                      {/* Formulário nova anotação */}
                      <NovaAnotacaoForm guiaId={gid} onSalvar={salvarAnotacao} th={th}/>
                    </>
                  )}
                </div>
              );
            })()}

          </div>
        )}
      </div>
    );
  };

  // ── Loading ────────────────────────────────────────────────────────────────
  // ── Tela de confirmação de e-mail ─────────────────────────────────────────
  const handleNovaSenha = async () => {
    if (!novaSenhaForm.password || novaSenhaForm.password.length < 6) {
      setNovaSenhaMsg("Senha deve ter no mínimo 6 caracteres."); return;
    }
    if (novaSenhaForm.password !== novaSenhaForm.confirm) {
      setNovaSenhaMsg("As senhas não coincidem."); return;
    }
    setNovaSenhaState("loading");
    try {
      const res = await fetch(`${API_BASE}/auth/new-password`, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({ token: novaSenhaToken, new_password: novaSenhaForm.password }),
      });
      const data = await res.json();
      if (data.ok) { setNovaSenhaState("ok"); setNovaSenhaMsg(data.msg); }
      else { setNovaSenhaState("form"); setNovaSenhaMsg(data.detail || "Erro ao redefinir senha."); }
    } catch(e) { setNovaSenhaState("form"); setNovaSenhaMsg("Erro ao conectar ao servidor."); }
  };

  if (novaSenhaState) return (
    <div style={{height:"100vh",width:"100vw",background:isDark?"#070b12":"#f0f4f8",display:"flex",alignItems:"center",justifyContent:"center",fontFamily:"'Inter',sans-serif",position:"relative",overflow:"hidden"}}>
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Sora:wght@600;700;800&display=swap');${css}`}</style>
      <div className="gg-grid"/>
      {[...Array(8)].map((_,i)=>(
        <div key={i} style={{position:"fixed",borderRadius:"50%",
          width:i%3===0?6:i%3===1?4:8, height:i%3===0?6:i%3===1?4:8,
          background:"#f59e0b", opacity:0.15,
          left:`${10+i*11}%`, top:`${15+i*9}%`,
          animation:`floatDot ${2.5+i*0.4}s ease-in-out ${i*0.3}s infinite`,
          pointerEvents:"none"}}/>
      ))}
      <div className="login-card" style={{width:420,padding:"40px 38px",background:isDark?"rgba(9,13,21,0.97)":"#fff",border:`1px solid ${isDark?"#192231":"#e2e8f0"}`,borderRadius:14,position:"relative",zIndex:1,textAlign:"center"}}>
        <div style={{position:"absolute",top:0,left:24,right:24,height:2,background:"linear-gradient(90deg,transparent,#f59e0b,transparent)",borderRadius:1}}/>
        <div style={{display:"flex",flexDirection:"column",alignItems:"center",marginBottom:28}}>
          <svg className="shield-anim" width="56" height="56" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" style={{marginBottom:14}}>
            <path d="M16 2 L29 7.5 L29 16.5 C29 23.5 22.5 29.2 16 31 C9.5 29.2 3 23.5 3 16.5 L3 7.5 Z" fill="#f59e0b" stroke="#b45309" strokeWidth="1"/>
            <rect x="13.5" y="10" width="5" height="12" rx="1" fill="white"/>
            <rect x="10" y="13.5" width="12" height="5" rx="1" fill="white"/>
          </svg>
          <div style={{fontFamily:"'Sora',sans-serif",fontSize:28,fontWeight:800,color:"#f59e0b",letterSpacing:"-0.02em",lineHeight:1}}>GlosaGuard</div>
          <div style={{fontFamily:"'Sora',sans-serif",fontSize:12,fontWeight:500,color:isDark?"#64748b":"#94a3b8",letterSpacing:"0.18em",textTransform:"uppercase",marginTop:5}}>Redefinição de Senha</div>
          <div style={{width:40,height:1,background:"linear-gradient(90deg,transparent,#f59e0b55,transparent)",marginTop:14}}/>
        </div>

        {novaSenhaState === "ok" ? (
          <>
            <div style={{width:56,height:56,borderRadius:"50%",background:"rgba(22,163,74,0.15)",border:"2px solid #16a34a",display:"flex",alignItems:"center",justifyContent:"center",margin:"0 auto 16px",fontSize:24,color:"#16a34a"}}>✓</div>
            <div style={{fontSize:18,fontWeight:700,color:"#16a34a",marginBottom:8}}>Senha redefinida!</div>
            <div style={{fontSize:13,color:isDark?"#94a3b8":"#64748b",marginBottom:28,lineHeight:1.6}}>{novaSenhaMsg}</div>
            <button className="btn btn-amber" style={{width:"100%",padding:"12px",fontSize:13,borderRadius:7}}
              onClick={()=>{ setNovaSenhaState(null); window.history.replaceState({},"","/"); }}>
              → Fazer Login
            </button>
          </>
        ) : (
          <>
            {novaSenhaMsg && (
              <div style={{padding:"9px 12px",background:"rgba(220,38,38,0.1)",border:"1px solid rgba(220,38,38,0.3)",borderRadius:6,color:isDark?"#fca5a5":"#dc2626",fontSize:12,marginBottom:16,textAlign:"left"}}>{novaSenhaMsg}</div>
            )}
            <div style={{marginBottom:13,textAlign:"left"}}>
              <label className="lbl">Nova senha</label>
              <input className="inp" type="password" placeholder="Mínimo 6 caracteres" value={novaSenhaForm.password}
                onChange={e=>setNovaSenhaForm(p=>({...p,password:e.target.value}))}/>
            </div>
            <div style={{marginBottom:24,textAlign:"left"}}>
              <label className="lbl">Confirmar senha</label>
              <input className="inp" type="password" placeholder="Repita a senha" value={novaSenhaForm.confirm}
                onChange={e=>setNovaSenhaForm(p=>({...p,confirm:e.target.value}))}
                onKeyDown={e=>e.key==="Enter"&&handleNovaSenha()}/>
            </div>
            <button className="btn btn-amber" style={{width:"100%",padding:"12px",fontSize:13,borderRadius:7}}
              disabled={novaSenhaState==="loading"} onClick={handleNovaSenha}>
              {novaSenhaState==="loading"?<span className="pulse">Salvando...</span>:"Salvar nova senha →"}
            </button>
          </>
        )}
      </div>
    </div>
  );

  if (confirmState) return (
    <div style={{height:"100vh",width:"100vw",background:isDark?"#070b12":"#f0f4f8",display:"flex",alignItems:"center",justifyContent:"center",fontFamily:"'Inter',sans-serif",position:"relative",overflow:"hidden"}}>
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Sora:wght@600;700;800&display=swap');${css}`}</style>
      <div className="gg-grid"/>
      {[...Array(8)].map((_,i)=>(
        <div key={i} style={{position:"fixed",borderRadius:"50%",
          width:i%3===0?6:i%3===1?4:8, height:i%3===0?6:i%3===1?4:8,
          background:"#f59e0b", opacity:0.15,
          left:`${10+i*11}%`, top:`${15+i*9}%`,
          animation:`floatDot ${2.5+i*0.4}s ease-in-out ${i*0.3}s infinite`,
          pointerEvents:"none"}}/>
      ))}
      <div style={{position:"fixed",inset:0,pointerEvents:"none",overflow:"hidden",zIndex:0}}>
        <div style={{position:"absolute",left:0,right:0,height:1,background:"linear-gradient(90deg,transparent,rgba(245,158,11,0.08),transparent)",animation:"scanline 8s linear infinite"}}/>
      </div>

      <div className="login-card" style={{width:420,padding:"40px 38px",background:isDark?"rgba(9,13,21,0.97)":"#fff",border:`1px solid ${isDark?"#192231":"#e2e8f0"}`,borderRadius:14,position:"relative",zIndex:1,textAlign:"center"}}>
        <div style={{position:"absolute",top:0,left:24,right:24,height:2,background:"linear-gradient(90deg,transparent,#f59e0b,transparent)",borderRadius:1}}/>

        {/* Logo */}
        <div style={{display:"flex",flexDirection:"column",alignItems:"center",marginBottom:28}}>
          <svg className="shield-anim" width="56" height="56" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" style={{marginBottom:14}}>
            <path d="M16 2 L29 7.5 L29 16.5 C29 23.5 22.5 29.2 16 31 C9.5 29.2 3 23.5 3 16.5 L3 7.5 Z" fill="#f59e0b" stroke="#b45309" strokeWidth="1"/>
            <rect x="13.5" y="10" width="5" height="12" rx="1" fill="white"/>
            <rect x="10" y="13.5" width="12" height="5" rx="1" fill="white"/>
          </svg>
          <div style={{fontFamily:"'Sora',sans-serif",fontSize:28,fontWeight:800,color:"#f59e0b",letterSpacing:"-0.02em",lineHeight:1}}>GlosaGuard</div>
          <div style={{fontFamily:"'Sora',sans-serif",fontSize:12,fontWeight:500,color:isDark?"#64748b":"#94a3b8",letterSpacing:"0.18em",textTransform:"uppercase",marginTop:5}}>Análise de Risco de Glosa</div>
          <div style={{width:40,height:1,background:"linear-gradient(90deg,transparent,#f59e0b55,transparent)",marginTop:14}}/>
        </div>

        <div style={{fontSize:13,color:isDark?"#64748b":"#94a3b8",textTransform:"uppercase",letterSpacing:"0.12em",marginBottom:24}}>Confirmação de E-mail</div>

        {confirmState === "loading" && (
          <>
            <div style={{fontSize:32,marginBottom:16,color:"#f59e0b"}} className="pulse">⟳</div>
            <div style={{fontSize:14,color:isDark?"#94a3b8":"#64748b"}}>Confirmando seu e-mail...</div>
          </>
        )}
        {confirmState === "ok" && (
          <>
            <div style={{width:56,height:56,borderRadius:"50%",background:"rgba(22,163,74,0.15)",border:"2px solid #16a34a",display:"flex",alignItems:"center",justifyContent:"center",margin:"0 auto 16px",fontSize:24,color:"#16a34a"}}>✓</div>
            <div style={{fontSize:18,fontWeight:700,color:"#16a34a",marginBottom:8}}>E-mail confirmado!</div>
            <div style={{fontSize:13,color:isDark?"#94a3b8":"#64748b",marginBottom:28,lineHeight:1.6}}>{confirmMsg}</div>
            <button className="btn btn-amber" style={{width:"100%",padding:"12px",fontSize:13,borderRadius:7}}
              onClick={()=>{ setConfirmState(null); window.history.replaceState({},"","/"); }}>
              → Fazer Login
            </button>
          </>
        )}
        {confirmState === "err" && (
          <>
            <div style={{width:56,height:56,borderRadius:"50%",background:"rgba(220,38,38,0.15)",border:"2px solid #dc2626",display:"flex",alignItems:"center",justifyContent:"center",margin:"0 auto 16px",fontSize:24,color:"#dc2626"}}>✗</div>
            <div style={{fontSize:18,fontWeight:700,color:"#dc2626",marginBottom:8}}>Link inválido ou expirado</div>
            <div style={{fontSize:13,color:isDark?"#94a3b8":"#64748b",marginBottom:28,lineHeight:1.6}}>{confirmMsg}</div>
            <button className="btn btn-ghost" style={{width:"100%",padding:"12px",fontSize:13,borderRadius:7}}
              onClick={()=>{ setConfirmState(null); window.history.replaceState({},"","/"); }}>
              ← Voltar ao login
            </button>
          </>
        )}
      </div>
    </div>
  );

  if (!authChecked) return (
    <div style={{height:"100vh",background:th.bg,display:"flex",alignItems:"center",justifyContent:"center",fontFamily:"'Inter',sans-serif"}}>
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');html,body,#root{height:100%;margin:0;padding:0}*{box-sizing:border-box}`}</style>
      <div style={{color:"#f59e0b",fontSize:13}} className="pulse">Carregando...</div>
    </div>
  );

  // ── Login ──────────────────────────────────────────────────────────────────
  if (!user) return (
    <div style={{height:"100vh",background:isDark?"#070b12":"#f0f4f8",display:"flex",alignItems:"center",justifyContent:"center",fontFamily:"'Inter',sans-serif",position:"relative",overflow:"hidden"}}>
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;600;700&family=Sora:wght@600;700;800&display=swap');${css}`}</style>
      <div className="gg-grid"/>

      {/* Partículas flutuantes de fundo */}
      {[...Array(8)].map((_,i)=>(
        <div key={i} style={{position:"fixed",borderRadius:"50%",
          width:i%3===0?6:i%3===1?4:8, height:i%3===0?6:i%3===1?4:8,
          background:"#f59e0b", opacity:0.15,
          left:`${10+i*11}%`, top:`${15+i*9}%`,
          animation:`floatDot ${2.5+i*0.4}s ease-in-out ${i*0.3}s infinite`,
          pointerEvents:"none"}}/>
      ))}

      {/* Linha de scan sutil */}
      <div style={{position:"fixed",inset:0,pointerEvents:"none",overflow:"hidden",zIndex:0}}>
        <div style={{position:"absolute",left:0,right:0,height:1,background:"linear-gradient(90deg,transparent,rgba(245,158,11,0.08),transparent)",animation:"scanline 8s linear infinite"}}/>
      </div>

      <div style={{position:"fixed",top:16,right:16,zIndex:10}}>
        <button className="btn btn-ghost btn-sm" onClick={()=>setIsDark(d=>!d)} style={{fontSize:15}}>{isDark?"☀":"🌙"}</button>
      </div>

      {/* Card */}
      <div className="login-card" style={{width:420,padding:"40px 38px",background:isDark?"rgba(9,13,21,0.97)":"#fff",border:`1px solid ${isDark?"#192231":"#e2e8f0"}`,borderRadius:14,boxShadow:isDark?"0 32px 100px rgba(0,0,0,0.55)":"0 24px 80px rgba(0,0,0,0.12)",position:"relative",zIndex:1}}>

        {/* Linha âmbar topo */}
        <div style={{position:"absolute",top:0,left:24,right:24,height:2,background:"linear-gradient(90deg,transparent,#f59e0b,transparent)",borderRadius:1}}/>

        {/* Logo + Título */}
        <div style={{display:"flex",flexDirection:"column",alignItems:"center",marginBottom:32}}>
          <svg className="shield-anim" width="56" height="56" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" style={{marginBottom:14}}>
            <path d="M16 2 L29 7.5 L29 16.5 C29 23.5 22.5 29.2 16 31 C9.5 29.2 3 23.5 3 16.5 L3 7.5 Z" fill="#f59e0b" stroke="#b45309" strokeWidth="1"/>
            <rect x="13.5" y="10" width="5" height="12" rx="1" fill="white"/>
            <rect x="10" y="13.5" width="12" height="5" rx="1" fill="white"/>
          </svg>
          <div style={{fontFamily:"'Sora',sans-serif",fontSize:28,fontWeight:800,color:"#f59e0b",letterSpacing:"-0.02em",lineHeight:1}}>GlosaGuard</div>
          <div style={{fontFamily:"'Sora',sans-serif",fontSize:12,fontWeight:500,color:isDark?"#64748b":"#94a3b8",letterSpacing:"0.18em",textTransform:"uppercase",marginTop:5}}>Análise de Risco de Glosa</div>
          <div style={{width:40,height:1,background:"linear-gradient(90deg,transparent,#f59e0b55,transparent)",marginTop:14}}/>
        </div>

        {/* Modo: Login */}
        {loginMode==="login" && (<>
          {loginError && (
            <div style={{padding:"9px 12px",background:"rgba(220,38,38,0.1)",border:"1px solid rgba(220,38,38,0.3)",borderRadius:6,color:isDark?"#fca5a5":"#dc2626",fontSize:13,marginBottom:16}}>✗ {loginError}</div>
          )}
          <div style={{marginBottom:13}}>
            <label className="lbl">E-mail</label>
            <input className="inp" type="email" value={loginForm.email} onChange={e=>setLoginForm(p=>({...p,email:e.target.value}))} placeholder="seu@email.com" autoFocus/>
          </div>
          <div style={{marginBottom:8}}>
            <label className="lbl">Senha</label>
            <input className="inp" type="password" value={loginForm.password} onChange={e=>setLoginForm(p=>({...p,password:e.target.value}))} onKeyDown={e=>e.key==="Enter"&&handleLogin()}/>
          </div>
          <div style={{textAlign:"right",marginBottom:20}}>
            <button style={{background:"none",border:"none",cursor:"pointer",color:isDark?"#475569":"#94a3b8",fontSize:11,letterSpacing:"0.08em",textTransform:"uppercase",fontFamily:"'Inter',sans-serif"}} onClick={()=>{setLoginMode("reset");setResetMsg(null);setResetEmail("");}}>
              Esqueci a senha
            </button>
          </div>
          <button className="btn btn-amber" style={{width:"100%",padding:"11px",fontSize:12,borderRadius:7}} disabled={loginLoading} onClick={handleLogin}>
            {loginLoading ? <span className="pulse">Autenticando...</span> : "→ Entrar"}
          </button>
          <div style={{marginTop:18,fontSize:13,textAlign:"center"}}>
            <button style={{background:"none",border:"none",cursor:"pointer",color:"#f59e0b",fontSize:13,fontFamily:"'Inter',sans-serif"}}
              onClick={()=>{setLoginMode("register");setRegisterMsg(null);}}>
              Criar conta →
            </button>
          </div>
        </>)}

        {/* Modo: Cadastro */}
        {loginMode==="register" && (<>
          <div style={{marginBottom:16,textAlign:"center"}}>
            <div style={{fontSize:15,fontWeight:600,color:isDark?"#e2e8f0":"#1e293b",marginBottom:4,fontFamily:"'Inter',sans-serif"}}>Criar conta</div>
            <div style={{fontSize:12,color:isDark?"#475569":"#94a3b8"}}>Preencha os dados para começar</div>
          </div>
          {registerMsg && (
            <div style={{padding:"10px 12px",background:registerMsg.tipo==="ok"?"rgba(22,163,74,0.1)":"rgba(220,38,38,0.1)",border:`1px solid ${registerMsg.tipo==="ok"?"rgba(22,163,74,0.3)":"rgba(220,38,38,0.3)"}`,borderRadius:6,color:registerMsg.tipo==="ok"?(isDark?"#86efac":"#16a34a"):(isDark?"#fca5a5":"#dc2626"),fontSize:12,marginBottom:14,lineHeight:1.6}}>
              {registerMsg.tipo==="ok"?"✓":"✗"} {registerMsg.txt}
            </div>
          )}
          {!registerMsg?.tipo || registerMsg.tipo!=="ok" ? (<>
            <div style={{marginBottom:10}}>
              <label className="lbl">Nome completo *</label>
              <input className="inp" type="text" value={registerForm.nome} onChange={e=>setRegisterForm(p=>({...p,nome:e.target.value}))} placeholder="Seu nome" autoFocus/>
            </div>
            <div style={{marginBottom:10}}>
              <label className="lbl">E-mail *</label>
              <input className="inp" type="email" value={registerForm.email} onChange={e=>setRegisterForm(p=>({...p,email:e.target.value}))} placeholder="seu@email.com"/>
            </div>
            <div style={{marginBottom:10}}>
              <label className="lbl">Senha *</label>
              <input className="inp" type="password" value={registerForm.password} onChange={e=>setRegisterForm(p=>({...p,password:e.target.value}))} placeholder="Mínimo 8 caracteres"/>
            </div>
            <div style={{marginBottom:10}}>
              <label className="lbl">Nome da clínica / hospital *</label>
              <input className="inp" type="text" value={registerForm.tenant_nome} onChange={e=>setRegisterForm(p=>({...p,tenant_nome:e.target.value}))} placeholder="Ex: Clínica São Lucas"/>
            </div>
            <div style={{marginBottom:20}}>
              <label className="lbl">CNPJ <span style={{color:isDark?"#475569":"#94a3b8",fontSize:11}}>(opcional)</span></label>
              <input className="inp" type="text" value={registerForm.tenant_cnpj} onChange={e=>setRegisterForm(p=>({...p,tenant_cnpj:e.target.value}))} placeholder="00.000.000/0000-00"/>
            </div>
            <button className="btn btn-amber" style={{width:"100%",padding:"11px",fontSize:12,borderRadius:7}} disabled={loginLoading} onClick={handleRegister}>
              {loginLoading ? <span className="pulse">Criando conta...</span> : "Criar conta →"}
            </button>
          </>) : null}
          <div style={{marginTop:14,textAlign:"center"}}>
            <button style={{background:"none",border:"none",cursor:"pointer",color:isDark?"#475569":"#94a3b8",fontSize:11,letterSpacing:"0.08em",textTransform:"uppercase",fontFamily:"'Inter',sans-serif"}} onClick={()=>{setLoginMode("login");setRegisterMsg(null);}}>
              ← Voltar ao login
            </button>
          </div>
        </>)}

        {/* Modo: Reset de senha */}
        {loginMode==="reset" && (<>
          <div style={{marginBottom:18,textAlign:"center"}}>
            <div style={{fontSize:14,fontWeight:600,color:isDark?"#e2e8f0":"#1e293b",marginBottom:4,fontFamily:"'Inter',sans-serif"}}>Redefinir senha</div>
            <div style={{fontSize:12,color:isDark?"#475569":"#94a3b8",lineHeight:1.6}}>Informe seu e-mail e enviaremos as instruções de redefinição.</div>
          </div>
          {resetMsg && (
            <div style={{padding:"9px 12px",background:resetMsg.tipo==="ok"?"rgba(22,163,74,0.1)":"rgba(220,38,38,0.1)",border:`1px solid ${resetMsg.tipo==="ok"?"rgba(22,163,74,0.3)":"rgba(220,38,38,0.3)"}`,borderRadius:6,color:resetMsg.tipo==="ok"?(isDark?"#86efac":"#16a34a"):(isDark?"#fca5a5":"#dc2626"),fontSize:12,marginBottom:14,lineHeight:1.5}}>
              {resetMsg.tipo==="ok"?"✓":"✗"} {resetMsg.txt}
            </div>
          )}
          <div style={{marginBottom:20}}>
            <label className="lbl">E-mail cadastrado</label>
            <input className="inp" type="email" value={resetEmail} onChange={e=>setResetEmail(e.target.value)} placeholder="seu@email.com" autoFocus onKeyDown={e=>e.key==="Enter"&&handleReset()}/>
          </div>
          <button className="btn btn-amber" style={{width:"100%",padding:"11px",fontSize:12,borderRadius:7}} onClick={handleReset}>
            Enviar instruções →
          </button>
          <div style={{marginTop:14,textAlign:"center"}}>
            <button style={{background:"none",border:"none",cursor:"pointer",color:isDark?"#475569":"#94a3b8",fontSize:11,letterSpacing:"0.08em",textTransform:"uppercase",fontFamily:"'Inter',sans-serif"}} onClick={()=>{setLoginMode("login");setResetMsg(null);}}>
              ← Voltar ao login
            </button>
          </div>
        </>)}
      </div>
    </div>
  );

  // ── App principal ──────────────────────────────────────────────────────────
  return (
    <div style={{height:"100vh",display:"flex",flexDirection:"column",background:th.bg,fontFamily:"'Inter',sans-serif",color:th.text,overflow:"hidden"}}>
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;600;700&family=Sora:wght@600;700;800&display=swap');${css}`}</style>
      <div className="gg-grid"/>

      {/* Toast */}
      {toast && (
        <div className="gg-toast" style={{position:"fixed",bottom:22,right:22,zIndex:999,padding:"11px 16px",borderRadius:7,
          background:toast.tipo==="ok"?"rgba(22,163,74,0.14)":"rgba(220,38,38,0.14)",
          border:`1px solid ${toast.tipo==="ok"?"rgba(22,163,74,0.4)":"rgba(220,38,38,0.4)"}`,
          color:toast.tipo==="ok"?"#16a34a":th.dangerText,
          fontSize:12,fontWeight:600,boxShadow:"0 8px 32px rgba(0,0,0,0.3)"}}>
          {toast.tipo==="ok"?"✓":"✗"} {toast.msg}
        </div>
      )}

      {/* Modal de Regra */}
      {modal && formRegra && (
        <div className="modal-bg" onClick={e=>e.target===e.currentTarget&&setModal(null)}>
          <div className="modal fade">
            <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:18}}>
              <div>
                <div style={{fontFamily:"'Inter',sans-serif",fontWeight:700,fontSize:16,marginBottom:2,color:th.text}}>{modal.mode==="new"?"Nova Regra":"Editar Regra"}</div>
                <div style={{fontSize:12,color:th.textDim}}>{rulesDB[modal.convenioId]?.nome}</div>
              </div>
              <button className="btn btn-ghost btn-sm" onClick={()=>setModal(null)}>✕</button>
            </div>
            <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:11,marginBottom:12}}>
              <div><label className="lbl">ID da Regra</label><input className="inp" value={formRegra.id} onChange={e=>setFormRegra(p=>({...p,id:e.target.value}))} placeholder="GL-007"/></div>
              <div><label className="lbl">Nível</label><select className="sel" value={formRegra.nivel} onChange={e=>setFormRegra(p=>({...p,nivel:e.target.value}))}>{NIVEIS.map(n=><option key={n}>{n}</option>)}</select></div>
            </div>
            <div style={{marginBottom:12}}><label className="lbl">Nome da Regra</label><input className="inp" value={formRegra.nome} onChange={e=>setFormRegra(p=>({...p,nome:e.target.value}))} placeholder="Nome da regra"/></div>
            <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:11,marginBottom:12}}>
              <div><label className="lbl">Categoria</label><select className="sel" value={formRegra.categoria} onChange={e=>setFormRegra(p=>({...p,categoria:e.target.value}))}>{CATEGORIAS.map(c=><option key={c}>{c}</option>)}</select></div>
              <div><label className="lbl">Peso (score)</label><input className="inp" type="number" min="1" max="50" value={formRegra.peso} onChange={e=>setFormRegra(p=>({...p,peso:Number(e.target.value)}))}/></div>
            </div>
            <div style={{marginBottom:12}}><label className="lbl">Descrição interna</label><input className="inp" value={formRegra.descricao} onChange={e=>setFormRegra(p=>({...p,descricao:e.target.value}))}/></div>
            <div style={{padding:"12px",background:isDark?"rgba(245,158,11,0.035)":"rgba(245,158,11,0.07)",border:"1px solid rgba(245,158,11,0.15)",borderRadius:7,marginBottom:9}}>
              <div style={{fontSize:11,color:"#f59e0b",textTransform:"uppercase",letterSpacing:"0.1em",marginBottom:9}}>⬡ Condição Principal (SE...)</div>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:8}}>
                <div><label className="lbl">Campo</label><select className="sel" value={formRegra.condicao.campo} onChange={e=>updCond("p","campo",e.target.value)}>{CAMPOS.map(c=><option key={c}>{c}</option>)}</select></div>
                <div><label className="lbl">Operador</label><select className="sel" value={formRegra.condicao.operador} onChange={e=>updCond("p","operador",e.target.value)}>{OPERADORES.map(o=><option key={o}>{o}</option>)}</select></div>
                <div><label className="lbl">Valor</label><input className="inp" value={formRegra.condicao.valor} onChange={e=>updCond("p","valor",e.target.value)} placeholder="valor..."/></div>
              </div>
            </div>
            <div style={{marginBottom:12}}>
              <div style={{display:"flex",alignItems:"center",gap:10,marginBottom:8}}>
                <span style={{fontSize:11,color:th.textDim,textTransform:"uppercase",letterSpacing:"0.1em"}}>⬡ Condição Extra (E...)</span>
                <button className="btn btn-ghost btn-sm" onClick={()=>setFormRegra(p=>({...p,condicaoExtra:p.condicaoExtra?null:{campo:"tipoAtendimento",operador:"igual",valor:""}}))}>{formRegra.condicaoExtra?"− Remover":"+ Adicionar"}</button>
              </div>
              {formRegra.condicaoExtra&&(
                <div style={{padding:"12px",background:isDark?"rgba(99,102,241,0.04)":"rgba(99,102,241,0.06)",border:"1px solid rgba(99,102,241,0.15)",borderRadius:7}}>
                  <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:8}}>
                    <div><label className="lbl">Campo</label><select className="sel" value={formRegra.condicaoExtra.campo} onChange={e=>updCond("e","campo",e.target.value)}>{CAMPOS.map(c=><option key={c}>{c}</option>)}</select></div>
                    <div><label className="lbl">Operador</label><select className="sel" value={formRegra.condicaoExtra.operador} onChange={e=>updCond("e","operador",e.target.value)}>{OPERADORES.map(o=><option key={o}>{o}</option>)}</select></div>
                    <div><label className="lbl">Valor</label><input className="inp" value={formRegra.condicaoExtra.valor||""} onChange={e=>updCond("e","valor",e.target.value)} placeholder="valor..."/></div>
                  </div>
                  {/* ── Paginação ── */}
                  {guiasPag.pages > 1 && (
                    <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",padding:"10px 14px",borderTop:`1px solid ${th.borderSub}`}}>
                      <div style={{fontSize:12,color:th.textFaint}}>
                        Mostrando {((guiasPag.page-1)*guiasPag.pageSize)+1}–{Math.min(guiasPag.page*guiasPag.pageSize, guiasPag.total)} de <strong style={{color:th.textDim}}>{guiasPag.total}</strong> guias
                      </div>
                      <div style={{display:"flex",alignItems:"center",gap:5}}>
                        <button className="btn btn-ghost btn-sm" style={{padding:"4px 10px",fontSize:12}} disabled={guiasPag.page<=1} onClick={()=>carregarGuias(guiasPag.page-1)}>← Ant.</button>
                        {Array.from({length:Math.min(guiasPag.pages,7)},(_,i)=>{
                          let pg; const half=3;
                          if (guiasPag.pages<=7) pg=i+1;
                          else if (guiasPag.page<=half+1) pg=i+1;
                          else if (guiasPag.page>=guiasPag.pages-half) pg=guiasPag.pages-6+i;
                          else pg=guiasPag.page-half+i;
                          return (
                            <button key={pg} onClick={()=>carregarGuias(pg)}
                              style={{minWidth:28,height:26,borderRadius:4,border:`1px solid ${pg===guiasPag.page?"#f59e0b":th.border}`,background:pg===guiasPag.page?"rgba(245,158,11,0.12)":"transparent",color:pg===guiasPag.page?"#f59e0b":th.textDim,fontSize:10,cursor:"pointer",fontFamily:"'Inter',sans-serif",fontWeight:pg===guiasPag.page?700:400}}>
                              {pg}
                            </button>
                          );
                        })}
                        <button className="btn btn-ghost btn-sm" style={{padding:"4px 10px",fontSize:12}} disabled={guiasPag.page>=guiasPag.pages} onClick={()=>carregarGuias(guiasPag.page+1)}>Próx. →</button>
                        <select className="sel" style={{height:26,fontSize:10,padding:"0 6px",marginLeft:8}} value={guiasPag.pageSize}
                          onChange={e=>{setGuiasPag(p=>({...p,pageSize:Number(e.target.value),page:1}));setTimeout(()=>carregarGuias(1),0);}}>
                          {[10,25,50,100].map(n=><option key={n} value={n}>{n}/pág</option>)}
                        </select>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
            <div style={{marginBottom:18}}><label className="lbl">Mensagem ao faturista</label><textarea className="inp" rows={3} style={{resize:"vertical"}} value={formRegra.mensagem} onChange={e=>setFormRegra(p=>({...p,mensagem:e.target.value}))}/></div>
            <div style={{display:"flex",gap:9,justifyContent:"flex-end"}}>
              <button className="btn btn-ghost" onClick={()=>setModal(null)}>Cancelar</button>
              <button className="btn btn-amber" onClick={saveRegra}>{modal.mode==="new"?"✓ Criar Regra":"✓ Salvar"}</button>
            </div>
          </div>
        </div>
      )}

      {/* ── Header ── */}
      <div className="gg-header" style={{borderBottom:`1px solid ${th.borderHead}`,padding:"0 26px",background:th.bgHeader,backdropFilter:"blur(20px)",flexShrink:0,zIndex:50,display:"flex",alignItems:"center",justifyContent:"space-between",height:56,position:"relative"}}>
        <div style={{display:"flex",alignItems:"center",gap:13}}>
          <svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
            {/* Escudo */}
            <path d="M16 2 L29 7.5 L29 16.5 C29 23.5 22.5 29.2 16 31 C9.5 29.2 3 23.5 3 16.5 L3 7.5 Z" fill="#f59e0b" stroke="#b45309" strokeWidth="1"/>
            {/* Cruz médica branca */}
            <rect x="13.5" y="10" width="5" height="12" rx="1" fill="white"/>
            <rect x="10" y="13.5" width="12" height="5" rx="1" fill="white"/>
          </svg>
          <div>
            <div style={{fontFamily:"'Sora',sans-serif",fontWeight:800,fontSize:15,letterSpacing:"0.02em",color:th.text}}>GlosaGuard</div>
            <div className="gg-header-sub" style={{fontSize:11,color:th.textFaint,letterSpacing:"0.14em",textTransform:"uppercase"}}>Rules Engine · TISS · PDF · v1.0</div>
          </div>
        </div>
        <div style={{display:"flex",alignItems:"center",gap:10}}>
          <span className="gg-header-rules" style={{fontSize:12,color:th.textDim}}><span style={{color:"#f59e0b",fontWeight:700}}>{regraAtivas}</span>/{totalRegras} regras</span>
          <div style={{width:7,height:7,borderRadius:"50%",background:"#16a34a",boxShadow:"0 0 7px #16a34a"}} className="pulse"/>
          <span style={{fontSize:11,color:th.textMid}}>{isMobile?(user?.nome||user?.email||"").split(" ")[0]:(user?.nome||user?.email)}</span>
          <button className="btn btn-ghost btn-sm" onClick={()=>setIsDark(d=>!d)} style={{fontSize:15,padding:"5px 10px"}} title={isDark?"Modo Claro":"Modo Escuro"}>{isDark?"☀":"🌙"}</button>
          <button className="btn btn-ghost btn-sm" onClick={()=>authAPI.logout()}>Sair</button>
        </div>
      </div>

      {/* ── Body ── */}
      <div style={{display:"flex",flex:1,minHeight:0,position:"relative",zIndex:1}}>

        {/* Sidebar */}
        <div className="gg-sidebar" style={{width:56,borderRight:`1px solid ${th.borderHead}`,display:"flex",flexDirection:"column",alignItems:"center",padding:"14px 0",gap:5,background:th.bgCard,flexShrink:0}}>
          {[
            {id:"dashboard", label:"Dashboard", svg:<svg viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" style={{width:22,height:22}}><rect x="1.5" y="7" width="3" height="7" rx="0.5" fill="currentColor" fillOpacity="0.35"/><rect x="6.5" y="4" width="3" height="10" rx="0.5" fill="currentColor" fillOpacity="0.6"/><rect x="11.5" y="1.5" width="3" height="12.5" rx="0.5" fill="currentColor"/></svg>},
            {id:"guias",     label:"Fila Manual", svg:<svg viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" style={{width:22,height:22}} strokeLinecap="round" strokeLinejoin="round"><rect x="2" y="1.5" width="9" height="13" rx="1.5" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M5 5.5h4M5 8h4M5 10.5h2.5" stroke="currentColor" strokeWidth="1.4"/></svg>},
            {id:"analise",   label:"Resultado", svg:<svg viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" style={{width:22,height:22}} strokeLinecap="round" strokeLinejoin="round"><circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M5 8.5l2 2 4-4.5" stroke="currentColor" strokeWidth="1.4"/></svg>},
            {id:"tiss",      label:"Importar Arquivo", svg:<svg viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" style={{width:22,height:22}} strokeLinecap="round" strokeLinejoin="round"><rect x="2.5" y="2" width="8" height="10" rx="1" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M7.5 2v4h3.5" stroke="currentColor" strokeWidth="1.2"/><path d="M13 14V9M11 11l2-2 2 2" stroke="currentColor" strokeWidth="1.4"/></svg>},
            {id:"regras",    label:"Regras", svg:<svg viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" style={{width:22,height:22}} strokeLinecap="round"><path d="M2 4h12M4 8h8M6 12h4" stroke="currentColor" strokeWidth="1.4"/><circle cx="5.5" cy="4" r="1.5" fill="currentColor"/><circle cx="8" cy="8" r="1.5" fill="currentColor"/><circle cx="10" cy="12" r="1.5" fill="currentColor"/></svg>},
            {id:"anotacoes", label:"Anotações", svg:<svg viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" style={{width:22,height:22}} strokeLinecap="round" strokeLinejoin="round"><path d="M2 2h12v9H9.5L8 13l-1.5-2H2z" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M5 6h6M5 8.5h4" stroke="currentColor" strokeWidth="1.4"/></svg>},
          ].map(item=>(
            <div key={item.id} className={`side-btn ${page===item.id?"on":""}`} title={item.label} onClick={()=>setPage(item.id)}>{item.svg}</div>
          ))}
        </div>

        {/* Bottom Nav — mobile only */}
        <div className="gg-bottom-nav" style={{display:"none",position:"fixed",bottom:0,left:0,right:0,zIndex:200,
          background:th.bgCard,borderTop:`1px solid ${th.borderHead}`,
          justifyContent:"space-around",alignItems:"center",padding:"6px 0 10px",
          backdropFilter:"blur(20px)"}}>
          {[
            {id:"dashboard",label:"Dash",  svg:<svg viewBox="0 0 16 16" fill="none" style={{width:20,height:20}}><rect x="1.5" y="7" width="3" height="7" rx="0.5" fill="currentColor" fillOpacity="0.35"/><rect x="6.5" y="4" width="3" height="10" rx="0.5" fill="currentColor" fillOpacity="0.6"/><rect x="11.5" y="1.5" width="3" height="12.5" rx="0.5" fill="currentColor"/></svg>},
            {id:"guias",    label:"Fila",  svg:<svg viewBox="0 0 16 16" fill="none" style={{width:20,height:20}} strokeLinecap="round" strokeLinejoin="round"><rect x="2" y="1.5" width="9" height="13" rx="1.5" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M5 5.5h4M5 8h4M5 10.5h2.5" stroke="currentColor" strokeWidth="1.4"/></svg>},
            {id:"analise",  label:"Result",svg:<svg viewBox="0 0 16 16" fill="none" style={{width:20,height:20}} strokeLinecap="round" strokeLinejoin="round"><circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M5 8.5l2 2 4-4.5" stroke="currentColor" strokeWidth="1.4"/></svg>},
            {id:"tiss",     label:"Import",svg:<svg viewBox="0 0 16 16" fill="none" style={{width:20,height:20}} strokeLinecap="round" strokeLinejoin="round"><rect x="2.5" y="2" width="8" height="10" rx="1" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M7.5 2v4h3.5" stroke="currentColor" strokeWidth="1.2"/><path d="M13 14V9M11 11l2-2 2 2" stroke="currentColor" strokeWidth="1.4"/></svg>},
            {id:"regras",   label:"Regras",svg:<svg viewBox="0 0 16 16" fill="none" style={{width:20,height:20}} strokeLinecap="round"><path d="M2 4h12M4 8h8M6 12h4" stroke="currentColor" strokeWidth="1.4"/><circle cx="5.5" cy="4" r="1.5" fill="currentColor"/><circle cx="8" cy="8" r="1.5" fill="currentColor"/><circle cx="10" cy="12" r="1.5" fill="currentColor"/></svg>},
            {id:"anotacoes",label:"Notas", svg:<svg viewBox="0 0 16 16" fill="none" style={{width:20,height:20}} strokeLinecap="round" strokeLinejoin="round"><path d="M2 2h12v9H9.5L8 13l-1.5-2H2z" stroke="currentColor" strokeWidth="1.4" fill="currentColor" fillOpacity="0.1"/><path d="M5 6h6M5 8.5h4" stroke="currentColor" strokeWidth="1.4"/></svg>},
          ].map(item=>(
            <button key={item.id} onClick={()=>setPage(item.id)}
              style={{display:"flex",flexDirection:"column",alignItems:"center",gap:3,
                background:page===item.id?"rgba(245,158,11,0.1)":"none",
                border:"none",cursor:"pointer",padding:"4px 8px",borderRadius:8,minWidth:46,
                color:page===item.id?"#f59e0b":th.sideIcon,
                fontFamily:"'Inter',sans-serif",fontSize:9,fontWeight:page===item.id?700:500,
                letterSpacing:"0.06em",textTransform:"uppercase"}}>
              {item.svg}
              {item.label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div className="gg-content" style={{flex:1,overflow:"auto",padding:"24px 28px"}}>

          {/* ══ DASHBOARD ══ */}
          {page==="dashboard" && (
            <div className="fade">
              <div style={{marginBottom:22,display:"flex",justifyContent:"space-between",alignItems:"flex-end"}}>
                <div>
                  <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:3,color:th.text}}>Dashboard</h1>
                  <p style={{color:th.textDim,fontSize:13}}>Visão consolidada de riscos, glosas e performance por convênio</p>
                  {dashLastUpdate && (
                    <p style={{color:th.textFaint,fontSize:11,marginTop:3}}>
                      Atualizado em {fmtDateTime(dashLastUpdate.toISOString())}
                    </p>
                  )}
                </div>
                <div style={{display:"flex",gap:8}}>
                  <button className="btn btn-ghost btn-sm" onClick={()=>{setDash(null);carregarDash();}} disabled={dashLoading}>
                    {dashLoading ? <span style={{display:"inline-flex",alignItems:"center",gap:3,marginRight:6}}><span style={{width:4,height:4,background:"currentColor",borderRadius:"50%",display:"inline-block",animation:"dots .9s ease-in-out infinite"}}/><span style={{width:4,height:4,background:"currentColor",borderRadius:"50%",display:"inline-block",animation:"dots .9s ease-in-out .2s infinite"}}/><span style={{width:4,height:4,background:"currentColor",borderRadius:"50%",display:"inline-block",animation:"dots .9s ease-in-out .4s infinite"}}/></span> : null}Atualizar
                  </button>
                </div>
              </div>

              {dashLoading && !dash && (
                <div style={{padding:"60px",textAlign:"center",color:th.textDim,fontSize:13}} className="pulse">Carregando dados...</div>
              )}

              {!dashLoading && !dash && (
                <div style={{padding:"60px",textAlign:"center",color:th.textFaint,fontSize:13}}>
                  Nenhum dado ainda. Importe XMLs TISS e execute análises para ver o dashboard.
                </div>
              )}

              {dash && (() => {
                const r = dash.resumo;
                const fmtBRL = v => "R$ " + parseFloat(v||0).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2});
                const fmtK   = v => parseFloat(v||0) >= 1000 ? (parseFloat(v)/1000).toFixed(1)+"k" : String(Math.round(v||0));

                const KPI = ({label, value, sub, cor, big}) => (
                  <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,padding:"16px 18px",position:"relative",overflow:"hidden"}}>
                    <div style={{position:"absolute",top:0,left:0,right:0,height:3,background:`linear-gradient(90deg,${cor}cc,${cor}33)`}}/>
                    <div style={{fontSize:13,color:th.textDim,letterSpacing:"0.1em",textTransform:"uppercase",marginBottom:7,fontWeight:600}}>{label}</div>
                    <div style={{fontFamily:"'Sora',sans-serif",fontSize:big?30:26,fontWeight:800,color:cor,lineHeight:1}}>{value}</div>
                    {sub && <div style={{fontSize:13,color:th.text,opacity:0.7,marginTop:7,fontWeight:500}}>{sub}</div>}
                  </div>
                );

                const TooltipCustom = ({active, payload, label, fmtVal}) => {
                  if (!active||!payload?.length) return null;
                  return (
                    <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:6,padding:"9px 13px",fontSize:11,boxShadow:"0 8px 32px rgba(0,0,0,0.3)"}}>
                      <div style={{color:th.textDim,marginBottom:4,fontWeight:600}}>{label}</div>
                      {payload.map((p,i)=>(
                        <div key={i} style={{color:p.color||th.text,display:"flex",gap:8,alignItems:"center"}}>
                          <span style={{width:8,height:8,borderRadius:"50%",background:p.color,display:"inline-block"}}/>
                          <span style={{color:th.textDim}}>{p.name}:</span>
                          <span style={{fontWeight:700}}>{fmtVal ? fmtVal(p.value) : p.value}</span>
                        </div>
                      ))}
                    </div>
                  );
                };

                return (
                  <>
                    {/* ── KPIs ── */}
                    <div className="gg-kpi-grid" style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:10,marginBottom:20}}>
                      <KPI label="Total de Guias"        value={r.total_guias}           sub={`${r.total_analises} analisadas`}         cor="#38bdf8"/>
                      <KPI label="Taxa de Glosa"         value={r.taxa_glosa+"%"}         sub={`${r.guias_com_risco} guias com risco`}   cor="#f59e0b" big/>
                      <KPI label="Valor em Risco"        value={fmtBRL(r.valor_em_risco)} sub={`de ${fmtBRL(r.total_valor)} faturados`}  cor="#f87171"/>
                      <KPI label="Score Médio de Risco"  value={r.score_medio}            sub={`${r.criticos} análises críticas`}         cor={r.score_medio>60?"#dc2626":r.score_medio>35?"#ea580c":"#16a34a"}/>
                    </div>
                    <div className="gg-kpi-grid" style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:10,marginBottom:22}}>
                      <KPI label="Total de Riscos"       value={r.total_riscos}           sub="ocorrências detectadas"                   cor="#a78bfa"/>
                      <KPI label="Guias sem Autorização" value={guias.filter(g=>!g.numero_autorizacao).length} sub="do total de guias" cor="#fb923c"/>
                      <KPI label="Convênios Ativos"      value={dash.porConvenio.length}  sub="com guias analisadas"                     cor="#34d399"/>
                      <KPI label="Regras Disparadas"     value={dash.topRegras.reduce((a,r)=>a+r.total,0)} sub="no período"             cor="#f59e0b"/>
                    </div>

                    {/* ── Linha 1: Evolução + Distribuição por nível ── */}
                    <div className="gg-dash-grid" style={{display:"grid",gridTemplateColumns:"1fr 320px",gap:14,marginBottom:14}}>

                      {/* Evolução mensal */}
                      <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,padding:"18px 20px"}}>
                        <div style={{marginBottom:14}}>
                          <div style={{fontSize:15,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>Evolução Mensal</div>
                          <div style={{fontSize:13,color:th.textDim,fontWeight:500}}>Análises executadas e score médio de risco</div>
                        </div>
                        <ResponsiveContainer width="100%" height={180}>
                          <AreaChart data={dash.evolucao} margin={{top:4,right:8,left:-20,bottom:0}}>
                            <defs>
                              <linearGradient id="gAnalises" x1="0" y1="0" x2="0" y2="1">
                                <stop offset="5%"  stopColor="#f59e0b" stopOpacity={0.25}/>
                                <stop offset="95%" stopColor="#f59e0b" stopOpacity={0}/>
                              </linearGradient>
                              <linearGradient id="gScore" x1="0" y1="0" x2="0" y2="1">
                                <stop offset="5%"  stopColor="#f87171" stopOpacity={0.2}/>
                                <stop offset="95%" stopColor="#f87171" stopOpacity={0}/>
                              </linearGradient>
                            </defs>
                            <CartesianGrid strokeDasharray="3 3" stroke={th.borderSub} vertical={false}/>
                            <XAxis dataKey="label" tick={{fontSize:10,fill:th.textFaint}} axisLine={false} tickLine={false}/>
                            <YAxis yAxisId="left"  tick={{fontSize:10,fill:th.textFaint}} axisLine={false} tickLine={false}/>
                            <YAxis yAxisId="right" orientation="right" tick={{fontSize:10,fill:th.textFaint}} axisLine={false} tickLine={false} domain={[0,100]}/>
                            <Tooltip content={<TooltipCustom/>}/>
                            <Area yAxisId="left"  type="monotone" dataKey="analises"    name="Análises"    stroke="#f59e0b" strokeWidth={2} fill="url(#gAnalises)" dot={{r:3,fill:"#f59e0b"}}/>
                            <Area yAxisId="right" type="monotone" dataKey="score_medio" name="Score médio" stroke="#f87171" strokeWidth={2} fill="url(#gScore)"    dot={{r:3,fill:"#f87171"}}/>
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>

                      {/* Distribuição por nível — donut visual */}
                      <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,padding:"18px 20px"}}>
                        <div style={{marginBottom:14}}>
                          <div style={{fontSize:15,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>Guias por Nível</div>
                          <div style={{fontSize:13,color:th.textDim,fontWeight:500}}>Nível da análise por guia</div>
                        </div>
                        <ResponsiveContainer width="100%" height={130}>
                          <PieChart>
                            <Pie data={dash.porNivel} cx="50%" cy="50%" innerRadius={38} outerRadius={58}
                              dataKey="total" nameKey="nivel" paddingAngle={3}>
                              {dash.porNivel.map((e,i)=><Cell key={i} fill={e.cor} stroke="none"/>)}
                            </Pie>
                            <Tooltip formatter={(v,n)=>[v+" riscos", n]}
                              contentStyle={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:6,fontSize:11}}/>
                          </PieChart>
                        </ResponsiveContainer>
                        <div style={{display:"flex",flexWrap:"wrap",gap:"6px 12px",marginTop:6}}>
                          {dash.porNivel.map(n=>(
                            <div key={n.nivel} style={{display:"flex",alignItems:"center",gap:5,fontSize:10}}>
                              <span style={{width:8,height:8,borderRadius:"50%",background:n.cor,display:"inline-block"}}/>
                              <span style={{color:th.textDim}}>{n.nivel}</span>
                              <span style={{fontWeight:700,color:th.text}}>{n.total}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>

                    {/* ── Linha 2: Por convênio + Top regras ── */}
                    <div className="gg-dash-grid" style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:14,marginBottom:14}}>

                      {/* Por convênio — barras horizontais */}
                      <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,padding:"18px 20px"}}>
                        <div style={{marginBottom:14}}>
                          <div style={{fontSize:15,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>Taxa de Glosa por Convênio</div>
                          <div style={{fontSize:13,color:th.textDim,fontWeight:500}}>% de guias com risco detectado</div>
                        </div>
                        {dash.porConvenio.length===0
                          ? <div style={{color:th.textFaint,fontSize:11,textAlign:"center",padding:30}}>Sem dados</div>
                          : dash.porConvenio.slice(0,6).map(cv=>(
                            <div key={cv.id} style={{marginBottom:11}}>
                              <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:4}}>
                                <div style={{display:"flex",alignItems:"center",gap:6}}>
                                  <span style={{width:8,height:8,borderRadius:"50%",background:cv.cor,display:"inline-block"}}/>
                                  <span style={{fontSize:14,color:th.text,fontWeight:600}}>{cv.nome}</span>
                                </div>
                                <div style={{display:"flex",gap:12,fontSize:12,color:th.textDim}}>
                                  <span>{cv.total_guias} guias</span>
                                  <span style={{color:cv.taxa_glosa>50?"#f87171":cv.taxa_glosa>25?"#fbbf24":"#4ade80",fontWeight:700}}>{cv.taxa_glosa}%</span>
                                </div>
                              </div>
                              <div style={{height:5,borderRadius:3,background:isDark?"rgba(255,255,255,0.05)":"rgba(0,0,0,0.06)"}}>
                                <div style={{height:"100%",borderRadius:3,width:cv.taxa_glosa+"%",
                                  background:cv.taxa_glosa>50?"#dc2626":cv.taxa_glosa>25?"#f59e0b":"#16a34a",
                                  transition:"width .8s cubic-bezier(.22,.68,0,1.2)"}}/>
                              </div>
                            </div>
                          ))
                        }
                      </div>

                      {/* Top 8 regras */}
                      <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,padding:"18px 20px"}}>
                        <div style={{marginBottom:14}}>
                          <div style={{fontSize:15,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>Regras Mais Disparadas</div>
                          <div style={{fontSize:13,color:th.textDim,fontWeight:500}}>Top 8 ocorrências no período</div>
                        </div>
                        <ResponsiveContainer width="100%" height={200}>
                          <BarChart data={dash.topRegras.slice(0,8)} layout="vertical" margin={{top:0,right:8,left:0,bottom:0}}>
                            <CartesianGrid strokeDasharray="3 3" stroke={th.borderSub} horizontal={false}/>
                            <XAxis type="number" tick={{fontSize:9,fill:th.textFaint}} axisLine={false} tickLine={false}/>
                            <YAxis type="category" dataKey="codigo" width={52} tick={{fontSize:9,fill:th.textDim}} axisLine={false} tickLine={false}/>
                            <Tooltip
                              content={({active,payload})=>active&&payload?.length?(
                                <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:6,padding:"8px 12px",fontSize:10,maxWidth:220}}>
                                  <div style={{fontWeight:700,color:th.text,marginBottom:3}}>{payload[0]?.payload?.codigo}</div>
                                  <div style={{color:th.textDim,marginBottom:3,lineHeight:1.4}}>{payload[0]?.payload?.nome}</div>
                                  <div style={{color:payload[0]?.payload?.cor,fontWeight:700}}>{payload[0]?.value} ocorrências</div>
                                </div>
                              ):null}
                            />
                            <Bar dataKey="total" radius={[0,3,3,0]} maxBarSize={14}>
                              {dash.topRegras.slice(0,8).map((e,i)=><Cell key={i} fill={e.cor}/>)}
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    {/* ── Linha 3: Por tipo + Tabela convênios ── */}
                    <div style={{display:"grid",gridTemplateColumns:"300px 1fr",gap:14}}>

                      {/* Por tipo de atendimento */}
                      <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,padding:"18px 20px"}}>
                        <div style={{marginBottom:14}}>
                          <div style={{fontSize:15,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>Por Tipo de Atendimento</div>
                          <div style={{fontSize:13,color:th.textDim,fontWeight:500}}>Distribuição do volume de guias</div>
                        </div>
                        <ResponsiveContainer width="100%" height={160}>
                          <PieChart>
                            <Pie data={dash.porTipo} cx="50%" cy="50%" outerRadius={65}
                              dataKey="total" nameKey="tipo" paddingAngle={2}>
                              {dash.porTipo.map((e,i)=><Cell key={i} fill={e.cor} stroke="none"/>)}
                            </Pie>
                            <Tooltip formatter={(v,n)=>[v+" guias", n]}
                              contentStyle={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:6,fontSize:11}}/>
                          </PieChart>
                        </ResponsiveContainer>
                        <div style={{display:"flex",flexDirection:"column",gap:5,marginTop:6}}>
                          {dash.porTipo.map(t=>(
                            <div key={t.tipo} style={{display:"flex",alignItems:"center",justifyContent:"space-between",fontSize:10}}>
                              <div style={{display:"flex",alignItems:"center",gap:5}}>
                                <span style={{width:8,height:8,borderRadius:2,background:t.cor,display:"inline-block"}}/>
                                <span style={{color:th.textDim}}>{t.tipo}</span>
                              </div>
                              <span style={{fontWeight:700,color:th.text}}>{t.total}</span>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Tabela detalhada por convênio */}
                      <div style={{background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:9,overflow:"hidden"}}>
                        <div style={{padding:"18px 20px 12px",borderBottom:`1px solid ${th.borderSub}`}}>
                          <div style={{fontSize:15,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>Detalhamento por Convênio</div>
                          <div style={{fontSize:13,color:th.textDim,fontWeight:500}}>Guias, valor faturado, riscos e score médio</div>
                        </div>
                        <div>
                          {/* Header */}
                          <div style={{display:"grid",gridTemplateColumns:"1fr 80px 110px 70px 70px 70px",padding:"7px 20px",fontSize:11,color:th.textDim,textTransform:"uppercase",letterSpacing:"0.1em",fontWeight:700,borderBottom:`1px solid ${th.borderSub}`}}>
                            <div>Convênio</div><div style={{textAlign:"right"}}>Guias</div><div style={{textAlign:"right"}}>Faturado</div><div style={{textAlign:"right"}}>Riscos</div><div style={{textAlign:"right"}}>Glosa%</div><div style={{textAlign:"right"}}>Score</div>
                          </div>
                          {dash.porConvenio.length===0
                            ? <div style={{color:th.textFaint,fontSize:11,textAlign:"center",padding:30}}>Sem dados disponíveis</div>
                            : dash.porConvenio.map(cv=>(
                              <div key={cv.id} onClick={()=>abrirModalConvenio(cv)} style={{display:"grid",gridTemplateColumns:"1fr 80px 110px 70px 70px 70px",padding:"10px 20px",borderBottom:`1px solid ${th.borderSub}`,fontSize:13,alignItems:"center",cursor:"pointer",transition:"background .15s"}}
                                onMouseEnter={e=>e.currentTarget.style.background=isDark?"rgba(245,158,11,0.04)":"rgba(245,158,11,0.06)"}
                                onMouseLeave={e=>e.currentTarget.style.background="transparent"}>
                                <div style={{display:"flex",alignItems:"center",gap:7}}>
                                  <span style={{width:8,height:8,borderRadius:"50%",background:cv.cor,flexShrink:0,display:"inline-block"}}/>
                                  <span style={{fontWeight:600,color:th.text,fontSize:14}}>{cv.nome}</span>
                                  <span style={{fontSize:10,color:th.textFaint}}>↗</span>
                                </div>
                                <div style={{textAlign:"right",color:th.textMid}}>{cv.total_guias}</div>
                                <div style={{textAlign:"right",color:th.textMid,fontSize:13}}>R$ {(cv.valor_total/1000).toFixed(1)}k</div>
                                <div style={{textAlign:"right",color:cv.total_riscos>10?"#f87171":th.textMid}}>{cv.total_riscos}</div>
                                <div style={{textAlign:"right"}}>
                                  <span style={{padding:"2px 8px",borderRadius:3,fontSize:12,fontWeight:700,
                                    background:cv.taxa_glosa>50?"rgba(220,38,38,0.12)":cv.taxa_glosa>25?"rgba(245,158,11,0.12)":"rgba(22,163,74,0.1)",
                                    color:cv.taxa_glosa>50?"#f87171":cv.taxa_glosa>25?"#fbbf24":"#4ade80"}}>
                                    {cv.taxa_glosa}%
                                  </span>
                                </div>
                                <div style={{textAlign:"right"}}>
                                  <span style={{fontWeight:700,color:cv.score_medio>60?"#f87171":cv.score_medio>35?"#fbbf24":"#4ade80"}}>{cv.score_medio}</span>
                                </div>
                              </div>
                            ))
                          }
                        </div>
                      </div>
                    </div>
                  </>
                );
              })()}
            </div>
          )}

          {/* ══ GUIAS ══ */}
          {page==="guias" && (
            <div className="fade">
              <div style={{marginBottom:20,display:"flex",justifyContent:"space-between",alignItems:"flex-start"}}>
                <div>
                  <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:3,color:th.text}}>Fila de Guias</h1>
                  <p style={{color:th.textDim,fontSize:13}}>Seleção manual de guias para análise de risco</p>
                </div>
                <div style={{display:"flex",gap:8}}>
                  <button className="btn btn-ghost" onClick={()=>carregarGuias()} disabled={guiasLoading}>{guiasLoading ? <span style={{display:"inline-flex",alignItems:"center",gap:3,marginRight:6}}><span style={{width:4,height:4,background:"currentColor",borderRadius:"50%",display:"inline-block",animation:"dots .9s ease-in-out infinite"}}/><span style={{width:4,height:4,background:"currentColor",borderRadius:"50%",display:"inline-block",animation:"dots .9s ease-in-out .2s infinite"}}/><span style={{width:4,height:4,background:"currentColor",borderRadius:"50%",display:"inline-block",animation:"dots .9s ease-in-out .4s infinite"}}/></span> : null}Atualizar</button>
                  <button className="btn btn-danger" onClick={limparGuias} disabled={limparLoading||!guias.length} title={selectedGuias.length?"Excluir guias selecionadas":"Excluir todas as guias"}>{limparLoading?<span className="pulse">Excluindo...</span>:<><svg width="13" height="13" viewBox="0 0 13 13" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M2 2l9 9M11 2L2 11" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"/></svg>{selectedGuias.length?`Excluir (${selectedGuias.length})`:"Excluir Guias"}</>}</button>
                  <button className="btn btn-amber" onClick={manualAnalisar} disabled={!selectedGuias.length||manualAnalisando}>{manualAnalisando?"Analisando...":<><svg width="15" height="15" viewBox="0 0 15 15" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M7.5 1.5L2 4v5c0 3.3 2.5 5.5 5.5 6.2C10.5 14.5 13 12.3 13 9V4z" fill="currentColor" fillOpacity=".2" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"/><path d="M8.5 5L6 8.5h3L7 11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>{`Analisar ${selectedGuias.length||""}`}</>}</button>
                </div>
              </div>
              <div className="gg-metric-grid" style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:9,marginBottom:16}}>
                <MetricCard l="Guias" v={guias.length} c="#f59e0b"/>
                <MetricCard l="Selecionadas" v={selectedGuias.length} c="#38bdf8"/>
                <MetricCard l="Convênios" v={new Set(guias.map(g=>g.convenio_id)).size} c="#a78bfa"/>
                <MetricCard l="Regras Ativas" v={regraAtivas} c="#4ade80"/>
              </div>
              {manualAnalisando && (
                <div style={{marginBottom:16,borderRadius:10,border:"1px solid rgba(245,158,11,0.25)",background:isDark?"rgba(245,158,11,0.05)":"rgba(245,158,11,0.08)",overflow:"hidden"}}>
                  <div style={{padding:"16px 20px"}}>
                    <div style={{display:"flex",alignItems:"center",gap:10,marginBottom:12}}>
                      <span style={{fontSize:20}} className="pulse">⚡</span>
                      <div>
                        <div style={{fontFamily:"'Sora',sans-serif",fontWeight:700,fontSize:14,color:"#f59e0b"}}>Executando Rules Engine</div>
                        <div style={{fontSize:12,color:th.textDim,marginTop:2}} className="pulse">{manualMsgAnalise}</div>
                      </div>
                      <span style={{marginLeft:"auto",fontFamily:"'Inter',sans-serif",fontSize:16,fontWeight:700,color:"#f59e0b"}}>{Math.round(manualProgresso)}%</span>
                    </div>
                    <div className="pbar" style={{height:6}}>
                      <div className="pfill" style={{width:`${manualProgresso}%`}}/>
                    </div>
                    <div style={{display:"flex",justifyContent:"space-between",marginTop:8,fontSize:11,color:th.textFaint}}>
                      <span>Analisando {selectedGuias.length} guia{selectedGuias.length>1?"s":""}</span>
                      <span>52 regras aplicadas</span>
                    </div>
                  </div>
                </div>
              )}
              {guiasLoading ? (
                <div style={{padding:"40px",textAlign:"center",color:th.textDim,fontSize:13}} className="pulse">Carregando guias...</div>
              ) : guias.length===0 ? (
                <div style={{padding:"40px 32px",borderRadius:10,border:`1px solid ${th.border}`,background:th.bgCard,textAlign:"center"}}>
                  <svg width="48" height="48" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" style={{marginBottom:16,opacity:0.25}}>
                    <path d="M16 2 L29 7.5 L29 16.5 C29 23.5 22.5 29.2 16 31 C9.5 29.2 3 23.5 3 16.5 L3 7.5 Z" fill="#f59e0b" stroke="#b45309" strokeWidth="1"/>
                    <rect x="13.5" y="10" width="5" height="12" rx="1" fill="white"/>
                    <rect x="10" y="13.5" width="12" height="5" rx="1" fill="white"/>
                  </svg>
                  <div style={{fontFamily:"'Inter',sans-serif",fontWeight:700,fontSize:16,color:th.text,marginBottom:8}}>Sistema vazio — vamos começar!</div>
                  <div style={{fontSize:12,color:th.textDim,marginBottom:24,lineHeight:1.8,maxWidth:420,margin:"0 auto 24px"}}>
                    Nenhuma guia cadastrada ainda. Não é necessário cadastrar regras ou convênios antes —
                    basta importar um XML TISS e o sistema configura tudo automaticamente.
                  </div>
                  <div style={{display:"flex",gap:12,justifyContent:"center",flexWrap:"wrap",marginBottom:28}}>
                    {[
                      {n:"1",titulo:"Importar XML TISS",desc:"Arraste ou selecione um ou mais arquivos XML no padrão ANS TISS 3.05",icon:"⬆",acao:()=>setPage("tiss"),btn:"Ir para Upload"},
                      {n:"2",titulo:"Análise automática",desc:"O sistema detecta riscos de glosa usando as regras cadastradas",icon:"◉",acao:null,btn:null},
                      {n:"3",titulo:"Exportar PDF",desc:"Relatório de riscos por guia pronto para enviar ao faturamento",icon:"↓",acao:null,btn:null},
                    ].map(step=>(
                      <div key={step.n} style={{flex:"1",minWidth:180,maxWidth:220,padding:"18px 16px",borderRadius:8,border:`1px solid ${th.border}`,background:isDark?"rgba(245,158,11,0.03)":"rgba(245,158,11,0.05)",textAlign:"left"}}>
                        <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:10}}>
                          <div style={{width:22,height:22,borderRadius:"50%",background:"#f59e0b",display:"flex",alignItems:"center",justifyContent:"center",fontSize:11,fontWeight:800,color:"#000",flexShrink:0}}>{step.n}</div>
                          <span style={{fontSize:13,fontWeight:700,color:th.text,fontFamily:"'Sora',sans-serif"}}>{step.titulo}</span>
                        </div>
                        <div style={{fontSize:11,color:th.textDim,lineHeight:1.6,marginBottom:step.btn?12:0}}>{step.desc}</div>
                        {step.btn && <button className="btn btn-amber btn-sm" onClick={step.acao}>{step.icon} {step.btn}</button>}
                      </div>
                    ))}
                  </div>
                  <div style={{padding:"10px 16px",borderRadius:6,background:isDark?"rgba(20,184,166,0.06)":"rgba(20,184,166,0.1)",border:"1px solid rgba(20,184,166,0.2)",display:"inline-flex",alignItems:"center",gap:8,fontSize:11,color:th.tealText}}>
                    <span>ℹ</span> Convênios e regras são criados automaticamente ao importar o primeiro XML.
                  </div>
                </div>
              ) : (
                <div className="card">
                  {/* ── Barra de Filtros Guias ── */}
                  <div style={{display:"flex",gap:7,padding:"10px 14px",borderBottom:`1px solid ${th.borderSub}`,flexWrap:"wrap",alignItems:"center"}}>
                    <input className="inp" style={{flex:1,minWidth:160,height:30,fontSize:11,padding:"0 10px"}} placeholder="🔍 Buscar paciente ou nº guia..." value={guiasFiltro.busca} onChange={e=>setGuiasFiltro(p=>({...p,busca:e.target.value}))}/>
                    <select className="sel" style={{height:30,fontSize:11,padding:"0 8px",minWidth:110}} value={guiasFiltro.tipo} onChange={e=>setGuiasFiltro(p=>({...p,tipo:e.target.value}))}>
                      <option value="">Todos os tipos</option>
                      {[...new Set(guias.map(g=>g.tipo_atendimento))].filter(Boolean).map(t=><option key={t}>{t}</option>)}
                    </select>
                    <select className="sel" style={{height:30,fontSize:11,padding:"0 8px",minWidth:130}} value={guiasFiltro.convenio} onChange={e=>setGuiasFiltro(p=>({...p,convenio:e.target.value}))}>
                      <option value="">Todos os planos</option>
                      {convenios.map(c=><option key={c.id} value={c.id}>{c.nome}</option>)}
                    </select>
                    <select className="sel" style={{height:30,fontSize:11,padding:"0 8px",minWidth:118}} value={guiasFiltro.auth} onChange={e=>setGuiasFiltro(p=>({...p,auth:e.target.value}))}>
                      <option value="">Autorização</option>
                      <option value="sim">✓ Com autorização</option>
                      <option value="nao">✗ Sem autorização</option>
                    </select>
                    <select className="sel" style={{height:30,fontSize:11,padding:"0 8px",minWidth:110}} value={guiasFiltro.status} onChange={e=>setGuiasFiltro(p=>({...p,status:e.target.value}))}>
                      <option value="">Todos os status</option>
                      {Object.entries(STATUS_LABEL).map(([val,lbl])=><option key={val} value={val}>{lbl}</option>)}
                    </select>
                    {(guiasFiltro.busca||guiasFiltro.tipo||guiasFiltro.convenio||guiasFiltro.auth||guiasFiltro.status) &&
                      <button className="btn btn-ghost btn-sm" style={{height:30,fontSize:11}} onClick={()=>setGuiasFiltro({busca:"",tipo:"",convenio:"",auth:"",status:""})}>✕ Limpar</button>}
                    <span style={{fontSize:12,color:th.textFaint,marginLeft:"auto"}}>{guiasFiltradas.length}/{guias.length} · {guiasPag.total} total</span>
                  </div>
                  {/* ── Header com ordenação ── */}
                  <div style={{display:"grid",gridTemplateColumns:"34px 1fr 130px 90px 120px 140px 100px",gap:"0 20px",padding:"7px 14px",borderBottom:`1px solid ${th.borderSub}`,fontSize:12,color:th.textFaint,textTransform:"uppercase",letterSpacing:"0.1em",fontWeight:700,userSelect:"none"}}>
                    <div><div className={`chk ${selectedGuias.length>0&&selectedGuias.length===guiasFiltradas.length?"on":""}`} onClick={()=>setSelectedGuias(p=>p.length===guiasFiltradas.length?[]:guiasFiltradas.map(g=>g.id))}>{selectedGuias.length>0&&selectedGuias.length===guiasFiltradas.length&&<span style={{fontSize:9,color:"#000",fontWeight:900}}>✓</span>}</div></div>
                    <div style={{cursor:"pointer"}} onClick={()=>toggleSort(setGuiasSort,"paciente")}>Paciente<SortIcon sort={guiasSort} col="paciente"/></div>
                    <div style={{cursor:"pointer"}} onClick={()=>toggleSort(setGuiasSort,"tipo")}>Tipo<SortIcon sort={guiasSort} col="tipo"/></div>
                    <div style={{cursor:"pointer"}} onClick={()=>toggleSort(setGuiasSort,"cid")}>CID<SortIcon sort={guiasSort} col="cid"/></div>
                    <div>Autorização</div>
                    <div style={{cursor:"pointer"}} onClick={()=>toggleSort(setGuiasSort,"status")}>Status<SortIcon sort={guiasSort} col="status"/></div>
                    <div style={{textAlign:"right",cursor:"pointer"}} onClick={()=>toggleSort(setGuiasSort,"valor")}>Valor<SortIcon sort={guiasSort} col="valor"/></div>
                  </div>
                  {guiasFiltradas.length===0 && <div style={{padding:"24px",textAlign:"center",color:th.textFaint,fontSize:12}}>Nenhuma guia corresponde aos filtros.</div>}
                  {guiasFiltradas.map(g=>{
                    const sel=selectedGuias.includes(g.id);
                    const cv=rulesDB[g.convenio_id]||convenios.find(c=>c.id===g.convenio_id);
                    const ta=g.tipo_atendimento;
                    const st=g.status||"PENDENTE";
                    const ST_CFG = {
                      "PENDENTE":   {bg:"rgba(100,116,139,0.12)",  color:"#94a3b8",  dot:"#64748b",  label:"Pendente"},
                      "EM_REVISAO": {bg:"rgba(245,158,11,0.12)",   color:"#fbbf24",  dot:"#f59e0b",  label:"Em revisão"},
                      "APROVADA":   {bg:"rgba(22,163,74,0.12)",    color:"#4ade80",  dot:"#16a34a",  label:"Aprovada"},
                      "GLOSADA":    {bg:"rgba(220,38,38,0.12)",    color:"#f87171",  dot:"#dc2626",  label:"Glosada"},
                      "RECURSO":    {bg:"rgba(139,92,246,0.12)",   color:"#a78bfa",  dot:"#8b5cf6",  label:"Recurso"},
                    };
                    const sc = ST_CFG[st] || ST_CFG["PENDENTE"];
                    return (
                      <div key={g.id} className="trow" onClick={()=>setSelectedGuias(p=>sel?p.filter(x=>x!==g.id):[...p,g.id])}>
                        <div className={`chk ${sel?"on":""}`}>{sel&&<span style={{fontSize:9,color:"#000",fontWeight:900}}>✓</span>}</div>
                        <div>
                          <div style={{fontWeight:700,fontSize:14,marginBottom:3,color:th.text}}>{g.paciente_nome}</div>
                          <div style={{fontSize:12,display:"flex",alignItems:"center",gap:6,color:th.textDim}}>
                            <span style={{width:7,height:7,borderRadius:"50%",background:cv?.cor||"#475569",display:"inline-block"}}/>
                            {g.numero_guia} · {cv?.nome||"Geral"}
                          </div>
                        </div>
                        <div style={{display:"flex",alignItems:"center",gap:5}}>
  <span style={{fontSize:14}}>{TIPO_ICON[ta]||"📄"}</span>
  <span style={{padding:"3px 9px",borderRadius:4,fontSize:11,fontWeight:600,background:(TIPO_COR[ta]||"#94a3b8")+"22",color:TIPO_COR[ta]||"#94a3b8",border:`1px solid ${(TIPO_COR[ta]||"#94a3b8")}44`}}>{ta}</span>
</div>
                        <div style={{fontSize:13,color:th.textMid,fontWeight:500}}>{g.cid_principal}</div>
                        <div style={{fontSize:12}}>{g.numero_autorizacao?<span style={{color:"#16a34a"}}>✓ {g.numero_autorizacao.slice(-5)}</span>:<span style={{color:"#dc2626"}}>✗ Sem aut.</span>}</div>
                        <div onClick={e=>e.stopPropagation()}>
                          <select
                            value={st}
                            onChange={async e=>{
                              const ns=e.target.value; // valor uppercase (PENDENTE, EM_REVISAO, ...)
                              setGuias(prev=>prev.map(x=>x.id===g.id?{...x,status:ns}:x));
                              try { await guiasAPI.atualizarStatus(g.id, ns); showToast("Status atualizado","ok"); }
                              catch(_) { setGuias(prev=>prev.map(x=>x.id===g.id?{...x,status:st}:x)); showToast("Erro ao atualizar status","err"); }
                            }}
                            style={{background:sc.bg,border:"none",borderRadius:4,color:sc.color,fontSize:12,fontWeight:700,fontFamily:"'Inter',sans-serif",cursor:"pointer",padding:"4px 7px",width:"100%",outline:"none",letterSpacing:"0.03em"}}
                          >
                            {Object.entries(STATUS_LABEL).map(([val,lbl])=>(
                              <option key={val} value={val} style={{background:isDark?"#0d1117":"#fff",color:isDark?"#e2e8f0":"#0f172a"}}>{lbl}</option>
                            ))}
                          </select>
                        </div>
                        <div style={{textAlign:"right",fontSize:12,fontWeight:600,color:th.text}}>R$ {parseFloat(g.valor_total).toLocaleString("pt-BR",{minimumFractionDigits:2})}</div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* ══ ANALISE ══ */}
          {page==="analise" && (
            <div className="fade">
              {!manualAnalises ? (
                <div style={{display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",height:"50vh",gap:14}}>
                  <div style={{fontSize:40,opacity:0.12}}>◉</div>
                  <div style={{color:th.textDim,fontSize:13}}>Nenhuma análise manual executada ainda.</div>
                  <button className="btn btn-ghost" onClick={()=>setPage("guias")}>← Ir para Guias</button>
                </div>
              ) : (
                <>
                  <div style={{marginBottom:20,display:"flex",justifyContent:"space-between",alignItems:"flex-start"}}>
                    <div>
                      <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:3,color:th.text}}>Resultado — Fila Manual</h1>
                      <p style={{color:th.textDim,fontSize:11}}>{Object.values(manualAnalises).length} guia(s) · {regraAtivas} regras</p>
                    </div>
                    <div style={{display:"flex",gap:8}}>
                      <button className="btn btn-ghost" onClick={()=>setPage("guias")}><svg width="15" height="15" viewBox="0 0 15 15" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M7.5 1.5L2 4v5c0 3.3 2.5 5.5 5.5 6.2C10.5 14.5 13 12.3 13 9V4z" fill="currentColor" fillOpacity=".2" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"/><path d="M8.5 5L6 8.5h3L7 11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>Nova Análise</button>
                      <button className="btn btn-excel" disabled={excelLoading} onClick={exportarExcel}><svg width="16" height="16" viewBox="0 0 16 16" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M2.5 1.5h8l3 3v10h-11z" fill="currentColor" fillOpacity=".1" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><path d="M10.5 1.5v3h3" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><text x="7" y="10.5" fontSize="5.5" fill="currentColor" textAnchor="middle" fontWeight="bold" fontFamily="Arial">XLS</text></svg>{excelLoading?"Gerando…":"Exportar Excel"}</button>
                      <button className="btn btn-pdf" onClick={()=>exportarLotePDF(manualAnalises)}><svg width="16" height="16" viewBox="0 0 16 16" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M2.5 1.5h8l3 3v10h-11z" fill="currentColor" fillOpacity=".1" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><path d="M10.5 1.5v3h3" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><text x="7" y="10.5" fontSize="5.5" fill="currentColor" textAnchor="middle" fontWeight="bold" fontFamily="Arial">PDF</text></svg>Exportar PDF</button>
                    </div>
                  </div>
                  <div className="gg-metric-grid" style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:9,marginBottom:18}}>
                    <MetricCard l="Riscos" v={mRiscos} c="#f59e0b" s="ocorrências"/>
                    <MetricCard l="Guias com Risco" v={`${mGuiasRisco}/${Object.values(manualAnalises).length}`} c="#f87171" s="requer atenção"/>
                    <MetricCard l="Valor em Risco" v={`R$ ${mValorRisco.toLocaleString("pt-BR",{minimumFractionDigits:2})}`} c="#fbbf24" s="possível glosa"/>
                    <MetricCard l="Críticos" v={mCriticos} c="#dc2626" s="alta prioridade"/>
                  </div>
                  {/* ── Barra de Filtros Resultado ── */}
                  <div style={{display:"flex",gap:7,marginBottom:12,flexWrap:"wrap",alignItems:"center"}}>
                    <input className="inp" style={{flex:1,minWidth:160,height:30,fontSize:11,padding:"0 10px"}} placeholder="🔍 Buscar paciente ou nº guia..." value={analFiltro.busca} onChange={e=>setAnalFiltro(p=>({...p,busca:e.target.value}))}/>
                    <select className="sel" style={{height:30,fontSize:11,padding:"0 8px",minWidth:110}} value={analFiltro.nivel} onChange={e=>setAnalFiltro(p=>({...p,nivel:e.target.value}))}>
                      <option value="">Todos os níveis</option>
                      {["CRITICO","ALTO","MEDIO","BAIXO"].map(n=><option key={n}>{n}</option>)}
                    </select>
                    <select className="sel" style={{height:30,fontSize:11,padding:"0 8px",minWidth:130}} value={analFiltro.convenio} onChange={e=>setAnalFiltro(p=>({...p,convenio:e.target.value}))}>
                      <option value="">Todos os planos</option>
                      {convenios.map(c=><option key={c.id} value={c.id}>{c.nome}</option>)}
                    </select>
                    <div style={{display:"flex",gap:4,marginLeft:"auto",alignItems:"center"}}>
                      <span style={{fontSize:12,color:th.textFaint}}>Ordenar:</span>
                      {[["score","Score"],["nivel","Nível"],["valor","Valor"],["paciente","Paciente"]].map(([col,lbl])=>(
                        <button key={col} className="btn btn-ghost btn-sm" style={{height:28,fontSize:10,padding:"0 8px",background:analSort.col===col?(isDark?"rgba(245,158,11,0.12)":"rgba(245,158,11,0.15)"):"",color:analSort.col===col?"#f59e0b":th.textDim}} onClick={()=>toggleSort(setAnalSort,col)}>
                          {lbl}{analSort.col===col?(analSort.dir==="asc"?" ↑":" ↓"):""}
                        </button>
                      ))}
                    </div>
                    {(analFiltro.busca||analFiltro.nivel||analFiltro.convenio) &&
                      <button className="btn btn-ghost btn-sm" style={{height:30,fontSize:11}} onClick={()=>setAnalFiltro({busca:"",nivel:"",convenio:""})}>✕ Limpar</button>}
                    <span style={{fontSize:12,color:th.textFaint}}>{analFiltradas.length}/{Object.values(manualAnalises).length}</span>
                  </div>
                  <div style={{display:"grid",gap:9}}>{analFiltradas.map(a=><GuiaExpandida key={a.guia.id} {...a}/>)}</div>
                </>
              )}
            </div>
          )}

          {/* ══ TISS ══ */}
          {page==="tiss" && (
            <div className="fade">
              <div style={{marginBottom:24,display:"flex",justifyContent:"space-between",alignItems:"flex-start",flexWrap:"wrap",gap:10}}>
                <div>
                  <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:4,color:th.text}}>Importar Arquivo</h1>
                  <p style={{color:th.textDim,fontSize:13,fontFamily:"'Inter',sans-serif"}}>
                    {tissState.step==="done" && tissState.parseResult
                      ? `Lote #${tissState.parseResult.loteInfo.numLote} · ${tissState.fileName} · ${fmtDateTime(new Date().toISOString())}`
                      : "Importe XML TISS ou Planilha Excel para análise automática de risco de glosa."
                    }
                  </p>
                </div>
                {tissState.step!=="idle" && <button className="btn btn-ghost" onClick={tissReset}>↺ Novo lote</button>}
              </div>

              {tissState.step==="idle" && (
                <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:16}}>
                  {/* ── XML TISS ── */}
                  <div ref={dropRef} className="dropzone" onDrop={handleFileDrop} onDragOver={e=>e.preventDefault()} onClick={()=>fileInputRef.current?.click()}
                    style={{padding:"44px 24px"}}>
                    <input ref={fileInputRef} type="file" accept=".xml,text/xml,application/xml" multiple style={{display:"none"}} onChange={handleFileDrop}/>
                    <div style={{width:52,height:52,borderRadius:14,background:"rgba(245,158,11,0.12)",display:"flex",alignItems:"center",justifyContent:"center",margin:"0 auto 14px"}}>
                      <svg width="24" height="24" viewBox="0 0 16 16" fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round">
                        <path d="M8 11V3M5 6l3-3 3 3"/><path d="M2 13h12"/>
                      </svg>
                    </div>
                    <div style={{fontFamily:"'Inter',sans-serif",fontWeight:600,fontSize:15,color:th.textMid,marginBottom:5}}>Arquivo XML TISS</div>
                    <div style={{fontFamily:"'Inter',sans-serif",fontSize:12,color:th.textDim,marginBottom:14}}>Para clínicas com sistema de gestão</div>
                    <div style={{display:"flex",gap:6,flexWrap:"wrap",justifyContent:"center"}}>
                      {["SP-SADT","Internação","Honorário","Consulta"].map(t=>(
                        <span key={t} style={{padding:"2px 8px",borderRadius:4,background:"rgba(20,184,166,0.1)",border:"1px solid rgba(20,184,166,0.2)",fontSize:10,color:th.tealText,fontFamily:"'Inter',sans-serif"}}>{t}</span>
                      ))}
                    </div>
                  </div>

                  {/* ── Excel ── */}
                  <div className="dropzone" onClick={()=>excelInputRef.current?.click()}
                    style={{padding:"44px 24px",borderColor:"rgba(34,197,94,0.3)",cursor:"pointer"}}>
                    <input ref={excelInputRef} type="file" accept=".xlsx,.xls" style={{display:"none"}} onChange={handleExcelUpload}/>
                    <div style={{width:52,height:52,borderRadius:14,background:"rgba(34,197,94,0.12)",display:"flex",alignItems:"center",justifyContent:"center",margin:"0 auto 14px"}}>
                      {excelLoading
                        ? <span style={{fontSize:22,color:"#22c55e"}} className="pulse">⟳</span>
                        : <svg width="24" height="24" viewBox="0 0 16 16" fill="none" stroke="#22c55e" strokeWidth="1.5" strokeLinecap="round">
                            <rect x="2" y="1.5" width="9" height="13" rx="1.5" fill="rgba(34,197,94,0.12)"/>
                            <path d="M5 5.5h4M5 8h4M5 10.5h2.5"/>
                            <path d="M13 14V9M11 11l2-2 2 2" strokeWidth="1.4"/>
                          </svg>
                      }
                    </div>
                    <div style={{fontFamily:"'Inter',sans-serif",fontWeight:600,fontSize:15,color:th.textMid,marginBottom:5}}>
                      {excelLoading ? "Importando..." : "Planilha Excel"}
                    </div>
                    <div style={{fontFamily:"'Inter',sans-serif",fontSize:12,color:th.textDim,marginBottom:14}}>Para clínicas que usam planilhas</div>
                    <button
                      onClick={e=>{e.stopPropagation();downloadExcelTemplate();}}
                      style={{background:"none",border:`1px solid rgba(34,197,94,0.4)`,borderRadius:5,color:"#22c55e",fontSize:11,padding:"4px 12px",cursor:"pointer",fontFamily:"'Inter',sans-serif"}}>
                      ↓ Baixar template
                    </button>
                  </div>
                </div>
              )}

              {tissState.step==="erro" && (
                <div style={{padding:"24px",background:isDark?"rgba(220,38,38,0.08)":"rgba(220,38,38,0.06)",border:"1px solid rgba(220,38,38,0.3)",borderRadius:8}}>
                  <div style={{display:"flex",alignItems:"center",gap:10,marginBottom:14}}>
                    <span style={{fontSize:22}}>⚠️</span>
                    <div>
                      <div style={{fontWeight:700,fontSize:13,color:th.dangerText,marginBottom:2}}>Formato de arquivo inválido</div>
                      <div style={{fontSize:11,color:th.textDim}}>Arquivo: {tissState.fileName}</div>
                    </div>
                  </div>
                  <pre style={{fontSize:11,color:th.textMid,lineHeight:1.7,whiteSpace:"pre-wrap",margin:"0 0 16px 0",fontFamily:"'JetBrains Mono',monospace"}}>
                    {tissState.erroMsg}
                  </pre>
                  <div style={{padding:"12px 14px",background:isDark?"rgba(245,158,11,0.06)":"rgba(245,158,11,0.1)",border:"1px solid rgba(245,158,11,0.25)",borderRadius:6,marginBottom:16}}>
                    <div style={{fontSize:10,color:"#f59e0b",fontWeight:700,textTransform:"uppercase",letterSpacing:"0.1em",marginBottom:6}}>Exemplo de XML TISS válido</div>
                    <pre style={{fontSize:10,color:th.textMid,lineHeight:1.6,margin:0,fontFamily:"'JetBrains Mono',monospace",whiteSpace:"pre-wrap"}}>{`<?xml version="1.0" encoding="UTF-8"?>
<ans:mensagemTISS xmlns:ans="http://www.ans.gov.br/padroes/tiss/schemas">
  <ans:prestadorParaOperadora>
    <ans:loteGuias>
      <ans:guiaSP-SADT>
        <ans:cabecalhoGuia>
          <ans:numeroGuiaPrestador>GUIA-001</ans:numeroGuiaPrestador>
        </ans:cabecalhoGuia>
        <ans:dadosBeneficiario>
          <ans:nomeBeneficiario>NOME DO PACIENTE</ans:nomeBeneficiario>
        </ans:dadosBeneficiario>
        ...
      </ans:guiaSP-SADT>
    </ans:loteGuias>
  </ans:prestadorParaOperadora>
</ans:mensagemTISS>`}</pre>
                  </div>
                  <button className="btn btn-ghost" onClick={tissReset}>← Tentar novamente</button>
                </div>
              )}

              {tissState.step==="analyzing" && (
                <div style={{padding:"32px 24px",background:isDark?"rgba(245,158,11,0.04)":"rgba(245,158,11,0.08)",border:"1px solid rgba(245,158,11,0.2)",borderRadius:8}}>
                  <div style={{display:"flex",justifyContent:"space-between",marginBottom:10,fontSize:13}}>
                    <span style={{color:"#f59e0b"}} className="pulse">⚡ Enviando e analisando...</span>
                    <span style={{color:th.textDim}}>{Math.round(tissState.progresso)}%</span>
                  </div>
                  <div className="pbar"><div className="pfill" style={{width:`${tissState.progresso}%`}}/></div>
                </div>
              )}

              {tissState.step==="done" && tissState.parseResult && tAn && (
                <>
                  <div style={{display:"grid",gridTemplateColumns:"repeat(5,1fr)",gap:9,marginBottom:16}}>
                    {[{l:"Arquivo",v:tissState.fileName||"—",c:"#f59e0b"},{l:"Versão TISS",v:tissState.parseResult.loteInfo.versao,c:"#38bdf8"},
                      {l:"Nº do Lote",v:tissState.parseResult.loteInfo.numLote,c:"#a78bfa"},
                      {l:"Guias",v:tissState.selectedIds.length,c:"#4ade80"},{l:"Riscos",v:tRiscos,c:"#f87171"}
                    ].map((m,i)=>(
                      <div key={i} className="metric"><div className="m-accent" style={{background:m.c}}/>
                        <div className="st">{m.l}</div>
                        <div style={{fontFamily:"'Sora',sans-serif",fontSize:13,fontWeight:700,color:m.c,wordBreak:"break-all"}}>{m.v}</div>
                      </div>
                    ))}
                  </div>
                  {tissState.parseResult.logs?.length>0 && (
                    <div style={{marginBottom:14}}>
                      <details>
                        <summary style={{cursor:"pointer",fontSize:11,color:th.textDim,textTransform:"uppercase",letterSpacing:"0.1em",padding:"6px 0",userSelect:"none",fontWeight:700}}>
                          ▸ Log do Parser ({tissState.parseResult.logs.length} eventos)
                        </summary>
                        <div style={{marginTop:8,maxHeight:160,overflowY:"auto",padding:"4px 0"}}>
                          {tissState.parseResult.logs.map((l,i)=>{
                            const cols={info:"#38bdf8",ok:"#4ade80",warn:"#fbbf24",error:"#f87171"};
                            const icons={info:"ℹ",ok:"✓",warn:"⚠",error:"✕"};
                            return (<div key={i} className="log-line" style={{background:`${cols[l.tipo]||"#6b8599"}18`}}>
                              <span style={{color:cols[l.tipo]||"#6b8599",flexShrink:0}}>{icons[l.tipo]}</span>
                              <span style={{color:th.logText,fontSize:10}}>{l.msg}</span>
                            </div>);
                          })}
                        </div>
                      </details>
                    </div>
                  )}
                  <div className="gg-metric-grid" style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:9,marginBottom:16}}>
                    <MetricCard l="Guias c/ Risco" v={`${tGuiasRisco}/${tissState.selectedIds.length}`} c="#f87171" s="requer atenção"/>
                    <MetricCard l="Valor em Risco" v={`R$ ${tValorRisco.toLocaleString("pt-BR",{minimumFractionDigits:2})}`} c="#fbbf24" s="possível glosa"/>
                    <MetricCard l="Críticos" v={tCriticos} c="#dc2626" s="alta prioridade"/>
                    <MetricCard l="Score Médio" v={Math.round(Object.values(tAn).reduce((a,r)=>a+r.score,0)/Math.max(1,Object.values(tAn).length))} c="#a78bfa" s="média das guias"/>
                  </div>
                  <div style={{display:"grid",gap:9}}>{Object.values(tAn).map(a=><GuiaExpandida key={a.guia.id} {...a}/>)}</div>
                  <div style={{marginTop:18,padding:"14px 16px",background:isDark?"rgba(245,158,11,0.04)":"rgba(245,158,11,0.08)",border:"1px solid rgba(245,158,11,0.2)",borderRadius:7,display:"flex",alignItems:"center",justifyContent:"space-between"}}>
                    <div style={{fontSize:12,color:th.textDim,fontFamily:"'Inter',sans-serif"}}>Análise concluída com sucesso</div>
                    <div style={{display:"flex",gap:8}}>
                      <button className="btn btn-excel btn-sm" disabled={excelLoading} onClick={exportarExcel}><svg width="16" height="16" viewBox="0 0 16 16" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M2.5 1.5h8l3 3v10h-11z" fill="currentColor" fillOpacity=".1" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><path d="M10.5 1.5v3h3" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><text x="7" y="10.5" fontSize="5.5" fill="currentColor" textAnchor="middle" fontWeight="bold" fontFamily="Arial">XLS</text></svg>{excelLoading?"Gerando…":"Exportar Excel"}</button>
                      <button className="btn btn-pdf btn-sm" onClick={()=>exportarLotePDF(tAn)}><svg width="16" height="16" viewBox="0 0 16 16" fill="none" style={{marginRight:6,verticalAlign:"middle"}}><path d="M2.5 1.5h8l3 3v10h-11z" fill="currentColor" fillOpacity=".1" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><path d="M10.5 1.5v3h3" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round"/><text x="7" y="10.5" fontSize="5.5" fill="currentColor" textAnchor="middle" fontWeight="bold" fontFamily="Arial">PDF</text></svg>Exportar PDF</button>
                      <button className="btn btn-teal btn-sm" onClick={tissReset}>↺ Novo Lote</button>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}

          {/* ══ CONTRATO IA — Revisão ══ */}
          {page==="contrato-revisao" && contratoIA && (
            <div className="fade">
              <div style={{marginBottom:20,display:"flex",justifyContent:"space-between",alignItems:"flex-start"}}>
                <div>
                  <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:4,color:th.text}}>
                    🤖 Regras Geradas por IA
                  </h1>
                  <p style={{color:th.textDim,fontSize:13}}>
                    Contrato: <strong style={{color:th.text}}>{contratoIA.convenio_nome}</strong>
                    {" · "}{contratoIA.total} regra(s) identificada(s)
                  </p>
                </div>
                <div style={{display:"flex",gap:8}}>
                  <button className="btn btn-ghost" onClick={()=>{setContratoIA(null);setPage("regras");}}>
                    ✕ Cancelar
                  </button>
                  <button className="btn btn-amber"
                    onClick={salvarRegrasContrato}
                    disabled={!Object.values(contratoSelecionadas).some(Boolean)}>
                    ✓ Salvar Selecionadas ({Object.values(contratoSelecionadas).filter(Boolean).length})
                  </button>
                </div>
              </div>

              {/* Resumo da IA */}
              <div style={{padding:"14px 18px",background:isDark?"rgba(245,158,11,0.08)":"#fffbeb",border:"1px solid rgba(245,158,11,0.3)",borderRadius:8,marginBottom:18,fontSize:13,color:th.textMid,lineHeight:1.7}}>
                <span style={{fontWeight:700,color:"#f59e0b"}}>📋 Resumo: </span>{contratoIA.resumo}
              </div>

              {/* Seleção rápida */}
              <div style={{display:"flex",gap:8,marginBottom:14,alignItems:"center"}}>
                <span style={{fontSize:12,color:th.textDim}}>Selecionar:</span>
                <button className="btn btn-ghost btn-sm" onClick={()=>{const s={};contratoIA.regras.forEach((_,i)=>{s[i]=true;});setContratoSelecionadas(s);}}>Todas</button>
                <button className="btn btn-ghost btn-sm" onClick={()=>setContratoSelecionadas({})}>Nenhuma</button>
                {["CRITICO","ALTO","MEDIO","BAIXO"].map(n=>(
                  <button key={n} className="btn btn-ghost btn-sm" onClick={()=>{
                    const s={};
                    contratoIA.regras.forEach((r,i)=>{if(r.nivel===n)s[i]=true;});
                    setContratoSelecionadas(s);
                  }}>{n}</button>
                ))}
              </div>

              {/* Lista de regras */}
              <div style={{display:"flex",flexDirection:"column",gap:8}}>
                {contratoIA.regras.map((r, i) => {
                  const ncv2 = nc[r.nivel] || nc.MEDIO;
                  const sel = !!contratoSelecionadas[i];
                  return (
                    <div key={i} onClick={()=>setContratoSelecionadas(p=>({...p,[i]:!p[i]}))}
                      style={{cursor:"pointer",padding:"14px 16px",borderRadius:8,border:`1px solid ${sel?ncv2.border:th.border}`,
                        background:sel?(isDark?"rgba(245,158,11,0.05)":"#fffbeb"):th.card,
                        opacity:sel?1:0.55,transition:"all .15s",display:"flex",gap:14,alignItems:"flex-start"}}>
                      <div style={{marginTop:2,flexShrink:0}}>
                        <div style={{width:18,height:18,borderRadius:4,border:`2px solid ${sel?"#f59e0b":th.textFaint}`,
                          background:sel?"#f59e0b":"transparent",display:"flex",alignItems:"center",justifyContent:"center",fontSize:11,color:"#1e293b",fontWeight:800}}>
                          {sel?"✓":""}
                        </div>
                      </div>
                      <div style={{flex:1,minWidth:0}}>
                        <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:4,flexWrap:"wrap"}}>
                          <span style={{fontWeight:700,fontSize:14,color:th.text}}>{r.nome}</span>
                          <span style={{fontSize:10,padding:"2px 7px",borderRadius:4,background:ncv2.bg,color:ncv2.c,fontWeight:700,border:`1px solid ${ncv2.border}`}}>{r.nivel}</span>
                          <span style={{fontSize:10,color:th.textFaint,fontFamily:"monospace"}}>{r.codigo}</span>
                          <span style={{fontSize:10,color:th.textFaint}}>{r.categoria}</span>
                        </div>
                        <div style={{fontSize:12,color:th.textMid,marginBottom:4}}>{r.descricao}</div>
                        <div style={{fontSize:12,color:"#f59e0b",fontStyle:"italic"}}>💬 {r.mensagem}</div>
                      </div>
                      <div style={{flexShrink:0,fontSize:11,color:th.textFaint,textAlign:"right"}}>
                        peso {r.peso}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* ══ REGRAS ══ */}
          {page==="regras" && (
            <div className="fade">
              <div style={{marginBottom:20}}>
                <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:3,color:th.text}}>Banco de Regras</h1>
                <p style={{color:th.textDim,fontSize:13}}>Regras globais + específicas por convênio. Aplicadas em cascata em toda análise.</p>
              </div>
              <div style={{display:"flex",borderBottom:`1px solid ${th.borderHead}`,marginBottom:16,gap:2,overflowX:"auto"}}>
                {Object.values(rulesDB).map(cv=>(
                  <button key={cv.id} className={`nav-tab ${activeConvenio===cv.id?"on":""}`} onClick={()=>setActiveConvenio(cv.id)} style={{display:"flex",alignItems:"center",gap:6}}>
                    <span style={{width:7,height:7,borderRadius:"50%",background:cv.cor,display:"inline-block",opacity:activeConvenio===cv.id?1:0.5}}/>
                    {cv.nome}
                    <span style={{opacity:0.5,fontSize:10}}>({cv.regras.length})</span>
                  </button>
                ))}
              </div>
              {rulesDB[activeConvenio] && (()=>{
                const cv=rulesDB[activeConvenio];
                const ativas=cv.regras.filter(r=>r.ativo).length;
                return (
                  <>
                    <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:12}}>
                      <div style={{display:"flex",alignItems:"center",gap:10}}>
                        <span style={{width:9,height:9,borderRadius:"50%",background:cv.cor,boxShadow:`0 0 9px ${cv.cor}66`,display:"inline-block"}}/>
                        <span style={{fontFamily:"'Inter',sans-serif",fontWeight:600,fontSize:15,color:th.text}}>{cv.nome}</span>
                        <span style={{fontSize:13,color:th.textDim}}>{ativas}/{cv.regras.length} ativas</span>
                      </div>
                      <div style={{display:"flex",gap:7}}>
                        <button className="btn btn-ghost btn-sm" disabled={seedLoading} onClick={seedBancoRegras} title="Carregar banco de 52 regras para os 4 convênios">
                          {seedLoading ? <span className="pulse">⟳</span> : "⬡"} Banco de Regras
                        </button>
                        {activeConvenio !== "global" && (
                          <label className="btn btn-ghost btn-sm" style={{cursor:"pointer",display:"flex",alignItems:"center",gap:5}} title="Analisar contrato PDF com IA">
                            <input type="file" accept=".pdf" style={{display:"none"}} disabled={contratoLoading}
                              onChange={e => { const f = e.target.files?.[0]; e.target.value=""; if(f) analisarContrato(activeConvenio, f); }}/>
                            {contratoLoading ? <span className="pulse">⟳ Analisando...</span> : "🤖 IA: Importar Contrato"}
                          </label>
                        )}
                        <button className="btn btn-amber btn-sm" onClick={()=>openNew(activeConvenio)}>+ Nova Regra</button>
                      </div>
                    </div>
                    {cv.regras.length===0 ? (
                      <div style={{padding:"32px 24px",textAlign:"center"}}>
                        <div style={{fontSize:28,marginBottom:12,opacity:0.2}}>⬡</div>
                        <div style={{fontFamily:"'Sora',sans-serif",fontWeight:700,fontSize:14,color:th.text,marginBottom:6}}>Nenhuma regra cadastrada</div>
                        <div style={{fontSize:11,color:th.textDim,marginBottom:18,lineHeight:1.7}}>
                          Popule instantaneamente com um banco de {" "}
                          <span style={{color:"#f59e0b",fontWeight:700}}>52 regras reais</span> cobrindo os
                          principais motivos de glosa dos 4 maiores planos do Brasil.
                        </div>
                        <button className="btn btn-amber" disabled={seedLoading} onClick={seedBancoRegras} style={{marginBottom:16}}>
                          {seedLoading ? <span className="pulse">⟳ Criando regras...</span> : "⬡ Carregar Banco de Regras"}
                        </button>
                        <div style={{display:"flex",justifyContent:"center",gap:8,flexWrap:"wrap",marginBottom:16}}>
                          {[["Bradesco Saúde","#ef4444"],["Unimed","#22c55e"],["Amil","#a855f7"],["SulAmérica","#3b82f6"],["Globais","#f59e0b"]].map(([n,c])=>(
                            <span key={n} style={{padding:"3px 10px",borderRadius:4,background:c+"18",border:`1px solid ${c}44`,color:c,fontSize:10,fontWeight:700}}>{n}</span>
                          ))}
                        </div>
                        <div style={{fontSize:12,color:th.textFaint}}>Ou crie manualmente clicando em "Nova Regra" acima.</div>
                      </div>
                    ) : (
                      <div className="card">
                        <div className="rule-head">
                          <div>Ativo</div>
                          <div>Regra</div>
                          <div>Nível</div>
                          <div>Peso</div>
                          <div style={{textAlign:"right"}}>Ações</div>
                        </div>
                        {cv.regras.map(r=>{
                          const ncv=nc[r.nivel]||nc.MEDIO;
                          return (
                            <div key={r.id} className="rule-row" style={{opacity:r.ativo?1:0.4}}>
                              <button className={`tog ${r.ativo?"on":"off"}`} onClick={()=>toggleRegra(activeConvenio,r.id)}/>
                              <div style={{minWidth:0}}>
                                <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:4}}>
                                  <span style={{fontWeight:600,fontSize:14,color:th.text}}>{r.nome}</span>
                                  <span style={{fontSize:10,color:th.textFaint,fontFamily:"'JetBrains Mono',monospace"}}>{r.codigo||r.id}</span>
                                </div>
                                <div style={{fontSize:12,color:th.textDim,lineHeight:1.5}}>{r.categoria}{r.descricao?" · "+r.descricao:""}</div>
                              </div>
                              <div><span className="badge" style={{background:ncv.badge+"22",color:ncv.text,border:`1px solid ${ncv.badge}44`,fontSize:11}}>{r.nivel}</span></div>
                              <div style={{fontSize:13,fontWeight:600,color:th.textMid}}>+{r.peso}</div>
                              <div style={{display:"flex",gap:6,justifyContent:"flex-end"}}>
                                <button className="btn btn-ghost btn-sm" onClick={()=>openEdit(activeConvenio,r)}>✎</button>
                                <button className="btn btn-danger btn-sm" onClick={()=>deleteRegra(activeConvenio,r.id)}>✕</button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                    {activeConvenio!=="global" && (
                      <div style={{marginTop:13,padding:"10px 14px",background:isDark?"rgba(245,158,11,0.03)":"rgba(245,158,11,0.07)",border:"1px solid rgba(245,158,11,0.15)",borderRadius:7,fontSize:11,color:th.textDim}}>
                        <span style={{color:"#f59e0b",fontWeight:700}}>⬡ Cascata:</span> As {rulesDB.global?.regras.filter(r=>r.ativo).length||0} regras globais ativas são aplicadas junto com as regras de {cv.nome}.
                      </div>
                    )}
                  </>
                );
              })()}
            </div>
          )}

          {page==="anotacoes" && (
            <div className="card" style={{padding:"22px 24px"}}>
              <div style={{marginBottom:20}}>
                <h1 style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,marginBottom:3,color:th.text}}>Anotações</h1>
                <p style={{color:th.textDim,fontSize:13}}>Todas as anotações registradas nas guias do tenant</p>
              </div>
              {(()=>{
                // Coleta todas as anotações de todas as guias carregadas
                const todas = Object.entries(anotacoes).flatMap(([gid, anots])=>
                  anots.map(a=>({...a, _guia: guias.find(g=>g.id===gid)}))
                ).sort((a,b)=>new Date(b.criado_em)-new Date(a.criado_em));

                if(todas.length===0) return (
                  <div style={{textAlign:"center",padding:"40px 0",color:th.textFaint}}>
                    <div style={{fontSize:36,marginBottom:10}}>✎</div>
                    <div style={{fontSize:13}}>Nenhuma anotação ainda.</div>
                    <div style={{fontSize:12,marginTop:6}}>Abra uma guia na aba Resultado e expanda-a para adicionar anotações.</div>
                  </div>
                );

                return todas.map(a=>{
                  const tc = TIPOS_ANOTACAO.find(t=>t.value===a.tipo)||TIPOS_ANOTACAO[0];
                  const todasAnalises = {...(manualAnalises||{}), ...(tAn||{})};
                  const podeNavegar = a._guia && !!todasAnalises[a._guia.id];
                  const abaDestino  = tAn && tAn[a._guia?.id] ? "tiss" : "analise";
                  const irParaGuia = () => {
                    if (!podeNavegar) return;
                    setExpandedGuia(a._guia.id);
                    setPage(abaDestino);
                    setTimeout(()=>{
                      const el = document.getElementById(`guia-card-${a._guia.id}`);
                      if (el) el.scrollIntoView({behavior:"smooth",block:"center"});
                    }, 120);
                  };
                  return (
                    <div key={a.id} style={{marginBottom:10,padding:"12px 14px",borderRadius:7,background:isDark?"rgba(255,255,255,0.03)":"rgba(0,0,0,0.02)",border:`1px solid ${th.borderSub}`}}>
                      <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:6,flexWrap:"wrap"}}>
                        <span style={{fontSize:10,fontWeight:700,padding:"1px 8px",borderRadius:3,background:tc.cor+"20",color:tc.cor,border:`1px solid ${tc.cor}44`,textTransform:"uppercase",letterSpacing:"0.08em"}}>{tc.label}</span>
                        {a._guia && <span style={{fontSize:13,color:th.textMid,fontWeight:600}}>{a._guia.paciente||a._guia.paciente_nome}</span>}
                        {a._guia && (
                          <span
                            onClick={podeNavegar ? irParaGuia : undefined}
                            title={podeNavegar ? "Ir para o resultado desta guia" : "Execute a análise desta guia para navegar"}
                            style={{fontSize:13,color:podeNavegar?"#f59e0b":th.textFaint,cursor:podeNavegar?"pointer":"default",fontFamily:"'JetBrains Mono',monospace",fontWeight:600,padding:"2px 8px",borderRadius:4,border:podeNavegar?"1px solid #f59e0b44":`1px solid ${th.borderSub}`,background:podeNavegar?"rgba(245,158,11,0.08)":"transparent",transition:"all .15s"}}
                          >{a._guia.numero_guia}{podeNavegar?" ↗":""}</span>
                        )}
                        <span style={{marginLeft:"auto",fontSize:11,color:th.textFaint}}>{a.autor_nome}</span>
                        <span style={{fontSize:11,color:th.textFaint}}>{a.criado_em?fmtDateTime(a.criado_em):""}</span>
                      </div>
                      <div style={{fontSize:13,color:th.textMid,lineHeight:1.5,whiteSpace:"pre-wrap"}}>{a.texto}</div>
                    </div>
                  );
                });
              })()}
            </div>
          )}

        </div>
      </div>

      {/* ── Modal Convênio ── */}
      {modalConvenio && (
        <div onClick={()=>setModalConvenio(null)} style={{position:"fixed",inset:0,background:"rgba(0,0,0,0.7)",zIndex:1000,display:"flex",alignItems:"center",justifyContent:"center",padding:20}}>
          <div onClick={e=>e.stopPropagation()} style={{width:"100%",maxWidth:860,maxHeight:"88vh",overflowY:"auto",background:th.bgCard,border:`1px solid ${th.border}`,borderRadius:12,boxShadow:"0 32px 80px rgba(0,0,0,0.5)"}}>
            {/* Header */}
            <div style={{padding:"20px 24px",borderBottom:`1px solid ${th.borderSub}`,display:"flex",alignItems:"center",justifyContent:"space-between",position:"sticky",top:0,background:th.bgCard,zIndex:1}}>
              <div style={{display:"flex",alignItems:"center",gap:10}}>
                <span style={{width:12,height:12,borderRadius:"50%",background:modalConvenio.cor,boxShadow:`0 0 8px ${modalConvenio.cor}66`,display:"inline-block"}}/>
                <span style={{fontFamily:"'Inter',sans-serif",fontWeight:700,fontSize:17,color:th.text}}>{modalConvenio.nome}</span>
              </div>
              <button onClick={()=>setModalConvenio(null)} style={{background:"none",border:"none",cursor:"pointer",color:th.textFaint,fontSize:20,lineHeight:1}}>✕</button>
            </div>

            <div style={{padding:"20px 24px"}}>
              {convenioLoading && <div style={{textAlign:"center",padding:40,color:th.textDim,fontSize:13}} className="pulse">Carregando...</div>}

              {convenioDetalhe && (<>
                {/* Métricas */}
                <div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:10,marginBottom:20}}>
                  {[
                    {l:"Total de Guias",   v:convenioDetalhe.metricas.total_guias, c:th.text},
                    {l:"Valor Faturado",   v:`R$ ${convenioDetalhe.metricas.valor_total.toLocaleString("pt-BR",{minimumFractionDigits:2})}`, c:"#38bdf8"},
                    {l:"Valor em Risco",   v:`R$ ${convenioDetalhe.metricas.valor_risco.toLocaleString("pt-BR",{minimumFractionDigits:2})}`, c:"#fbbf24"},
                    {l:"Total de Riscos",  v:convenioDetalhe.metricas.total_riscos, c:"#f87171"},
                    {l:"Taxa de Glosa",    v:`${convenioDetalhe.metricas.taxa_glosa}%`, c:convenioDetalhe.metricas.taxa_glosa>50?"#f87171":convenioDetalhe.metricas.taxa_glosa>25?"#fbbf24":"#4ade80"},
                    {l:"Score Médio",      v:convenioDetalhe.metricas.score_medio, c:"#a78bfa"},
                  ].map((m,i)=>(
                    <div key={i} className="metric" style={{padding:"12px 14px"}}>
                      <div className="st" style={{fontSize:10}}>{m.l}</div>
                      <div style={{fontFamily:"'Inter',sans-serif",fontSize:20,fontWeight:700,color:m.c,marginTop:4}}>{m.v}</div>
                    </div>
                  ))}
                </div>

                {/* Evolução Mensal */}
                <div style={{background:th.bg,border:`1px solid ${th.borderSub}`,borderRadius:8,padding:"16px 18px",marginBottom:16}}>
                  <div style={{fontWeight:700,fontSize:14,color:th.text,marginBottom:14}}>Evolução Mensal</div>
                  <div style={{display:"grid",gridTemplateColumns:"repeat(6,1fr)",gap:6}}>
                    {convenioDetalhe.evolucao.map((e,i)=>{
                      const maxVal = Math.max(...convenioDetalhe.evolucao.map(x=>x.valor_faturado),1);
                      const pct = Math.round((e.valor_faturado/maxVal)*100);
                      const pctRisco = e.valor_faturado>0?Math.round((e.valor_risco/e.valor_faturado)*100):0;
                      return (
                        <div key={i} style={{textAlign:"center"}}>
                          <div style={{fontSize:10,color:th.textFaint,marginBottom:6}}>{e.label}</div>
                          <div style={{height:60,display:"flex",flexDirection:"column",justifyContent:"flex-end",gap:2,marginBottom:4}}>
                            <div style={{borderRadius:"2px 2px 0 0",background:"rgba(56,189,248,0.3)",height:`${pct}%`,minHeight:2,position:"relative"}}>
                              <div style={{position:"absolute",bottom:0,left:0,right:0,borderRadius:"2px 2px 0 0",background:"#fbbf24",height:`${pctRisco}%`,minHeight:e.valor_risco>0?2:0}}/>
                            </div>
                          </div>
                          <div style={{fontSize:10,color:th.textMid,fontWeight:600}}>{e.guias}</div>
                          <div style={{fontSize:9,color:th.textFaint}}>guias</div>
                        </div>
                      );
                    })}
                  </div>
                  <div style={{display:"flex",gap:14,marginTop:10,fontSize:11,color:th.textFaint}}>
                    <span><span style={{display:"inline-block",width:10,height:10,background:"rgba(56,189,248,0.4)",borderRadius:2,marginRight:4}}/>Faturado</span>
                    <span><span style={{display:"inline-block",width:10,height:10,background:"#fbbf24",borderRadius:2,marginRight:4}}/>Em Risco</span>
                  </div>
                </div>

                <div className="gg-dash-grid" style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12,marginBottom:16}}>
                  {/* Top Regras */}
                  <div style={{background:th.bg,border:`1px solid ${th.borderSub}`,borderRadius:8,padding:"16px 18px"}}>
                    <div style={{fontWeight:700,fontSize:14,color:th.text,marginBottom:12}}>Regras Mais Disparadas</div>
                    {convenioDetalhe.top_regras.length===0
                      ? <div style={{color:th.textFaint,fontSize:12}}>Nenhum risco detectado</div>
                      : convenioDetalhe.top_regras.map((r,i)=>(
                        <div key={i} style={{display:"flex",alignItems:"center",gap:8,marginBottom:8}}>
                          <span style={{fontSize:10,fontWeight:700,padding:"1px 6px",borderRadius:3,background:r.cor+"20",color:r.cor,border:`1px solid ${r.cor}44`,flexShrink:0}}>{r.nivel}</span>
                          <span style={{fontSize:12,color:th.textMid,flex:1,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{r.nome}</span>
                          <span style={{fontSize:12,fontWeight:700,color:th.text,flexShrink:0}}>{r.total}×</span>
                        </div>
                      ))
                    }
                  </div>

                  {/* Guias Recentes */}
                  <div style={{background:th.bg,border:`1px solid ${th.borderSub}`,borderRadius:8,padding:"16px 18px"}}>
                    <div style={{fontWeight:700,fontSize:14,color:th.text,marginBottom:12}}>Guias Recentes</div>
                    <div style={{maxHeight:220,overflowY:"auto"}}>
                      {convenioDetalhe.guias.length===0
                        ? <div style={{color:th.textFaint,fontSize:12}}>Nenhuma guia</div>
                        : convenioDetalhe.guias.map((g,i)=>(
                          <div key={i} style={{display:"flex",alignItems:"center",gap:8,marginBottom:8,fontSize:12}}>
                            <span style={{fontFamily:"'JetBrains Mono',monospace",fontSize:10,color:th.textFaint,flexShrink:0}}>{g.numero_guia}</span>
                            <span style={{flex:1,color:th.textMid,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{g.paciente_nome}</span>
                            <span style={{fontWeight:600,color:th.text,flexShrink:0}}>R$ {g.valor_total.toLocaleString("pt-BR",{minimumFractionDigits:2})}</span>
                          </div>
                        ))
                      }
                    </div>
                  </div>
                </div>
              </>)}
            </div>
          </div>
        </div>
      )}
</div>
  );
}
