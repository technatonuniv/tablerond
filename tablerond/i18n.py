"""Languages: interface texts the server writes, the rules given to participants, roles and the marks
participants use (question for the user, agreed, pass, decision). Every text exists in English and Russian.
"""
from __future__ import annotations

import re

from .languages import LANGUAGES, pack, system_language as system_language

TEXT = {}
MARKS = {}
for code in LANGUAGES:
    try:
        bundle = pack(code)
    except (OSError, ValueError):
        if code == "en":
            raise
        continue
    TEXT[code], MARKS[code] = bundle["text"], bundle["marks"]

OWNER_MARKS = {code: m["question"] for code, m in MARKS.items()}


def _alternatives(key):
    return "|".join(sorted({re.escape(m[key]) for m in MARKS.values()}, key=len, reverse=True))


# Marker syntax is local to one line, including in long whitespace-only input.
AGREED_RE = re.compile(r"^[^\w\n]*(" + _alternatives("agreed") + r")[^\w\n]*$", re.M | re.I)
PASS_RE = re.compile(r"^\W*(" + _alternatives("skip") + r")\W*$", re.I)
DECISION_RE = re.compile(r"^[^\S\r\n]*(?:[-*][^\S\r\n]*)?\**(" + _alternatives("decision") +
                         r")\**[^\S\r\n]*[:：][^\S\r\n]*(\S[^\n]*)$", re.M | re.I)
RULES = {
    "en": """LANGUAGE: English only, for every reply, explanation and conclusion (file names, identifiers,
commands and code quotes stay as they are).

This is a local chat of AI participants ({members}) and the User who owns the project. You speak in turns;
the User may step in at any moment. Be to the point: no preambles, do not retell what others said. {access} Do not agree out of
politeness: if an argument is weak, say why. Write every agreed decision as a separate line "DECISION: …".
If you need the User's answer or decision, end your message with a separate line "{mark}: …" and the chat
pauses until they reply. When you believe everything important is agreed, end with a separate line "AGREED".
If you have nothing to add, reply with the single word "PASS". The goal is an agreed list of decisions and an
order of work for the User to approve.""",
    "ru": """ЯЗЫК ОБЩЕНИЯ — ТОЛЬКО РУССКИЙ, без исключений: все реплики, пояснения и выводы пишутся по-русски
(имена файлов, классов, команды и цитаты кода — как в оригинале).

Это локальный чат ИИ-участников ({members}) и Владельца проекта. Вы говорите по очереди; Владелец может
вмешаться в любой момент. Пиши по существу, без вступлений и пересказа чужих слов. {access} Не соглашайся из вежливости: если довод слабый,
скажи почему. Каждое согласованное решение пиши отдельной строкой «РЕШЕНИЕ: …». Если нужен ответ или решение
Владельца, закончи сообщение отдельной строкой «{mark}: …» — чат встанет на паузу до его ответа. Когда
считаешь, что всё важное согласовано, закончи отдельной строкой «СОГЛАСОВАНО». Если добавить нечего,
ответь одним словом «ПАС». Цель обсуждения — согласованный список решений и порядок работ, который Владелец
потом утвердит.""",
}


EXTRA = {
    "en": {"blind": "This is a blind round: the other participants answer independently and you do not see "
                    "their answers. Give your own position.",
           "after_blind": "The blind round is over. Now critique the other positions and refine your own.",
           "ask": "Answer the User's message yourself. The other participants answer it independently; "
                  "this is not a debate.",
           "brief": "Be brief: at most 150 words. If you have nothing to add, reply \"PASS\".",
           "web": "You may search the web when a claim needs checking; name your sources.",
           "redo": "The User rejected your previous reply and asks you to answer again, differently and better.",
           "summary": "Do not continue the discussion. Write the final summary of the whole chat in Markdown with "
                      "the sections: ## Agreed decisions, ## Disagreements, ## Open questions, ## Order of work. "
                      "Be precise, name files where relevant.",
           "work": "You are now the implementer. Make the changes agreed in this chat in the current folder: it is a "
                   "separate Git worktree of the project, on its own branch. Change only what was agreed; do not commit "
                   "or push. Finish with a short list of what you changed and what is left undone.",
           "verdict": "You are the arbiter and do not take part in the discussion. For each disputed point say which "
                      "position is right and why, then give one final recommendation. Markdown sections: ## Verdict, "
                      "## Points, ## Recommendation.",
           "reset": "Your earlier session was closed because its context was full; above is the chat so far."},
    "ru": {"blind": "Это слепой раунд: другие участники отвечают независимо, ты не видишь их ответов. "
                    "Дай свою позицию.",
           "after_blind": "Слепой раунд окончен. Теперь критикуй позиции других и уточни свою.",
           "ask": "Ответь на сообщение Владельца сам. Другие участники отвечают на него независимо; это не спор.",
           "brief": "Пиши кратко: не больше 150 слов. Если добавить нечего — ответь «ПАС».",
           "web": "Можешь искать в интернете, когда утверждение нужно проверить; называй источники.",
           "redo": "Владелец отклонил твой предыдущий ответ и просит ответить заново — иначе и лучше.",
           "summary": "Не продолжай обсуждение. Напиши итог всего чата в Markdown с разделами: "
                      "## Согласованные решения, ## Расхождения, ## Открытые вопросы, ## Порядок работ. "
                      "Точно, с именами файлов, где это уместно.",
           "work": "Теперь ты исполнитель. Внеси изменения, согласованные в этом чате, в текущей папке: это отдельная "
                   "копия проекта (Git worktree) в своей ветке. Меняй только согласованное; не коммить и не пушь. В "
                   "конце коротко перечисли, что изменил и что осталось несделанным.",
           "verdict": "Ты арбитр и не участвуешь в обсуждении. По каждому спорному пункту скажи, чья позиция верна и "
                      "почему, затем дай одну итоговую рекомендацию. Разделы Markdown: ## Вердикт, ## Пункты, "
                      "## Рекомендация.",
           "reset": "Твоя прежняя сессия закрыта, потому что контекст заполнился; выше — обсуждение целиком."},
}


# Roles a participant can be given; any other text is used as a role as it is.
ROLES = {
    "critic": {"en": "Critic: look for weak points, risks and what was missed. Do not agree easily.",
               "ru": "Критик: ищи слабые места, риски и упущенное. Не соглашайся легко."},
    "architect": {"en": "Architect: think about structure, boundaries, data flow and how it will be maintained.",
                  "ru": "Архитектор: думай о структуре, границах, потоках данных и о том, как это поддерживать."},
    "tester": {"en": "Tester: ask how it can fail, which edge cases exist and how each claim can be verified.",
               "ru": "Тестировщик: спрашивай, как это может сломаться, какие есть граничные случаи и как проверить каждое утверждение."},
    "pragmatist": {"en": "Pragmatist: push for the simplest thing that works, its cost and the order of work.",
                   "ru": "Прагматик: добивайся самого простого рабочего решения, его цены и порядка работ."},
    "security": {"en": "Security reviewer: look for security and privacy risks.",
                 "ru": "Ревьюер безопасности: ищи риски безопасности и приватности."},
}


ROLE_LABELS = {role: {code: pack(code)["ui"]["role_" + role] for code in TEXT} for role in ROLES}

# Internal instructions stay stable. Localized markers are part of the chat protocol, independent
# of the language used by the moderator's browser.
for code, marks in MARKS.items():
    if code in RULES:
        continue
    language = LANGUAGES[code][1]
    RULES[code] = (RULES["en"].replace("English only", language + " only")
                   .replace("DECISION", marks["decision"]).replace("AGREED", marks["agreed"])
                   .replace("PASS", marks["skip"]))
    EXTRA[code] = dict(EXTRA["en"])
    EXTRA[code]["brief"] = EXTRA["en"]["brief"].replace("PASS", marks["skip"])
    EXTRA[code]["summary"] = (EXTRA["en"]["summary"].replace("Order of work", pack(code)["ui"]["tasksSection"])
                              + f" Use {language} for all headings and body text.")
    EXTRA[code]["verdict"] += f" Translate headings into {language} too."


def tr(lang: str, key: str, **args) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, TEXT["en"].get(key, key)).format(**args)


def has_owner_mark(text: str) -> bool:
    folded = text.casefold()
    return any(mark.casefold() in folded for mark in OWNER_MARKS.values())
