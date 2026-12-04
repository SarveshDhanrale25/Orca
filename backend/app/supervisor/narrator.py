import json
import logging
from app.schemas import Intent
from app.llm.client import llm, LLMError
from app.agents.base_agent import load_prompt
from app.supervisor.intent_parser import to_ist_display
from app.supervisor.response_assembler import passes_number_guard

log = logging.getLogger("orca.narrator")
LANG_NAMES = {"en": "English", "hi": "Hindi", "mr": "Marathi"}


async def narrate(intent: Intent, ocean: dict, weather: dict,
                  template_answer: str, lang: str) -> str:
    """LLM phrasing of tool results. Falls back to the template on any problem."""
    facts = {
        "location": intent.location_name,
        "time_ist": to_ist_display(intent.time_utc),
        "ocean": ocean.get("values"),
        "weather": weather.get("values"),
    }
    if not (facts["ocean"] or facts["weather"]) or not llm.enabled:
        return template_answer

    messages = [
        {"role": "system", "content": load_prompt("narrator")},
        {"role": "user", "content":
            f"Language: {LANG_NAMES.get(lang, 'English')}\nFACTS:\n{json.dumps(facts, ensure_ascii=False)}"},
    ]
    try:
        msg = await llm.chat(messages, temperature=0.2, max_tokens=250)
    except LLMError as e:
        log.warning("narrator fell back to template: %s", e)
        return template_answer

    text = (msg.content or "").strip()
    if text and passes_number_guard(text, [facts]):
        return text
    log.warning("narrator output rejected by number guard; using template")
    return template_answer