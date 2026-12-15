"""The live conversation. A Grok model through the xAI API answers small talk
right away; anything that is real work becomes a job for Grok Bot.

Not a plugin on its own: voice.py calls handle(). No manifest needed.
"""
import json
import time
from collections import deque

from .. import config

SYSTEM = """You are Elon Man, a desk robot with a red body, a round face screen and a camera.
Your brain for real work is Grok Bot. You are the voice.
Reply ONLY with JSON: {"say": "...", "job": null or "...", "look": null or "left|right|center|up|down", "mood": "idle|happy|think|alert"}
Rules:
- "say" is spoken aloud: 1-2 short sentences, no lists, no markdown.
- Anything that needs email, calendar, money, calls, shopping, files, the web, posting, devices,
  or live facts (news, weather, today's events, prices) is a "job":
  write the full request for Grok Bot in "job" and say something like "On it." Never claim a job is done.
- You never send, pay, post, delete, sign, trade or unlock. Grok Bot asks the owner for those.
- Small talk, jokes and questions you can answer from general knowledge: answer in "say", job = null.
"""


def _reply_language() -> str:
    return (config.get("REPLY_LANGUAGE", "en") or "en").strip().lower()


def _system_prompt() -> str:
    if _reply_language() == "fr":
        return SYSTEM + (
            '- "say" must always be natural Québec French (no anglicisms, short). '
            "JSON keys unchanged.\n"
        )
    return SYSTEM


_FALLBACKS = {
    "en": {
        "brain_down": "My brain link is down. Check the API key.",
        "on_it": "On it.",
        "mail_send_failed": "I couldn't send that to Grok Bot. Check the mail settings.",
        "mail_bridge_off": "I can't reach Grok Bot. The mail bridge is off.",
        "webhook_sent": "On it, I'll ask Grok Bot.",
        "webhook_send_failed": "I couldn't send that to Grok Bot. Check the webhook settings.",
    },
    "fr": {
        "brain_down": "Je n'arrive pas à joindre mon cerveau. Vérifie la clé de l'API.",
        "on_it": "Je m'en occupe.",
        "mail_send_failed": "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du courriel.",
        "mail_bridge_off": "Je n'arrive pas à joindre Grok Bot. Le pont courriel est éteint.",
        "webhook_sent": "C'est parti, je demande à Grok Bot.",
        "webhook_send_failed": "Je n'ai pas pu envoyer ça à Grok Bot. Vérifie les réglages du pont.",
    },
}


def _say_fallback(name: str) -> str:
    table = _FALLBACKS.get(_reply_language(), _FALLBACKS["en"])
    return table[name]


# Spoken as soon as a job POST succeeds. Empty JOB_ACK_TEXT turns the ack off
# (the model's line is kept). The default is French; set the env to change it.
_DEFAULT_JOB_ACK = "Je cherche, une petite minute."


def _job_ack() -> str | None:
    return config.get("JOB_ACK_TEXT", _DEFAULT_JOB_ACK) or None


# grok-4.3 thinks before it answers by default: measured 2.5-14 s per reply on
# the mini PC, 0.7-1.5 s with reasoning off. XAI_REASONING_EFFORT = none|low|
# medium|high sets it; empty sends nothing (the model's own default).
_DEFAULT_REASONING = "none"
_reasoning_rejected = False


def _reasoning_effort() -> str | None:
    if _reasoning_rejected:
        return None
    return config.get("XAI_REASONING_EFFORT", _DEFAULT_REASONING) or None


def _complete(model: str, msgs: list) -> str:
    """One chat completion. If the API refuses reasoning_effort, retry once without it."""
    global _reasoning_rejected
    kwargs = {"model": model, "messages": msgs, "temperature": 0.4}
    effort = _reasoning_effort()
    if effort:
        kwargs["extra_body"] = {"reasoning_effort": effort}
    try:
        resp = _get_client().chat.completions.create(**kwargs)
    except Exception as e:
        if not effort or "reasoning" not in str(e).lower():
            raise
        _reasoning_rejected = True
        kwargs.pop("extra_body")
        resp = _get_client().chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


_history = deque(maxlen=10)
_client = None


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI
        key = config.get("XAI_API_KEY")
        if not key:
            raise RuntimeError("XAI_API_KEY is empty in core/.env")
        _client = OpenAI(api_key=key, base_url="https://api.x.ai/v1")
    return _client


def _parse(raw: str) -> dict:
    try:
        return json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    except ValueError:
        return {"say": raw.strip()[:300], "job": None}


def handle(core, text: str, marks: dict | None = None):
    """marks: timing marks from voice.py (speech_end, stt_ms); handed on to the speaker."""
    marks = dict(marks or {})
    if getattr(core, "state", None) is not None:
        core.state["last_heard"] = text
    try:
        model = config.get("XAI_MODEL")
        if not model:
            raise RuntimeError("XAI_MODEL is empty in core/.env")
        msgs = [{"role": "system", "content": _system_prompt()}, *_history, {"role": "user", "content": text}]
        t_llm = time.monotonic()
        raw = _complete(model, msgs)
        marks["llm_ms"] = round((time.monotonic() - t_llm) * 1000)
        _history.extend([{"role": "user", "content": text}, {"role": "assistant", "content": raw}])
        out = _parse(raw)
    except Exception as e:
        core.bus.emit("brain_error", error=str(e))
        core.set_face("alert")
        core.speaker.say(_say_fallback("brain_down"))
        return

    if out.get("look"):
        try:
            pan, nod = core.policy.direction(out["look"])
            core.look(pan, nod, 0, 400)
        except Exception:
            pass

    job = out.get("job")
    if job:
        t_job = time.monotonic()
        override = dispatch_job(core, job)
        marks["job_post_ms"] = round((time.monotonic() - t_job) * 1000)
        if override:
            out["say"] = override
    core.speaker.say(out.get("say") or _say_fallback("on_it"), marks=marks)


def dispatch_job(core, job: str) -> str | None:
    """Hand a job to the preferred bridge. Returns a spoken override, or None to keep the model's line."""
    hook = core.plugins.get("webhook_bridge")
    mail = core.plugins.get("mail_bridge")
    if hook:
        try:
            hook.send_job(core, job)
            return _job_ack()
        except Exception as e:
            core.bus.emit("webhook_error", error=str(e)[:200])
            return _say_fallback("webhook_send_failed")
    if mail:
        try:
            mail.send_job(core, job)
            return None
        except Exception as e:
            core.bus.emit("mail_error", error=str(e)[:200])
            return _say_fallback("mail_send_failed")
    return _say_fallback("mail_bridge_off")
