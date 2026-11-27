// ─── GlosaGuard API Client ────────────────────────────────────────────────────
// Configure a URL base conforme o ambiente
const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

// ── Token storage ─────────────────────────────────────────────────────────────
export const auth = {
  getToken: () => localStorage.getItem("gg_token"),
  setToken: (t) => localStorage.setItem("gg_token", t),
  getRefresh: () => localStorage.getItem("gg_refresh"),
  setRefresh: (t) => localStorage.setItem("gg_refresh", t),
  clear: () => { localStorage.removeItem("gg_token"); localStorage.removeItem("gg_refresh"); },
  isLogged: () => !!localStorage.getItem("gg_token"),
};

// ── Fetch com auth automático + refresh ───────────────────────────────────────
async function apiFetch(path, options = {}) {
  const token = auth.getToken();
  const headers = {
    ...(options.headers || {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  // Não setar Content-Type para FormData (fetch faz automaticamente)
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  let res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  // Token expirado → tenta refresh automático (sem recarregar página)
  if (res.status === 401) {
    const refreshToken = auth.getRefresh();
    if (refreshToken) {
      try {
        const rRes = await fetch(`${API_BASE}/auth/refresh?refresh_token=${refreshToken}`, {
          method: "POST",
        });
        if (rRes.ok) {
          const data = await rRes.json();
          auth.setToken(data.access_token);
          auth.setRefresh(data.refresh_token);
          headers["Authorization"] = `Bearer ${data.access_token}`;
          res = await fetch(`${API_BASE}${path}`, { ...options, headers });
        } else {
          // Refresh inválido — limpa tokens e deixa o React mostrar tela de login
          auth.clear();
          throw new Error("Sessão expirada. Faça login novamente.");
        }
      } catch(refreshErr) {
        auth.clear();
        throw refreshErr;
      }
    } else {
      // Sem refresh token — limpa e deixa o React tratar
      auth.clear();
    }
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    // detail pode ser string OU objeto {msg, logs} — serializar sempre como string
    const detail = err.detail;
    let msg;
    if (!detail) {
      msg = `Erro ${res.status}`;
    } else if (typeof detail === "string") {
      msg = detail;
    } else if (typeof detail === "object" && detail.msg) {
      msg = detail.msg;
    } else {
      msg = JSON.stringify(detail);
    }
    throw new Error(msg);
  }

  // Respostas PDF/ZIP/XLSX: retornar blob
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/pdf") || ct.includes("application/zip") || ct.includes("spreadsheetml")) {
    return res.blob();
  }

  // 204 No Content — sem body para parsear (ex: DELETE)
  if (res.status === 204) return null;

  return res.json();
}

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authAPI = {
  async register({ email, nome, password, tenant_nome, tenant_cnpj }) {
    return apiFetch("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, nome, password, tenant_nome, tenant_cnpj }),
    });
  },

  async login(email, password) {
    const form = new FormData();
    form.append("username", email);
    form.append("password", password);
    const data = await apiFetch("/auth/login", { method: "POST", body: form });
    auth.setToken(data.access_token);
    auth.setRefresh(data.refresh_token);
    return data;
  },

  async me() {
    return apiFetch("/auth/me");
  },

  logout() {
    auth.clear();
    window.location.href = "/";
  },
};

// ── Convênios ─────────────────────────────────────────────────────────────────
export const conveniosAPI = {
  async listar() {
    return apiFetch("/convenios");
  },
};

// ── Regras ────────────────────────────────────────────────────────────────────
export const regrasAPI = {
  async listar(convenioId = null, apenasAtivas = false) {
    const params = new URLSearchParams();
    if (convenioId) params.set("convenio_id", convenioId);
    if (apenasAtivas) params.set("apenas_ativas", "true");
    return apiFetch(`/regras?${params}`);
  },

  async criar(regra) {
    return apiFetch("/regras", { method: "POST", body: JSON.stringify(regra) });
  },

  async atualizar(id, regra) {
    return apiFetch(`/regras/${id}`, { method: "PUT", body: JSON.stringify(regra) });
  },

  async toggle(id) {
    return apiFetch(`/regras/${id}/toggle`, { method: "PATCH" });
  },

  async deletar(id) {
    return apiFetch(`/regras/${id}`, { method: "DELETE" });
  },
};

// ── Guias ─────────────────────────────────────────────────────────────────────
export const guiasAPI = {
  async listar({ convenioId, origem, numeroLote, page = 1, page_size = 25, status } = {}) {
    const params = new URLSearchParams({ page, page_size });
    if (convenioId) params.set("convenio_id", convenioId);
    if (origem)     params.set("origem", origem);
    if (numeroLote) params.set("numero_lote", numeroLote);
    if (status)     params.set("status", status);
    return apiFetch(`/guias?${params}`);
  },

  async atualizarStatus(id, status) {
    return apiFetch(`/guias/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },

  async obter(id) {
    return apiFetch(`/guias/${id}`);
  },

  async criar(guia) {
    return apiFetch("/guias", { method: "POST", body: JSON.stringify(guia) });
  },

  async uploadTISS(file, convenioId = null) {
    const form = new FormData();
    form.append("file", file);
    if (convenioId) form.append("convenio_id", convenioId);
    return apiFetch("/guias/upload-tiss", { method: "POST", body: form });
  },

  async deletar(id) {
    return apiFetch(`/guias/${id}`, { method: "DELETE" });
  },
};

// ── Análise ───────────────────────────────────────────────────────────────────
export const analiseAPI = {
  async executar(guiaIds) {
    return apiFetch("/analises/executar", {
      method: "POST",
      body: JSON.stringify({ guia_ids: guiaIds }),
    });
  },

  async obter(analiseId) {
    return apiFetch(`/analises/${analiseId}`);
  },

  async historico(guiaId) {
    return apiFetch(`/analises/guia/${guiaId}`);
  },

  async recentes() {
    return apiFetch("/analises/recentes");
  },
};

// ── Anotações ─────────────────────────────────────────────────────────────────
export const anotacoesAPI = {
  async todas() {
    return apiFetch("/anotacoes/todas");
  },

  async listar(guiaId) {
    return apiFetch(`/anotacoes/guia/${guiaId}`);
  },

  async criar({ guia_id, tipo, texto }) {
    return apiFetch("/anotacoes", {
      method: "POST",
      body: JSON.stringify({ guia_id, tipo, texto }),
    });
  },

  async atualizar(id, { tipo, texto }) {
    return apiFetch(`/anotacoes/${id}`, {
      method: "PUT",
      body: JSON.stringify({ tipo, texto }),
    });
  },

  async deletar(id) {
    return apiFetch(`/anotacoes/${id}`, { method: "DELETE" });
  },
};

// ── Relatório PDF ─────────────────────────────────────────────────────────────
export const relatorioAPI = {
  // Download PDF individual — abre ou salva o arquivo
  async downloadPDF(analiseId, nomeArquivo = "relatorio.pdf") {
    const blob = await apiFetch(`/relatorio/${analiseId}`);
    _downloadBlob(blob, nomeArquivo, "application/pdf");
  },

  // Download ZIP com múltiplos PDFs
  async downloadLote(analiseIds, nomeArquivo = "relatorios.zip") {
    const blob = await apiFetch("/relatorio/lote", {
      method: "POST",
      body: JSON.stringify({ analise_ids: analiseIds }),
    });
    _downloadBlob(blob, nomeArquivo, "application/zip");
  },

  // Download Excel completo (todas as guias do tenant)
  async downloadExcel(nomeArquivo = "GlosaGuard.xlsx") {
    const blob = await apiFetch("/relatorio/excel");
    _downloadBlob(blob, nomeArquivo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
  },
};

// ── Helper: download de blob ──────────────────────────────────────────────────
function _downloadBlob(blob, filename, type) {
  const url = URL.createObjectURL(new Blob([blob], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
