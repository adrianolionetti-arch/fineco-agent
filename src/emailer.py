"""
Invia email di briefing con layout HTML che evidenzia
i segnali operativi con livelli di convinzione (GREEN/YELLOW/NONE).
Usa SMTP Gmail (gratis, richiede App Password).
"""
import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "")

SIGNAL_STYLES = {
    "GREEN": {
        "emoji": "🟢",
        "label": "SEGNALE FORTE",
        "bg": "#e8f5e9",
        "border": "#2e7d32",
        "subject_prefix": "🟢 SEGNALE - ",
    },
    "YELLOW": {
        "emoji": "🟡",
        "label": "SPUNTO DA VALUTARE",
        "bg": "#fff8e1",
        "border": "#f9a825",
        "subject_prefix": "🟡 Spunto - ",
    },
    "NONE": {
        "emoji": "⚪",
        "label": "Nessun segnale",
        "bg": "#f5f7fa",
        "border": "#90a4ae",
        "subject_prefix": "📊 ",
    },
}


def _render_signal_box(b: dict) -> str:
    """Box HTML del segnale, in cima all'email."""
    level = b.get("signal_level", "NONE")
    style = SIGNAL_STYLES.get(level, SIGNAL_STYLES["NONE"])

    if level == "NONE":
        return f"""
        <div style="background:{style['bg']};padding:14px 18px;border-radius:8px;
                    margin:16px 0;border-left:4px solid {style['border']};">
            <div style="font-size:13px;color:#555;">
                {style['emoji']} {style['label']}: giornata tranquilla, nessuna azione suggerita.
            </div>
        </div>
        """

    asset = b.get("signal_asset") or ""
    action = b.get("signal_action") or ""
    reasoning = b.get("signal_reasoning") or ""
    counter = b.get("signal_counter") or ""
    amount = b.get("signal_suggested_amount_eur")
    what_to_do = b.get("signal_what_to_do") or ""
    what_to_watch = b.get("signal_what_to_watch") or ""
    importance = b.get("signal_importance")

    # Pallini di priorità 1-5
    importance_html = ""
    if importance:
        dots = ""
        for i in range(1, 6):
            color = style["border"] if i <= int(importance) else "#ccc"
            dots += f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{color};margin-right:3px;"></span>'
        importance_html = (
            f'<div style="margin-top:8px;font-size:11px;color:#666;">'
            f'<span style="margin-right:8px;text-transform:uppercase;letter-spacing:0.1em;">Priorità</span>'
            f'{dots}'
            f'<span style="margin-left:8px;">{importance}/5</span>'
            f'</div>'
        )

    amount_line = ""
    if amount:
        amount_line = f'<p style="margin:8px 0;"><strong>Importo suggerito:</strong> €{amount}</p>'

    # Action plan: due colonne in tabella per max compatibilità email
    action_plan_html = ""
    if what_to_do or what_to_watch:
        action_plan_html = f"""
        <table cellpadding="0" cellspacing="0" border="0" width="100%"
               style="margin-top:14px;padding-top:12px;border-top:1px solid rgba(0,0,0,0.1);">
            <tr>
                <td valign="top" style="width:50%;padding-right:12px;font-size:13px;line-height:1.55;">
                    <div style="font-size:10px;text-transform:uppercase;letter-spacing:0.1em;
                                color:{style['border']};font-weight:600;margin-bottom:6px;">
                        Cosa fare in pratica
                    </div>
                    {what_to_do}
                </td>
                <td valign="top" style="width:50%;padding-left:12px;font-size:13px;line-height:1.55;
                                        border-left:1px solid rgba(0,0,0,0.08);">
                    <div style="font-size:10px;text-transform:uppercase;letter-spacing:0.1em;
                                color:{style['border']};font-weight:600;margin-bottom:6px;">
                        Cosa monitorare
                    </div>
                    {what_to_watch}
                </td>
            </tr>
        </table>
        """

    return f"""
    <div style="background:{style['bg']};padding:18px;border-radius:8px;
                margin:16px 0;border-left:5px solid {style['border']};">
        <div style="font-size:13px;font-weight:bold;color:{style['border']};
                    text-transform:uppercase;letter-spacing:0.5px;">
            {style['emoji']} {style['label']}
        </div>
        <div style="font-size:18px;font-weight:bold;margin-top:8px;color:#1a1a2e;">
            {asset}: {action}
        </div>
        {importance_html}
        <div style="margin-top:12px;font-size:14px;line-height:1.5;">
            <p style="margin:8px 0;"><strong>Perché:</strong> {reasoning}</p>
            <p style="margin:8px 0;color:#b71c1c;"><strong>Attenzione:</strong> {counter}</p>
            {amount_line}
        </div>
        {action_plan_html}
    </div>
    """


def _render_paper_teaser(b: dict) -> str:
    """
    Riga sul portafoglio parallelo. Mostra SOLO il conteggio: il contenuto delle
    decisioni resta cifrato fino al verdetto mensile, altrimenti l'esperimento
    perde senso.
    """
    paper = b.get("_paper") or {}
    if paper.get("skipped") or not paper.get("azione_registrata"):
        return ""
    ops = paper.get("operazioni_questo_mese", 0)
    quante = ("nessuna operazione finora" if ops == 0 else
              f"{ops} operazione{'i' if ops > 1 else ''} finora")
    return f"""
    <div style="background:#f5f7fa;padding:12px 16px;border-radius:8px;margin:16px 0;
                border-left:4px solid #5a3d8a;">
        <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.1em;
                    color:#5a3d8a;font-weight:600;margin-bottom:4px;">
            Portafoglio parallelo
        </div>
        <div style="font-size:13px;color:#444;line-height:1.5;">
            Decisione di oggi registrata e sigillata: questo mese {quante}.
            Il contenuto resta coperto fino al verdetto del 1&deg; del mese,
            cos&igrave; non ti influenza mentre decidi tu.
        </div>
    </div>
    """


def _render_dashboard_cta() -> str:
    """Pulsante CTA verso la dashboard. Vuoto se DASHBOARD_URL non e' configurata."""
    if not DASHBOARD_URL:
        return ""
    return f"""
    <div style="text-align:center;margin:24px 0;">
        <a href="{DASHBOARD_URL}" target="_blank"
           style="display:inline-block;background:#1a1a2e;color:#d4a574;
                  text-decoration:none;padding:14px 32px;border-radius:4px;
                  font-size:13px;font-weight:600;letter-spacing:0.08em;
                  text-transform:uppercase;
                  font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',monospace;">
            Apri dashboard completa →
        </a>
    </div>
    """


def _render_micro_tip(b: dict) -> str:
    """Banda micro-tip giornaliero — sempre presente.
    Snack formativo breve che affianca la pillola settimanale del lunedì."""
    tip = b.get("micro_tip")
    if not tip:
        return ""

    termine = tip.get("termine", "")
    definizione = tip.get("definizione", "")
    categoria = (tip.get("categoria") or "").replace("_", " ")

    return f"""
    <div style="background:#f7f5fb;padding:14px 18px;border-radius:6px;margin:16px 0;
                border-left:3px solid #b890d4;">
        <div style="font-size:10px;text-transform:uppercase;letter-spacing:0.12em;
                    color:#8a6db0;font-weight:600;margin-bottom:4px;">
            💡 Tip del giorno · {categoria}
        </div>
        <div style="font-size:15px;color:#1a1a2e;font-weight:600;margin-bottom:6px;">
            {termine}
        </div>
        <div style="font-size:13px;color:#444;line-height:1.55;">
            {definizione}
        </div>
    </div>
    """


def _render_pillola_teaser(b: dict) -> str:
    """Teaser breve della pillola (solo il lunedì) con link alla dashboard.
    Il contenuto completo della pillola sta nel tab 'Allenamento' della
    dashboard — qui solo un richiamo per non appesantire l'email."""
    pillola = b.get("pillola_settimanale")
    if not pillola:
        return ""

    titolo = pillola.get("titolo", "")
    numero = pillola.get("numero", "")
    link = DASHBOARD_URL + "#pillole" if DASHBOARD_URL else "#"

    return f"""
    <div style="background:#fafafa;padding:18px;border-radius:8px;margin:24px 0;
                border-left:3px solid #a08454;">
        <div style="font-size:11px;font-weight:600;color:#a08454;
                    text-transform:uppercase;letter-spacing:0.12em;margin-bottom:6px;">
            📚 Pillola della settimana #{numero}
        </div>
        <div style="font-size:16px;color:#1a1a2e;font-weight:600;margin-bottom:10px;">
            {titolo}
        </div>
        <a href="{link}" style="font-size:13px;color:#a08454;text-decoration:underline;">
            Leggi la pillola completa in dashboard →
        </a>
    </div>
    """


def send_email(briefing: dict, portfolio_data: dict) -> bool:
    """Invia email con briefing strutturato."""
    if os.environ.get("SKIP_EMAIL"):
        print("  → Email saltata (SKIP_EMAIL impostato — tipico per dispatch manuale)")
        return True

    gmail_user = os.environ.get("GMAIL_USER")
    gmail_pass = os.environ.get("GMAIL_APP_PASSWORD")
    recipient = os.environ.get("RECIPIENT_EMAIL", gmail_user)

    if not gmail_user or not gmail_pass:
        print("[ERRORE] GMAIL_USER o GMAIL_APP_PASSWORD non configurati")
        segnala_email_fallita("credenziali Gmail mancanti")
        return False

    today = datetime.now().strftime("%A %d %B %Y")
    level = briefing.get("signal_level", "NONE")
    style = SIGNAL_STYLES.get(level, SIGNAL_STYLES["NONE"])
    subject = f"{style['subject_prefix']}Briefing Fineco — {today}"

    holdings_rows = ""
    for h in portfolio_data.get("holdings", []):
        if "error" in h:
            continue
        color = "#2e7d32" if h.get("daily_change_pct", 0) >= 0 else "#c62828"
        holdings_rows += f"""
        <tr>
            <td style="padding:8px;border-bottom:1px solid #eee;">{h['name']}</td>
            <td style="padding:8px;border-bottom:1px solid #eee;">{h['current']} {h['currency']}</td>
            <td style="padding:8px;border-bottom:1px solid #eee;color:{color};font-weight:bold;">
                {h['daily_change_pct']:+.2f}%
            </td>
            <td style="padding:8px;border-bottom:1px solid #eee;">
                {h['weekly_change_pct']:+.2f}%
            </td>
            <td style="padding:8px;border-bottom:1px solid #eee;">
                {h['monthly_change_pct']:+.2f}%
            </td>
        </tr>
        """

    events_html = ""
    if briefing.get("events"):
        items = "".join(f"<li>{e}</li>" for e in briefing["events"])
        events_html = f"""
        <h3 style="margin-top:20px;">Eventi rilevanti</h3>
        <ul style="padding-left:20px;line-height:1.7;">{items}</ul>
        """

    error_banner = ""
    if briefing.get("error"):
        error_banner = f"""
        <div style="background:#ffebee;padding:10px;border-radius:4px;margin-bottom:12px;
                    color:#b71c1c;font-size:13px;">
            ⚠️ Errore AI: {briefing['error']}
        </div>
        """

    tokens_info = ""
    if briefing.get("_tokens"):
        t = briefing["_tokens"]
        tokens_info = f"Modello: {briefing.get('_model_used', 'n/a')} | Token in/out: {t['input']}/{t['output']}"

    html = f"""
    <html>
    <body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
                 max-width:620px;margin:0 auto;padding:20px;color:#222;">
        <h2 style="color:#1a1a2e;border-bottom:2px solid #1a1a2e;padding-bottom:8px;margin:0;">
            Briefing giornaliero
        </h2>
        <p style="color:#666;font-size:14px;margin:4px 0 0 0;">{today}</p>

        {error_banner}

        <p style="font-size:15px;margin-top:16px;">
            <strong>{briefing.get('summary', '')}</strong>
        </p>

        <p style="font-size:14px;color:#444;">{briefing.get('portfolio_note', '')}</p>

        {_render_micro_tip(briefing)}

        {_render_signal_box(briefing)}

        {briefing.get('quiz_recap_html', '')}

        {_render_paper_teaser(briefing)}

        {_render_dashboard_cta()}

        {events_html}

        <h3 style="margin-top:24px;">Portafoglio</h3>
        <p style="color:#666;margin:4px 0;">Valore approssimativo:
            <strong>€{portfolio_data.get('total_value_eur_approx', 0):.2f}</strong>
        </p>
        <table style="width:100%;border-collapse:collapse;font-size:13px;">
            <thead>
                <tr style="background:#f5f7fa;">
                    <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">Asset</th>
                    <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">Prezzo</th>
                    <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">Oggi</th>
                    <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">7g</th>
                    <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">30g</th>
                </tr>
            </thead>
            <tbody>{holdings_rows}</tbody>
        </table>

        {_render_pillola_teaser(briefing)}

        <p style="margin-top:24px;font-size:13px;color:#555;font-style:italic;">
            {briefing.get('closing_note', '')}
        </p>

        <p style="margin-top:32px;font-size:11px;color:#999;border-top:1px solid #eee;padding-top:12px;">
            Briefing generato automaticamente. I segnali sono ragionamento AI su dati pubblici,
            non hanno edge predittivo garantito. Le decisioni di investimento sono tue responsabilità.
            <br>{tokens_info}
        </p>
    </body>
    </html>
    """

    plain = f"""{subject}

{briefing.get('summary', '')}

{briefing.get('portfolio_note', '')}

Segnale: {level}
"""
    if level != "NONE":
        plain += f"""
Asset: {briefing.get('signal_asset')}
Azione: {briefing.get('signal_action')}
Priorità: {briefing.get('signal_importance') or '—'}/5
Perché: {briefing.get('signal_reasoning')}
Attenzione: {briefing.get('signal_counter')}
"""
        if briefing.get("signal_what_to_do"):
            plain += f"\nCosa fare in pratica: {briefing['signal_what_to_do']}\n"
        if briefing.get("signal_what_to_watch"):
            plain += f"\nCosa monitorare: {briefing['signal_what_to_watch']}\n"
    if briefing.get("micro_tip"):
        t = briefing["micro_tip"]
        plain += f"\n💡 Tip del giorno — {t.get('termine')}: {t.get('definizione')}\n"
    if DASHBOARD_URL:
        plain += f"\nDashboard completa: {DASHBOARD_URL}\n"
    if briefing.get("pillola_settimanale"):
        p = briefing["pillola_settimanale"]
        plain += f"\nPillola della settimana #{p.get('numero')}: {p.get('titolo')} — leggila in dashboard.\n"
    plain += f"\n{briefing.get('closing_note', '')}"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = gmail_user
    msg["To"] = recipient
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(gmail_user, gmail_pass)
            server.send_message(msg)
        print(f"  → Email inviata a {recipient}")
        return True
    except Exception as e:
        print(f"[ERRORE SMTP] {e}")
        segnala_email_fallita(f"SMTP: {e}")
        return False


def segnala_email_fallita(motivo: str) -> None:
    """Lascia traccia di un invio fallito per lo step finale del workflow.

    Il dettaglio stampato nel log non basta: dal 19 al 30 novembre 2026 le
    mail non sono partite e i run risultavano tutti verdi, perché briefing e
    verdetto andavano avanti comunque. Lo step "Controlla invio email" legge
    questo file e fa fallire il run, così arriva la notifica di GitHub, che
    non dipende dall'SMTP.
    """
    with open("/tmp/email_fallita.txt", "a", encoding="utf-8") as f:
        f.write(motivo + "\n")
