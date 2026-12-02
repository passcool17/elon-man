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


def test_fallbacks_fr(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "fr")
    assert brain._say_fallback("brain_down") == "Je n'arrive pas à joindre mon cerveau. Vérifie la clé de l'API."
    assert brain._say_fallback("on_it") == "Je m'en occupe."
    assert brain._say_fallback("mail_send_failed") == "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du courriel."
    assert brain._say_fallback("mail_bridge_off") == "Je n'arrive pas à joindre Grok Bot. Le pont courriel est éteint."


def test_fallback_unknown_lang_uses_english(monkeypatch):
    monkeypatch.setenv("REPLY_LANGUAGE", "de")
    assert brain._say_fallback("on_it") == "On it."
