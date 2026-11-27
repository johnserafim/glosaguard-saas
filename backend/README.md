# GlosaGuard API

Backend FastAPI para análise de risco de glosa hospitalar.  
Multi-tenant · Rules Engine · TISS/ANS · PDF ReportLab

---

## Stack

| Camada | Tecnologia |
|--------|-----------|
| API | Python 3.12 + FastAPI |
| ORM | SQLAlchemy 2.0 (async) |
| Banco | PostgreSQL (Supabase) |
| Auth | JWT (python-jose + passlib) |
| Parser TISS | lxml |
| PDF | ReportLab |
| Fila | Celery + Redis |
| Deploy | Railway |

---

## Rodando localmente

### Pré-requisitos
- Python 3.12+
- Docker + Docker Compose

### 1. Clonar e instalar
```bash
git clone <repo>
cd glosa-guard-api

python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configurar variáveis de ambiente
```bash
cp .env.example .env
# Edite o .env com suas chaves do Supabase
```

### 3. Subir com Docker Compose (inclui PostgreSQL + Redis locais)
```bash
docker-compose up --build
```

A API estará em: http://localhost:8000  
Documentação: http://localhost:8000/docs

### 4. Rodar sem Docker (apenas API)
```bash
# Precisa de PostgreSQL e Redis rodando
uvicorn app.main:app --reload --port 8000
```

### 5. Testes
```bash
pytest tests/ -v
```

---

## Deploy no Railway + Supabase

### Passo 1: Criar banco no Supabase

1. Acesse [supabase.com](https://supabase.com) → New Project
2. Anote a **Connection String** em Settings → Database  
   Troque `postgres://` por `postgresql+asyncpg://`
3. Anote a **URL** e as **API Keys** em Settings → API

### Passo 2: Criar projeto no Railway

1. Acesse [railway.app](https://railway.app) → New Project
2. **Deploy from GitHub repo** → conecte seu repositório
3. Railway detecta o `Dockerfile` automaticamente

### Passo 3: Adicionar variáveis de ambiente no Railway

No painel do Railway → seu serviço → Variables, adicione:

```
DATABASE_URL=postgresql+asyncpg://postgres.xxxx:senha@aws-0-sa-east-1.pooler.supabase.com:5432/postgres
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_KEY=eyJ...
SUPABASE_SERVICE_KEY=eyJ...
SECRET_KEY=<gere com: python -c "import secrets; print(secrets.token_hex(32))">
ENVIRONMENT=production
DEBUG=false
CORS_ORIGINS=["https://seu-frontend.vercel.app"]
```

### Passo 4: Adicionar Redis no Railway

1. No Railway → seu projeto → New Service → Redis
2. A variável `REDIS_URL` será injetada automaticamente  
   (Railway cria a variável `REDIS_URL` por padrão)

### Passo 5: Deploy

O Railway faz deploy automático a cada push na branch principal.  
A URL pública será algo como: `https://your-api.up.railway.app`

---

## Endpoints principais

```
POST   /auth/register          Criar tenant + admin
POST   /auth/login             Login → token JWT
GET    /auth/me                Usuário atual
POST   /auth/refresh           Renovar token

GET    /regras                 Listar regras
POST   /regras                 Criar regra
PUT    /regras/{id}            Editar regra
PATCH  /regras/{id}/toggle     Ativar/desativar
DELETE /regras/{id}            Remover

GET    /guias                  Listar guias
POST   /guias                  Criar guia manual
POST   /guias/upload-tiss      Upload XML TISS
GET    /guias/{id}             Detalhe da guia

POST   /analises/executar      Rodar rules engine
GET    /analises/{id}          Resultado da análise
GET    /analises/guia/{id}     Histórico por guia

GET    /relatorio/{analise_id} Download PDF individual
POST   /relatorio/lote         Download ZIP com vários PDFs
```

---

## Fluxo de uso via API

```bash
# 1. Registrar
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@hospital.com","nome":"Admin","password":"senha123","tenant_nome":"Hospital São Lucas"}'

# 2. Login → pegar token
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -d "username=admin@hospital.com&password=senha123" | jq -r .access_token)

# 3. Upload TISS
curl -X POST http://localhost:8000/guias/upload-tiss \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@lote_guias.xml"

# 4. Analisar (usar IDs retornados no passo 3)
curl -X POST http://localhost:8000/analises/executar \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"guia_ids":["uuid-1","uuid-2"]}'

# 5. Baixar PDF
curl -X GET http://localhost:8000/relatorio/<analise_id> \
  -H "Authorization: Bearer $TOKEN" \
  -o relatorio.pdf
```

---

## Conectando o frontend React

Substitua as funções client-side pelas chamadas à API:

```javascript
// api.js — cliente centralizado
const API = "https://your-api.up.railway.app";

export const api = {
  async login(email, password) {
    const form = new FormData();
    form.append("username", email);
    form.append("password", password);
    const r = await fetch(`${API}/auth/login`, { method: "POST", body: form });
    return r.json(); // { access_token, refresh_token }
  },

  async executarAnalise(guiaIds, token) {
    const r = await fetch(`${API}/analises/executar`, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ guia_ids: guiaIds }),
    });
    return r.json();
  },

  baixarPDF(analiseId, token) {
    // Abre o PDF direto no browser
    window.open(`${API}/relatorio/${analiseId}?token=${token}`);
  },

  async uploadTISS(file, token) {
    const form = new FormData();
    form.append("file", file);
    const r = await fetch(`${API}/guias/upload-tiss`, {
      method: "POST",
      headers: { "Authorization": `Bearer ${token}` },
      body: form,
    });
    return r.json();
  },
};
```

---

## Estrutura do projeto

```
glosa-guard-api/
├── app/
│   ├── main.py              # Entry point FastAPI
│   ├── config.py            # Settings (pydantic-settings)
│   ├── database.py          # Engine async SQLAlchemy
│   ├── models/              # ORM (Tenant, User, Convenio, Regra, Guia, Analise)
│   ├── routers/             # Endpoints (auth, regras, guias, analise, relatorio)
│   ├── services/
│   │   ├── rules_engine.py  # Engine de análise (port do frontend)
│   │   ├── tiss_parser.py   # Parser XML TISS (lxml)
│   │   └── pdf_service.py   # Geração PDF (ReportLab)
│   └── workers/
│       └── tasks.py         # Celery tasks async
├── migrations/              # Alembic
├── tests/
│   └── test_rules_engine.py # 15 testes unitários
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```
