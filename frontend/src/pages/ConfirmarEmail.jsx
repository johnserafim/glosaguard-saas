// src/pages/ConfirmarEmail.jsx
// Renderizado diretamente pelo App.jsx quando window.location.pathname === "/confirmar"
// Não depende de React Router.

import { useEffect, useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

export default function ConfirmarEmail() {
  const [status, setStatus] = useState("carregando"); // carregando | ok | erro | expirado

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token  = params.get("token");

    if (!token) {
      setStatus("erro");
      return;
    }

    fetch(`${API_BASE}/auth/confirm-email`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ token }),
    })
      .then(async (r) => {
        if (r.ok)                   setStatus("ok");
        else if (r.status === 400)  setStatus("expirado");
        else                        setStatus("erro");
      })
      .catch(() => setStatus("erro"));
  }, []);

  const irParaLogin = () => {
    window.location.href = "/";
  };

  // ── Conteúdo por status ──────────────────────────────────────────────────────
  const conteudo = {
    carregando: {
      icone: "⏳", bg: "#EFF6FF", fg: "#2563EB",
      titulo: "Confirmando seu e-mail…",
      sub:    "Aguarde um instante.",
      btn:    null,
    },
    ok: {
      icone: "✓", bg: "#D1FAE5", fg: "#059669",
      titulo: "E-mail confirmado!",
      sub:    "Sua conta está ativa. Faça login para começar a usar o GlosaGuard.",
      btn:    "→ Fazer login",
    },
    expirado: {
      icone: "⏱", bg: "#FEF3C7", fg: "#D97706",
      titulo: "Link expirado",
      sub:    "Este link de confirmação já expirou (válido por 24h). Cadastre-se novamente para receber um novo link.",
      btn:    "← Voltar ao início",
    },
    erro: {
      icone: "✕", bg: "#FEE2E2", fg: "#DC2626",
      titulo: "Link inválido",
      sub:    "Este link de confirmação não é válido ou já foi utilizado.",
      btn:    "← Voltar ao início",
    },
  }[status] ?? {};

  return (
    <div style={s.page}>
      {/* Fundo gradiente igual ao login */}
      <div style={s.grid} />

      {/* Card */}
      <div style={s.card}>
        {/* Header */}
        <div style={s.header}>
          <div style={s.logo}>GlosaGuard</div>
          <div style={s.logoSub}>Análise de Risco de Glosa</div>
        </div>
        <div style={s.stripe} />

        {/* Body */}
        <div style={s.body}>
          <div style={{ ...s.icone, background: conteudo.bg, color: conteudo.fg }}>
            {conteudo.icone}
          </div>
          <h2 style={s.titulo}>{conteudo.titulo}</h2>
          <p style={s.sub}>{conteudo.sub}</p>

          {conteudo.btn && (
            <button style={s.btn} onClick={irParaLogin}>
              {conteudo.btn}
            </button>
          )}
        </div>

        {/* Footer */}
        <div style={s.footer}>
          GlosaGuard · Análise inteligente de glosas
        </div>
      </div>
    </div>
  );
}

const s = {
  page: {
    minHeight:       "100vh",
    background:      "#070b12",
    display:         "flex",
    alignItems:      "center",
    justifyContent:  "center",
    fontFamily:      "'Inter', sans-serif",
    position:        "relative",
    overflow:        "hidden",
  },
  grid: {
    position:       "fixed",
    inset:          0,
    backgroundImage:`radial-gradient(circle at 20% 50%, rgba(245,158,11,0.06) 0%, transparent 50%),
                     radial-gradient(circle at 80% 20%, rgba(245,158,11,0.04) 0%, transparent 40%)`,
    pointerEvents:  "none",
  },
  card: {
    width:          420,
    background:     "rgba(9,13,21,0.97)",
    border:         "1px solid #192231",
    borderRadius:   14,
    boxShadow:      "0 32px 100px rgba(0,0,0,0.55)",
    overflow:       "hidden",
    position:       "relative",
    zIndex:         1,
  },
  header: {
    background: "#1E293B",
    padding:    "28px 32px 20px",
  },
  logo: {
    fontSize:   22,
    fontWeight: 800,
    color:      "#F59E0B",
    marginBottom: 2,
  },
  logoSub: {
    fontSize:       11,
    color:          "#64748B",
    letterSpacing:  "0.15em",
    textTransform:  "uppercase",
  },
  stripe: {
    height:     4,
    background: "#F59E0B",
  },
  body: {
    padding:    "36px 32px 28px",
    textAlign:  "center",
  },
  icone: {
    width:         60,
    height:        60,
    borderRadius:  "50%",
    fontSize:      26,
    fontWeight:    800,
    display:       "flex",
    alignItems:    "center",
    justifyContent:"center",
    margin:        "0 auto 20px",
    transition:    "all .3s",
  },
  titulo: {
    fontSize:   20,
    fontWeight: 700,
    color:      "#F1F5F9",
    margin:     "0 0 10px",
  },
  sub: {
    color:      "#64748B",
    fontSize:   14,
    lineHeight: 1.7,
    margin:     "0 0 28px",
  },
  btn: {
    background:   "#F59E0B",
    color:        "#1E293B",
    fontWeight:   700,
    border:       "none",
    borderRadius: 7,
    padding:      "12px 32px",
    cursor:       "pointer",
    fontSize:     13,
    letterSpacing:"0.03em",
    width:        "100%",
  },
  footer: {
    padding:     "14px 32px",
    background:  "#0D1117",
    borderTop:   "1px solid #192231",
    fontSize:    11,
    color:       "#334155",
    textAlign:   "center",
  },
};
