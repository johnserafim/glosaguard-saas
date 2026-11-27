# Como conectar o Frontend v4 ao Backend

## Estrutura recomendada

```
glosa-guard-frontend/
├── src/
│   ├── api.js              ← arquivo criado (cliente API)
│   ├── App.jsx             ← glosa-guard-v4.jsx renomeado
│   └── main.jsx
├── .env
└── package.json
```

---

## Passo 1 — Criar o projeto React

```bash
npm create vite@latest glosa-guard-frontend -- --template react
cd glosa-guard-frontend
npm install
```

Copie o `glosa-guard-v4.jsx` para `src/App.jsx`  
Copie o `api.js` para `src/api.js`

---

## Passo 2 — Variável de ambiente

Crie `.env` na raiz:

```env
VITE_API_URL=http://localhost:8000
# Em produção:
# VITE_API_URL=https://your-api.up.railway.app
```

---

## Passo 3 — Modificações no App.jsx (glosa-guard-v4.jsx)

### 3.1 — Adicionar imports no topo

```jsx
// Adicione logo após o import do useState/useRef:
import { authAPI, regrasAPI, guiasAPI, analiseAPI, relatorioAPI } from './api.js';
```

---

### 3.2 — Adicionar tela de Login

Adicione este estado no início do `export default function App()`:

```jsx
const [user, setUser] = useState(null);
const [loginForm, setLoginForm] = useState({ email: "", password: "" });
const [loginLoading, setLoginLoading] = useState(false);
const [loginError, setLoginError] = useState(null);

// Verificar se já está logado ao carregar
useEffect(() => {
  if (auth.isLogged()) {
    authAPI.me()
      .then(u => setUser(u))
      .catch(() => auth.clear());
  }
}, []);
```

Adicione este bloco ANTES do `return` principal:

```jsx
// Tela de login
if (!user) {
  return (
    <div style={{minHeight:"100vh",background:"#070b12",display:"flex",alignItems:"center",justifyContent:"center",fontFamily:"'JetBrains Mono',monospace"}}>
      <div style={{width:380,padding:32,background:"rgba(9,13,21,0.97)",border:"1px solid #192231",borderRadius:10}}>
        <div style={{fontFamily:"'Sora',sans-serif",fontSize:20,fontWeight:800,color:"#f59e0b",marginBottom:4}}>GlosaGuard</div>
        <div style={{fontSize:11,color:"#3d5166",marginBottom:24}}>Faça login para continuar</div>
        {loginError && <div style={{padding:"8px 12px",background:"rgba(220,38,38,0.1)",border:"1px solid #dc262633",borderRadius:5,color:"#fca5a5",fontSize:12,marginBottom:14}}>{loginError}</div>}
        <div style={{marginBottom:12}}>
          <label className="label">E-mail</label>
          <input className="input" type="email" value={loginForm.email} onChange={e=>setLoginForm(p=>({...p,email:e.target.value}))} placeholder="seu@email.com"/>
        </div>
        <div style={{marginBottom:18}}>
          <label className="label">Senha</label>
          <input className="input" type="password" value={loginForm.password} onChange={e=>setLoginForm(p=>({...p,password:e.target.value}))}
            onKeyDown={e=>e.key==="Enter"&&handleLogin()}/>
        </div>
        <button className="btn btn-amber" style={{width:"100%"}} disabled={loginLoading} onClick={handleLogin}>
          {loginLoading ? "Entrando..." : "Entrar"}
        </button>
      </div>
    </div>
  );
}

async function handleLogin() {
  setLoginLoading(true); setLoginError(null);
  try {
    await authAPI.login(loginForm.email, loginForm.password);
    const u = await authAPI.me();
    setUser(u);
  } catch(e) {
    setLoginError(e.message);
  } finally {
    setLoginLoading(false);
  }
}
```

---

### 3.3 — Substituir MOCK_GUIAS por dados reais

**Remova** a constante `MOCK_GUIAS` (linhas com o array hardcoded).

**Adicione** estado e carregamento no `App()`:

```jsx
const [guias, setGuias] = useState([]);
const [guiasLoading, setGuiasLoading] = useState(false);

// Carregar guias ao abrir a aba
useEffect(() => {
  if (page === "guias") carregarGuias();
}, [page]);

const carregarGuias = async () => {
  setGuiasLoading(true);
  try {
    const data = await guiasAPI.listar({ limit: 100 });
    setGuias(data);
  } catch(e) {
    showToast("Erro ao carregar guias: " + e.message, "err");
  } finally {
    setGuiasLoading(false);
  }
};
```

No JSX da página de guias, troque `MOCK_GUIAS` por `guias`:

```jsx
// Antes:
MOCK_GUIAS.map(g => ...)
MOCK_GUIAS.filter(g => selectedGuias.includes(g.id))

// Depois:
guias.map(g => ...)
guias.filter(g => selectedGuias.includes(g.id))
```

---

### 3.4 — Substituir análise local por chamada à API

**Remova** as funções `analisarGuia`, `avaliarCondicao` e `analisarGuia` (o engine local).

**Substitua** a função `manualAnalisar`:

```jsx
const manualAnalisar = async () => {
  if (!selectedGuias.length) return;
  setManualAnalisando(true); setManualProgresso(0); setManualAnalises(null);

  // Simula progresso visual enquanto a API processa
  const interval = setInterval(() => {
    setManualProgresso(p => Math.min(p + 8, 90));
  }, 120);

  try {
    const resultado = await analiseAPI.executar(selectedGuias);
    clearInterval(interval);
    setManualProgresso(100);

    // Converter formato da API para o formato usado pela UI
    const res = {};
    resultado.analises.forEach(a => {
      res[a.guia_id] = {
        guia: guias.find(g => g.id === a.guia_id) || { id: a.guia_id },
        riscos: a.riscos,
        score: a.score,
        nivel: a.nivel,
        analise_id: a.id,   // ← guardar para o PDF
      };
    });
    setManualAnalises(res);
    setPage("analise");
  } catch(e) {
    showToast("Erro na análise: " + e.message, "err");
  } finally {
    clearInterval(interval);
    setManualAnalisando(false);
  }
};
```

---

### 3.5 — Substituir upload TISS local por chamada à API

**Substitua** a função `handleFileDrop`:

```jsx
const handleFileDrop = useCallback(async (e) => {
  e.preventDefault();
  const file = e.dataTransfer?.files?.[0] || e.target?.files?.[0];
  if (!file) return;

  setTissState(p => ({...p, step:"analyzing", progresso:0, fileName:file.name}));

  try {
    // 1. Upload e parse no backend
    const uploadResult = await guiasAPI.uploadTISS(file);
    showToast(`${uploadResult.guias_salvas} guia(s) importadas`, "ok");

    // 2. Executar análise automática nas guias importadas
    if (uploadResult.guia_ids.length > 0) {
      const analise = await analiseAPI.executar(uploadResult.guia_ids);

      const res = {};
      analise.analises.forEach(a => {
        res[a.guia_id] = {
          guia: { id: a.guia_id, origem: "tiss" },
          riscos: a.riscos,
          score: a.score,
          nivel: a.nivel,
          analise_id: a.id,
        };
      });

      setTissState(p => ({
        ...p,
        step:"done",
        analises: res,
        progresso: 100,
        parseResult: {
          guias: uploadResult.guia_ids.map(id => ({id})),
          loteInfo: uploadResult.lote_info,
          logs: uploadResult.logs,
        },
        selectedIds: uploadResult.guia_ids,
      }));
    }
  } catch(e) {
    showToast("Erro no upload: " + e.message, "err");
    setTissState(p => ({...p, step:"idle"}));
  }
}, []);
```

---

### 3.6 — Substituir geração de PDF local por download da API

**Substitua** a função `exportarPDF`:

```jsx
const exportarPDF = async (guia, analise) => {
  // analise.analise_id é o ID retornado pelo backend
  const analiseId = analise.analise_id;
  if (!analiseId) {
    showToast("Execute a análise primeiro para gerar o PDF", "err");
    return;
  }
  setPdfLoading(p => ({...p, [guia.id]: true}));
  try {
    const nome = `GlosaGuard_${guia.numero_guia || guia.id}_${(guia.paciente_nome||"").replace(/\s+/g,"_")}.pdf`;
    await relatorioAPI.downloadPDF(analiseId, nome);
    showToast("PDF baixado com sucesso", "ok");
  } catch(e) {
    showToast("Erro ao gerar PDF: " + e.message, "err");
  } finally {
    setPdfLoading(p => ({...p, [guia.id]: false}));
  }
};

const exportarLotePDF = async (analises) => {
  const analiseIds = Object.values(analises)
    .map(a => a.analise_id)
    .filter(Boolean);

  if (!analiseIds.length) {
    showToast("Nenhuma análise disponível para exportar", "err");
    return;
  }
  showToast(`Gerando ${analiseIds.length} PDF(s)...`, "ok");
  try {
    await relatorioAPI.downloadLote(analiseIds, "GlosaGuard_Lote.zip");
    showToast("ZIP baixado com sucesso", "ok");
  } catch(e) {
    showToast("Erro ao gerar lote: " + e.message, "err");
  }
};
```

---

### 3.7 — Substituir banco de regras local por API

**Substitua** a inicialização do `rulesDB` e adicione carregamento:

```jsx
// Remova: const [rulesDB, setRulesDB] = useState(INITIAL_RULES_DB);
// Adicione:
const [rulesDB, setRulesDB] = useState({});
const [convenios, setConvenios] = useState([]);

useEffect(() => {
  carregarRegras();
}, []);

const carregarRegras = async () => {
  try {
    const [regs, convs] = await Promise.all([
      regrasAPI.listar(),
      conveniosAPI.listar(),
    ]);
    setConvenios(convs);

    // Converter formato API → formato UI (agrupado por convênio)
    const db = { global: { id:"global", nome:"Regras Globais", cor:"#94a3b8", regras:[] } };
    convs.forEach(c => { db[c.id] = { id:c.id, nome:c.nome, cor:c.cor, regras:[] }; });
    regs.forEach(r => {
      const key = r.convenio_id || "global";
      if (db[key]) db[key].regras.push(r);
    });
    setRulesDB(db);
  } catch(e) {
    showToast("Erro ao carregar regras: " + e.message, "err");
  }
};
```

**Substitua** as funções CRUD de regras:

```jsx
const saveRegra = async () => {
  if (!formRegra.id || !formRegra.nome) { showToast("ID e nome obrigatórios","err"); return; }
  try {
    const payload = {
      ...formRegra,
      convenio_id: modal.convenioId === "global" ? null : modal.convenioId,
    };
    if (modal.mode === "new") await regrasAPI.criar(payload);
    else await regrasAPI.atualizar(formRegra.id, payload);
    await carregarRegras();
    setModal(null); setFormRegra(null);
    showToast(modal.mode === "new" ? "Regra criada" : "Regra atualizada", "ok");
  } catch(e) {
    showToast("Erro: " + e.message, "err");
  }
};

const deleteRegra = async (cid, rid) => {
  try {
    await regrasAPI.deletar(rid);
    await carregarRegras();
    showToast("Regra removida", "ok");
  } catch(e) {
    showToast("Erro: " + e.message, "err");
  }
};

const toggleRegra = async (cid, rid) => {
  try {
    await regrasAPI.toggle(rid);
    await carregarRegras();
  } catch(e) {
    showToast("Erro: " + e.message, "err");
  }
};
```

---

## Passo 4 — Adicionar botão de logout no header

No JSX do header, substitua o indicador "Online" por:

```jsx
<div style={{display:"flex",alignItems:"center",gap:8}}>
  <span style={{fontSize:11,color:"#3d5166"}}>{user?.nome}</span>
  <button className="btn btn-ghost btn-sm" onClick={()=>authAPI.logout()}>Sair</button>
</div>
```

---

## Passo 5 — Rodar

```bash
# Terminal 1 — Backend
cd glosa-guard-api
uvicorn app.main:app --reload

# Terminal 2 — Frontend
cd glosa-guard-frontend
npm run dev
# → http://localhost:5173
```

---

## Rotas de API usadas pelo frontend

| Ação no frontend | Endpoint |
|---|---|
| Login | `POST /auth/login` |
| Carregar guias | `GET /guias` |
| Upload XML TISS | `POST /guias/upload-tiss` |
| Analisar guias | `POST /analises/executar` |
| Download PDF | `GET /relatorio/{analise_id}` |
| Download ZIP lote | `POST /relatorio/lote` |
| Listar regras | `GET /regras` |
| Criar/editar regra | `POST /regras` · `PUT /regras/{id}` |
| Toggle regra | `PATCH /regras/{id}/toggle` |
| Deletar regra | `DELETE /regras/{id}` |
