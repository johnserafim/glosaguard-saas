"""
app/services/email_service.py
Envio de e-mails via Resend API.
"""
import httpx
from app.config import settings


RESEND_URL = "https://api.resend.com/emails"


async def _send(to: str, subject: str, html: str) -> bool:
    """Envia e-mail via Resend. Retorna True se OK."""
    if not settings.RESEND_API_KEY:
        print(f"[EMAIL] RESEND_API_KEY não configurada. Para: {to} | Assunto: {subject}")
        return False

    async with httpx.AsyncClient() as client:
        res = await client.post(
            RESEND_URL,
            headers={
                "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.FROM_EMAIL,
                "to": [to],
                "subject": subject,
                "html": html,
            },
            timeout=10,
        )
        if res.status_code not in (200, 201):
            print(f"[EMAIL] Erro ao enviar: {res.status_code} {res.text}")
            return False
        return True


def _base_template(content: str) -> str:
    return f"""
    <div style="font-family:Arial,sans-serif;max-width:560px;margin:0 auto;background:#fff;border-radius:10px;overflow:hidden;border:1px solid #e2e8f0;">
      <div style="background:#1E293B;padding:28px 32px;">
        <div style="font-size:22px;font-weight:800;color:#F59E0B;margin-bottom:2px;">GlosaGuard</div>
        <div style="font-size:11px;color:#64748B;letter-spacing:0.15em;text-transform:uppercase;">Análise de Risco de Glosa</div>
      </div>
      <div style="height:4px;background:#F59E0B;"></div>
      <div style="padding:32px;">
        {content}
      </div>
      <div style="padding:16px 32px;background:#F8FAFC;border-top:1px solid #E2E8F0;font-size:11px;color:#94A3B8;text-align:center;">
        GlosaGuard · <a href="{settings.FRONTEND_URL}" style="color:#F59E0B;text-decoration:none;">{settings.FRONTEND_URL}</a>
      </div>
    </div>
    """


async def enviar_confirmacao_cadastro(email: str, nome: str, token: str) -> bool:
    link = f"{settings.FRONTEND_URL}/confirmar?token={token}"
    html = _base_template(f"""
        <p style="font-size:18px;font-weight:700;color:#1E293B;margin-bottom:8px;">Bem-vindo(a), {nome}!</p>
        <p style="color:#64748B;font-size:14px;line-height:1.7;margin-bottom:24px;">
            Sua conta no GlosaGuard foi criada com sucesso.<br>
            Clique no botão abaixo para confirmar seu e-mail e ativar o acesso.
        </p>
        <a href="{link}" style="display:inline-block;background:#F59E0B;color:#1E293B;font-weight:700;font-size:14px;padding:14px 28px;border-radius:6px;text-decoration:none;">
            ✓ Confirmar E-mail
        </a>
        <p style="color:#94A3B8;font-size:12px;margin-top:24px;">
            Link válido por 24 horas. Se não criou esta conta, ignore este e-mail.
        </p>
    """)
    return await _send(email, "Confirme seu e-mail — GlosaGuard", html)


async def enviar_reset_senha(email: str, nome: str, token: str) -> bool:
    link = f"{settings.FRONTEND_URL}/nova-senha?token={token}"
    html = _base_template(f"""
        <p style="font-size:18px;font-weight:700;color:#1E293B;margin-bottom:8px;">Redefinição de senha</p>
        <p style="color:#64748B;font-size:14px;line-height:1.7;margin-bottom:24px;">
            Olá, {nome}. Recebemos uma solicitação para redefinir a senha da sua conta.
        </p>
        <a href="{link}" style="display:inline-block;background:#1E293B;color:#F59E0B;font-weight:700;font-size:14px;padding:14px 28px;border-radius:6px;text-decoration:none;">
            Redefinir Senha
        </a>
        <p style="color:#94A3B8;font-size:12px;margin-top:24px;">
            Link válido por 1 hora. Se não solicitou, ignore este e-mail.
        </p>
    """)
    return await _send(email, "Redefinição de senha — GlosaGuard", html)
