from elonman.plugins import brain


def test_system_prompt_en_unchanged(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "en")
    assert brain._system_prompt() == brain.SYSTEM
    assert "Québec French" not in brain._system_prompt()


def test_system_prompt_fr_appends_rule(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    prompt = brain._system_prompt()
    assert prompt.startswith(brain.SYSTEM)
    assert 'must always be natural Québec French' in prompt
    assert "JSON keys unchanged" in prompt


def test_fallbacks_en(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "en")
    assert brain._say_fallback("brain_down") == "My brain link is down. Check the API key."
    assert brain._say_fallback("on_it") == "On it."
    assert brain._say_fallback("mail_send_failed") == "I couldn't send that to Grok Bot. Check the mail settings."
    assert brain._say_fallback("mail_bridge_off") == "I can't reach Grok Bot. The mail bridge is off."
    assert brain._say_fallback("webhook_sent") == "On it, I'll ask Grok Bot."
    assert brain._say_fallback("webhook_send_failed") == "I couldn't send that to Grok Bot. Check the webhook settings."


def test_fallbacks_fr(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    assert brain._say_fallback("brain_down") == "Je n'arrive pas à joindre mon cerveau. Vérifie la clé de l'API."
    assert brain._say_fallback("on_it") == "Je m'en occupe."
    assert brain._say_fallback("mail_send_failed") == "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du courriel."
    assert brain._say_fallback("mail_bridge_off") == "Je n'arrive pas à joindre Grok Bot. Le pont courriel est éteint."
    assert brain._say_fallback("webhook_sent") == "C'est parti, je demande à Grok Bot."
    assert brain._say_fallback("webhook_send_failed") == "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du pont."


def test_fallback_unknown_lang_uses_english(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "de")
    assert brain._say_fallback("on_it") == "On it."


class _Bus:
    def __init__(self):
        self.events = []

    def emit(self, typ, **kw):
        self.events.append((typ, kw))


class _Bridge:
    def __init__(self, name, fail=False):
        self.name = name
        self.fail = fail
        self.sent = []

    def send_job(self, core, job):
        if self.fail:
            raise RuntimeError(f"{self.name} failed")
        self.sent.append(job)


class _Core:
    def __init__(self, plugins):
        self.plugins = plugins
        self.bus = _Bus()
        self.state = {}


def test_dispatch_prefers_webhook_over_mail(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    monkeypatch.delenv("JOB_ACK_TEXT", raising=False)
    hook, mail = _Bridge("webhook"), _Bridge("mail")
    core = _Core({"webhook_bridge": hook, "mail_bridge": mail})
    say = brain.dispatch_job(core, "Calendrier demain")
    assert hook.sent == ["Calendrier demain"]
    assert mail.sent == []
    assert say == "Je cherche, une petite minute."


def test_dispatch_uses_mail_when_webhook_absent(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    mail = _Bridge("mail")
    core = _Core({"mail_bridge": mail})
    say = brain.dispatch_job(core, "Calendrier demain")
    assert mail.sent == ["Calendrier demain"]
    assert say is None


def test_dispatch_pont_eteint_when_no_bridge(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    core = _Core({})
    say = brain.dispatch_job(core, "Calendrier demain")
    assert say == "Je n'arrive pas à joindre Grok Bot. Le pont courriel est éteint."


def test_dispatch_webhook_failure_french_fallback(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    hook, mail = _Bridge("webhook", fail=True), _Bridge("mail")
    core = _Core({"webhook_bridge": hook, "mail_bridge": mail})
    say = brain.dispatch_job(core, "Calendrier demain")
    assert mail.sent == []
    assert say == "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du pont."
    assert core.bus.events[0][0] == "webhook_error"


def test_dispatch_webhook_custom_ack(monkeypatch):
    monkeypatch.setenv("JOB_ACK_TEXT", "Un instant, je cherche.")
    hook = _Bridge("webhook")
    core = _Core({"webhook_bridge": hook})
    say = brain.dispatch_job(core, "Météo à Québec")
    assert hook.sent == ["Météo à Québec"]
    assert say == "Un instant, je cherche."


def test_dispatch_webhook_empty_ack_keeps_model_line(monkeypatch):
    monkeypatch.setenv("JOB_ACK_TEXT", "  ")
    hook = _Bridge("webhook")
    core = _Core({"webhook_bridge": hook})
    say = brain.dispatch_job(core, "Météo à Québec")
    assert hook.sent == ["Météo à Québec"]
    assert say is None


def test_dispatch_webhook_failure_ignores_ack(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    monkeypatch.setenv("JOB_ACK_TEXT", "Un instant, je cherche.")
    hook = _Bridge("webhook", fail=True)
    core = _Core({"webhook_bridge": hook})
    say = brain.dispatch_job(core, "Météo à Québec")
    assert say == "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du pont."
