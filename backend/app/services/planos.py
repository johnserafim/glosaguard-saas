# app/services/planos.py
# Definição dos planos e helpers de controle de limite mensal.

from datetime import datetime

# ── Definição dos planos ───────────────────────────────────────────────────────
PLANOS: dict[str, dict] = {
    "free": {
        "nome":        "Free",
        "limite":      30,      # guias únicas analisadas/mês
        "dias_trial":  30,      # conta expira após 30 dias
        "preco":       0,
    },
    "basic": {
        "nome":        "Basic",
        "limite":      300,
        "dias_trial":  None,
        "preco":       197,
    },
    "pro": {
        "nome":        "Pro",
        "limite":      1000,
        "dias_trial":  None,
        "preco":       497,
    },
    "enterprise": {
        "nome":        "Enterprise",
        "limite":      -1,      # -1 = ilimitado
        "dias_trial":  None,
        "preco":       1997,
    },
}

# Plano padrão para tenants sem plano cadastrado
PLANO_DEFAULT = "free"


def checar_trial_expirado(tenant) -> bool:
    """
    Retorna True se a conta free expirou (mais de 30 dias desde a criação).
    Contas pagas nunca expiram por este critério.
    """
    plano = get_plano(tenant.plano or PLANO_DEFAULT)
    dias_trial = plano.get("dias_trial")
    if not dias_trial:
        return False  # plano pago, não expira
    from datetime import timezone
    criado = tenant.criado_em
    if criado.tzinfo is None:
        criado = criado.replace(tzinfo=timezone.utc)
    dias_decorridos = (datetime.now(timezone.utc) - criado).days
    return dias_decorridos >= dias_trial


def get_plano(slug: str) -> dict:
    """Retorna os dados do plano. Usa free como fallback."""
    return PLANOS.get(slug, PLANOS[PLANO_DEFAULT])


def mes_atual() -> str:
    """Retorna o mês atual no formato YYYY-MM."""
    return datetime.utcnow().strftime("%Y-%m")


def deve_resetar(mes_referencia: str | None) -> bool:
    """Retorna True se o mês de referência mudou (precisa resetar contador)."""
    return mes_referencia != mes_atual()


def checar_limite(tenant, novas_guias: int) -> dict:
    """
    Verifica se o tenant pode analisar `novas_guias` guias novas neste mês.
    Para contas free, verifica também expiração de 30 dias.

    Retorna:
        {
            "permitido": bool,
            "plano": str,
            "limite": int,
            "usadas": int,
            "restantes": int,
            "novas": int,
            "detalhe": str,
        }
    """
    plano = get_plano(tenant.plano or PLANO_DEFAULT)
    limite = plano["limite"]
    usadas = tenant.guias_analisadas_mes or 0

    # Verificar expiração do trial (30 dias)
    if checar_trial_expirado(tenant):
        return {
            "permitido":  False,
            "plano":      tenant.plano,
            "limite":     limite,
            "usadas":     usadas,
            "restantes":  0,
            "novas":      novas_guias,
            "detalhe": (
                "Seu período de avaliação gratuita de 30 dias expirou. "
                "Faça upgrade para continuar usando o GlosaGuard."
            ),
        }

    # Ilimitado
    if limite == -1:
        return {
            "permitido":  True,
            "plano":      tenant.plano,
            "limite":     -1,
            "usadas":     usadas,
            "restantes":  -1,
            "novas":      novas_guias,
            "detalhe":    "",
        }

    restantes = max(0, limite - usadas)

    if novas_guias > restantes:
        return {
            "permitido":  False,
            "plano":      tenant.plano,
            "limite":     limite,
            "usadas":     usadas,
            "restantes":  restantes,
            "novas":      novas_guias,
            "detalhe": (
                f"Limite do plano {plano['nome']} atingido. "
                f"Você usou {usadas}/{limite} análises este mês. "
                f"Restam {restantes} guia(s). "
                f"Faça upgrade para continuar."
            ),
        }

    return {
        "permitido":  True,
        "plano":      tenant.plano,
        "limite":     limite,
        "usadas":     usadas,
        "restantes":  restantes,
        "novas":      novas_guias,
        "detalhe":    "",
    }


def info_plano(tenant) -> dict:
    """Retorna informações completas do plano para exibir no frontend."""
    plano = get_plano(tenant.plano or PLANO_DEFAULT)
    usadas = tenant.guias_analisadas_mes or 0
    limite = plano["limite"]
    dias_trial = plano.get("dias_trial")

    # Calcular dias restantes do trial
    dias_restantes_trial = None
    trial_expirado = False
    if dias_trial:
        from datetime import timezone
        criado = tenant.criado_em
        if criado.tzinfo is None:
            criado = criado.replace(tzinfo=timezone.utc)
        dias_decorridos = (datetime.now(timezone.utc) - criado).days
        dias_restantes_trial = max(0, dias_trial - dias_decorridos)
        trial_expirado = dias_decorridos >= dias_trial

    return {
        "slug":                tenant.plano or PLANO_DEFAULT,
        "nome":                plano["nome"],
        "limite":              limite,
        "usadas":              usadas,
        "restantes":           -1 if limite == -1 else max(0, limite - usadas),
        "preco":               plano["preco"],
        "percentual":          0 if limite == -1 else round((usadas / limite) * 100) if limite > 0 else 0,
        "mes":                 mes_atual(),
        "dias_restantes_trial": dias_restantes_trial,
        "trial_expirado":      trial_expirado,
    }
