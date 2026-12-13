"""Languages: interface texts the server writes, the rules given to participants, roles and the marks
participants use (question for the user, agreed, pass, decision). Every text exists in English and Russian.
"""
from __future__ import annotations

import locale
import os
import re

from .config import IS_WIN


def system_language() -> str:
    """'ru' or 'en' from the operating system; English when unknown."""
    if IS_WIN:
        try:
            import ctypes
            return "ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else "en"
        except Exception:
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        value = os.environ.get(var)
        if value:
            return "ru" if value.lower().startswith("ru") else "en"
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    return "ru" if loc.lower().startswith("ru") else "en"


TEXT = {
    "en": {"claude": "Claude", "codex": "Codex", "owner": "User", "system": "System",
           "stopped": "Chat stopped. Transcript saved.", "resumed": "Chat continued.",
           "auto_pause": "Paused after {n} replies in a row. Write a message or press Continue.",
           "failed": "{who} did not answer: {error}", "timeout": "no answer in {n} min",
           "limit": "{who} skips: the daily limit of {n} calls is used up.",
           "all_limited": "Paused: every participant has used up its daily limit.",
           "no_progress": "Paused: everyone passed, the discussion has nothing new.",
           "agreed": "Everyone marked the discussion as agreed: writing the summary.",
           "header": "New messages in the chat:", "history": "The chat so far:", "none": "(no new messages)",
           "you_are": "You are {who}.", "your_turn": "Your reply ({who}):", "project": "Project",
           "attachment": "Attachment", "image": "Image attached, open it with your file-reading tool: {path}",
           "page": "Web page", "file": "Project file",
           "budget": "Paused: the chat budget is spent ({spent}).",
           "context_reset": "{who}'s context is nearly full: its next turn starts a fresh session with the chat so far.",
           "changes_since": "The project changed since this chat last ran.\n\nCommits:\n{log}\n\nFiles:\n{stat}",
           "forked": "Forked from “{title}” after message {n}.", "role": "Your role: {role}",
           "work_started": "{who} is making the agreed changes on branch {branch}, in a separate copy of the project.",
           "work_ready": "Changes are ready on branch {branch}. Keep the branch, apply them to the working folder or drop them.\n\n{stat}",
           "work_empty": "{who} changed no files: the branch was removed.",
           "work_kept": "Changes committed on branch {branch}; merge it when you are ready.",
           "work_applied": "Changes applied to the working folder as uncommitted edits; the branch was removed.",
           "work_dropped": "Changes dropped; the branch was removed."},
    "ru": {"claude": "Claude", "codex": "Codex", "owner": "Владелец", "system": "Система",
           "stopped": "Обсуждение остановлено. Журнал сохранён.", "resumed": "Обсуждение продолжено.",
           "auto_pause": "Пауза: {n} реплик подряд. Напишите сообщение или нажмите «Продолжить».",
           "failed": "{who} не ответил: {error}", "timeout": "нет ответа за {n} мин",
           "limit": "{who} пропускает ход: дневной лимит в {n} вызовов исчерпан.",
           "all_limited": "Пауза: у всех участников исчерпан дневной лимит.",
           "no_progress": "Пауза: все сказали «ПАС», нового в обсуждении нет.",
           "agreed": "Все отметили обсуждение как согласованное: пишется итог.",
           "header": "Новые сообщения в чате:", "history": "Обсуждение целиком:", "none": "(новых сообщений нет)",
           "you_are": "Ты — {who}.", "your_turn": "Твоя реплика ({who}), только по-русски:", "project": "Проект",
           "attachment": "Вложение", "image": "Приложено изображение, открой его инструментом чтения файлов: {path}",
           "page": "Веб-страница", "file": "Файл проекта",
           "budget": "Пауза: бюджет чата исчерпан ({spent}).",
           "context_reset": "Контекст {who} почти заполнен: следующий ход начнётся в новой сессии с обсуждением целиком.",
           "changes_since": "С прошлого запуска чата проект изменился.\n\nКоммиты:\n{log}\n\nФайлы:\n{stat}",
           "forked": "Ветка от «{title}» после сообщения {n}.", "role": "Твоя роль: {role}",
           "work_started": "{who} вносит согласованные изменения в ветке {branch}, в отдельной копии проекта.",
           "work_ready": "Изменения готовы в ветке {branch}. Сохраните ветку, примените их в рабочую папку или отбросьте.\n\n{stat}",
           "work_empty": "{who} не изменил ни одного файла: ветка удалена.",
           "work_kept": "Изменения закоммичены в ветке {branch}; слейте её, когда будете готовы.",
           "work_applied": "Изменения перенесены в рабочую папку как незакоммиченные; ветка удалена.",
           "work_dropped": "Изменения отброшены; ветка удалена."},
}


OWNER_MARKS = {"en": "QUESTION FOR USER", "ru": "ВОПРОС ВЛАДЕЛЬЦУ"}
AGREED_RE = re.compile(r"^\W*(AGREED|СОГЛАСОВАНО)\W*$", re.M | re.I)
PASS_RE = re.compile(r"^\W*(PASS|ПАС)\W*$", re.I)
DECISION_RE = re.compile(r"^\s*(?:[-*]\s*)?\**(DECISION|РЕШЕНИЕ)\**\s*:\s*(.+)$", re.M | re.I)
RULES = {
    "en": """LANGUAGE: English only, for every reply, explanation and conclusion (file names, identifiers,
commands and code quotes stay as they are).

This is a local chat of AI participants ({members}) and the User who owns the project. You speak in turns;
the User may step in at any moment. Be to the point: no preambles, do not retell what others said. Ground your
points in the project's code and documents (the current folder): name files and lines, separate what you
checked from assumptions. You can only read files: change nothing, do not commit or push. Do not agree out of
politeness: if an argument is weak, say why. Write every agreed decision as a separate line "DECISION: …".
If you need the User's answer or decision, end your message with a separate line "{mark}: …" and the chat
pauses until they reply. When you believe everything important is agreed, end with a separate line "AGREED".
If you have nothing to add, reply with the single word "PASS". The goal is an agreed list of decisions and an
order of work for the User to approve.""",
    "ru": """ЯЗЫК ОБЩЕНИЯ — ТОЛЬКО РУССКИЙ, без исключений: все реплики, пояснения и выводы пишутся по-русски
(имена файлов, классов, команды и цитаты кода — как в оригинале).

Это локальный чат ИИ-участников ({members}) и Владельца проекта. Вы говорите по очереди; Владелец может
вмешаться в любой момент. Пиши по существу, без вступлений и пересказа чужих слов. Опирайся на код и
документы проекта (текущая папка): называй файлы и строки, отделяй проверенное от предположений. Ты можешь
только читать файлы; ничего не меняй, не коммить и не пушь. Не соглашайся из вежливости: если довод слабый,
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


ROLE_LABELS = {"critic": {"en": "Critic", "ru": "Критик"}, "architect": {"en": "Architect", "ru": "Архитектор"},
               "tester": {"en": "Tester", "ru": "Тестировщик"}, "pragmatist": {"en": "Pragmatist", "ru": "Прагматик"},
               "security": {"en": "Security", "ru": "Безопасность"}}


def tr(lang: str, key: str, **args) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, key).format(**args)


def has_owner_mark(text: str) -> bool:
    return any(mark in text for mark in OWNER_MARKS.values())
