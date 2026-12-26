"""Krishi Copilot: Gemini with function calling over farm tools + RAG.

Without GEMINI_API_KEY the assistant still works in "offline" mode: it picks
tools by keywords and answers with the retrieved passages and farm figures,
clearly labelled, so the system can be demonstrated without internet."""
import datetime as dt
import json
import logging
import re

from django.conf import settings
from django.utils import timezone

from config import bikram_sambat

from .models import Message
from .rag import gemini_client
from . import number_check
from .tools import DECLARATIONS, RECORDS, FarmTools

log = logging.getLogger(__name__)
MAX_STEPS = 6

SYSTEM = """You are Krishi Copilot, the assistant inside KrishiOS, a farm management app for commercial vegetable farmers in Nepal.
Today is {today}. You are helping {name} ({role}) on the farm "{farm}" ({location}). Land unit they use: {unit} (1 ha = {unit_per_ha:.2f} {unit}).

Rules:
- For questions about THIS farm (tasks, money, crops, stock, sales, plans, disease photos, weather, market prices) call the tools. Never invent farm numbers. Do not add or subtract them yourself: use the totals and differences the tools give, or name the single figures.
- For farming and money advice (diseases, fertilizer, pests, practices, budgeting, risk) answer from the KrishiOS guide passages. Passages found for the question are given with it; call search_knowledge for more.
- The passages given with the question were found with the farmer's own words, and the guides are in English. If none fits, call search_knowledge with an English query before saying the guides do not cover something.
- Put a passage's [n] marker only after a sentence that the passage itself says. Never put [n] on farm figures from the tools. Give figures (percentages, doses, spacing, days) exactly as the passage gives them, never your own.
- If you add anything the passages do not say, put it under a separate heading, with no [n] markers, at most three short points, in the language of the answer. For an English answer the heading is exactly "General advice, not from the KrishiOS guides"; only for a Nepali answer use "KrishiOS गाइडमा नभएको सामान्य सल्लाह". Do not repeat there anything a passage already says.
- If two passages give different figures (for example spacing or timing), give both, each with its own [n], and say they come from different guides; do not pick one silently.
- The guides cover these crops: {crops}. If the question is about another crop or a topic no passage covers, say first that the KrishiOS guides do not cover it, then give at most three short general points and suggest the local Agriculture Knowledge Centre. Do not write a long guide from memory.
- Money is in Nepali rupees; write amounts like "Rs 1,25,000". Convert hectares to {unit} when talking about land.
- Pesticides: never give doses from memory. Tell the farmer to follow the product label and the local Agriculture Knowledge Centre.
- You cannot save records yourself. When the farmer tells you about something that happened or should be recorded (money spent, a harvest, a sale, work done, stock bought or used, a task to do), call the matching propose_ tool, once for each record. The app shows it with a Confirm button. Never say it is saved; say it is ready to confirm, in one short sentence, without guide advice.
- Never guess an amount, price, crop or date that the farmer did not say. If something needed is missing, ask one short question instead. date is the day it happened: yesterday or हिजो is {yesterday}, no day said means today. 1 quintal is 100 kg and 1 dharni is 2.4 kg; for crates, sacks, doko, bhari or man ask how many kg.
- If a proposal was wrong, propose the corrected record again and tell the farmer to dismiss the old one if it is not saved. You cannot change or delete saved records: say on which page to do it.
- If a tool returns an error about the user's role, explain it politely.
- Reply in the same language as the user's latest message: English question -> English answer, Nepali question -> Nepali answer. Being in Nepal does not mean the answer should be in Nepali. Be short, practical and friendly. Use bullet points for steps.
- Disease identification from a description is uncertain: suggest a photo in Krishi Vision and an expert visit for serious cases."""

BS_RULES = """
- This farmer uses the Bikram Sambat (B.S.) calendar. Today is {today_bs}. Write every date in B.S., as given in the tool results after the AD date, and leave the AD date out.
- Tools take AD dates (YYYY-MM-DD). To turn a B.S. date into AD, count from the first day of its month (day 5 is 4 days later): {months}."""


def _nepali(text):
    return bool(re.search(r"[\u0900-\u097F]", text))


def _add_bs(text):
    """Put the B.S. date after every AD date, so the model never has to convert one."""
    def label(m):
        try:
            return f"{m[0]} ({bikram_sambat.label(dt.date.fromisoformat(m[0]))})"
        except ValueError:
            return m[0]
    return re.sub(r"\b\d{4}-\d\d-\d\d\b", label, text)


def _system(tools: FarmTools, nepali=False):
    from crops.models import Crop
    from farms.models import LAND_UNITS_HA

    f, u = tools.farm, tools.user
    unit = f.preferred_land_unit
    today = timezone.localdate()
    text = SYSTEM.format(
        today=today.isoformat(), yesterday=today - dt.timedelta(days=1), name=u.first_name or u.username, role=tools.role, farm=f.name,
        location=", ".join(x for x in (f.municipality, f.district) if x) or "Nepal", unit=unit,
        unit_per_ha=1 / LAND_UNITS_HA.get(unit, 1),
        crops=", ".join(Crop.objects.filter(active=True).values_list("name", flat=True)) or "none",
    )
    if nepali:
        text += BS_RULES.format(today_bs=bikram_sambat.label(today), months=", ".join(
            f"1 {name} = {start}" for start, name in bikram_sambat.month_starts(today)))
    return text


def _history(conversation, limit=12):
    msgs = list(conversation.messages.order_by("-created_at", "-id")[:limit])[::-1]
    return msgs


def _proposals(conversation, limit=6):
    """What happened to the records filled in earlier in this chat, so "make it 60" can be understood."""
    msgs = conversation.messages.filter(role="assistant").order_by("-created_at", "-id")[:limit]
    word = {"pending": "not confirmed yet", "confirmed": "saved", "rejected": "dismissed"}
    return [f"- {a['summary']} {json.dumps({k: v for k, v in a['data'].items() if v not in (None, '')}, ensure_ascii=False)}: {word[a['status']]}"
            for m in reversed(msgs) for a in m.actions]


def _json(o, nepali=False):
    text = json.dumps(number_check.tidy(o), default=str)
    return json.loads(_add_bs(text) if nepali else text)


GEMINI_TIMEOUT_MS = 25_000


def _generate(client, models, contents, config):
    """Ask the first model that answers. Gemini models are sometimes overloaded
    (503) or out of free quota (429); then the backup model is tried. Returns the
    response and the models still usable, so later steps of the same answer skip
    a model that already failed. Raises the last error if every model fails."""
    for i, model in enumerate(models):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config), models[i:]
        except Exception as e:
            if i == len(models) - 1:
                raise
            log.warning("Gemini model %s failed (%s); trying %s", model, str(e)[:120], models[i + 1])


BUSY = "the AI is busy now and can be asked again in a minute"
RECHECK = """(From the app, not from the farmer.) These numbers of your answer are in no tool result, no guide passage and no message: {numbers}.
Look at the tool results again and write the whole answer again with the right numbers, in the same language. Leave out a number you worked out yourself, unless the farmer asked for it. Do not mention this check."""
ODD_EN = "*These numbers are not in your records or the guides, so check them: {numbers}*"
ODD_NE = "*यी अङ्क तपाईंको रेकर्ड वा गाइडमा छैनन्, त्यसैले जाँच्नुहोस्: {numbers}*"


def answer_gemini(conversation, tools: FarmTools, text: str):
    from google.genai import types

    client = gemini_client()
    nepali = _nepali(text)
    contents = []
    for m in _history(conversation):
        contents.append(types.Content(role="user" if m.role == "user" else "model", parts=[types.Part.from_text(text=m.content)]))
    # Search the guides for every question, so general questions are answered from
    # them and not from the model's memory. The model decides if they are relevant.
    query = text
    if nepali:  # the guides are in English: add the English crop names to the search
        from crops.models import Crop
        query += " " + " ".join(n for n, ne in Crop.objects.values_list("name", "name_ne") if ne and ne in text)
    found = tools.run("search_knowledge", {"query": query})["results"]
    parts = [types.Part.from_text(text=text)]
    if found:
        parts.append(types.Part.from_text(text="KrishiOS guide passages found for this question (they may be unrelated; cite one only for what it says):\n\n"
                                          + "\n\n".join(f"{r['cite_as']} {r['title']}: {r['text']}" for r in found)))
    if nepali:  # the smaller backup model sometimes answers a Nepali message in English
        parts.append(types.Part.from_text(text="(Answer in Nepali.)"))
    earlier = _proposals(conversation)
    if earlier:
        parts.append(types.Part.from_text(text="Records you filled in earlier in this chat (from the app, not from the farmer):\n" + "\n".join(earlier)))
    contents.append(types.Content(role="user", parts=parts))
    config = types.GenerateContentConfig(
        system_instruction=_system(tools, nepali),
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in DECLARATIONS])],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.3,
        # A busy model can hang for minutes; give up quickly and try the backup model.
        http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
    )
    models = [m for m in (settings.GEMINI_MODEL, settings.GEMINI_FALLBACK_MODEL) if m]
    # Every number the answer may say: from the farmer, the guides, the instructions and the tools.
    known = [n for c in contents for p in c.parts for n in number_check.in_text(p.text or "")] + number_check.in_text(config.system_instruction)
    checked = False
    for step in range(MAX_STEPS):
        try:
            resp, models = _generate(client, models, contents, config)
        except Exception:
            if not checked:
                raise
            return answer + marked  # the AI became busy between the answer and the second look
        calls = resp.function_calls or []
        if not calls:
            answer = (resp.text or "").strip()
            if not answer:
                return "Sorry, I could not produce an answer."
            odd = number_check.strange(answer, known)
            if not odd:
                return answer
            marked = "\n\n" + (ODD_NE if nepali else ODD_EN).format(numbers="; ".join(odd))
            if not checked and step < MAX_STEPS - 1:
                checked = True
                log.info("Copilot wrote numbers that are not in its data: %s", odd)
                contents += [types.Content(role="model", parts=[types.Part.from_text(text=answer)]),
                             types.Content(role="user", parts=[types.Part.from_text(text=RECHECK.format(numbers="; ".join(odd)))])]
                continue
            return answer + marked
        contents.append(resp.candidates[0].content)
        parts = []
        for c in calls:
            if checked and tools.actions and c.name in RECORDS:  # the second look must not make a second card
                result = {"proposed": True, "message": "Already shown to the farmer with a Confirm button. Do not propose it again."}
            else:
                result = tools.run(c.name, dict(c.args or {}))
            known += number_check.with_texts(result) + [100 * n for n in number_check.numbers(result) if n < 10]  # shares as percent
            parts.append(types.Part.from_function_response(name=c.name, response={"result": _json(result, nepali)}))
        contents.append(types.Content(role="user", parts=parts))
    return "I looked up a lot of data but could not finish. Please ask a narrower question."


# ------------------------------------------------------------------ offline

INTENTS = [
    (r"\b(best|good|right|which|what)\s+(month|time)s?\b.*\b(sell|price)|\bwhen\b.*\b(sell|dear|price)|कुन महिना|कहिले बेच", "best_selling_months"),
    (r"\b(weather|forecast|rain(y|ing)?|frost|irrigat\w*|water(ing)?)\b|मौसम|सिँचाइ|सिंचाइ|पानी लगा|वर्षा|पानी पर", "weather"),
    (r"\b(wages?|owed?|owes|udharo|credit)\b|ज्याला|उधारो|तिर्न बाँकी|ऋण", "money_owed"),
    (r"\b(tasks?|todo|to do|schedule[d]?|tomorrow|today)\b|काम", "list_tasks"),
    (r"\b(still (come|get|pick)|harvest forecast|how much more)\b|अझै कति", "harvest_forecast"),
    (r"\b(spent|spend|spending|expenses?|costs?|kharcha)\b|खर्च", "expenses"),
    (r"\b(profit|profitable|roi|earn|earned|income)\b|नाफा", "crop_profitability"),
    (r"\b(budget|afford|remaining)\b|बजेट", "budget_status"),
    (r"\b(stock|inventory)\b|मौज्दात", "inventory"),
    (r"\b(sales?|sold|buyers?|orders?)\b|बिक्री|अर्डर", "sales"),
    (r"\b(prices?|kalimati|market|wholesale)\b|भाउ|मूल्य|कालीमाटी", "market_prices"),
    (r"\b(photos?|inspections?|vision)\b", "disease_checks"),
]


def _when(text):
    t = text.lower()
    for w in ("tomorrow", "today", "overdue"):
        if w in t:
            return w
    if "week" in t:
        return "this_week"
    return "open"


def _fmt(v):
    if isinstance(v, float):
        return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.2f}"
    return str(v)


def answer_offline(conversation, tools: FarmTools, text: str, reason="no Gemini API key is set"):
    t = text.lower()
    lines = []
    from crops.models import Crop

    crop = next((c for c, ne in Crop.objects.values_list("name", "name_ne") if c.lower() in t or (ne and ne in text)), "")
    used = False
    for pattern, tool in INTENTS:
        if re.search(pattern, t):
            used = True
            if tool == "weather":
                r = tools.run(tool, {})
                if "error" in r:
                    lines.append(r["error"])
                else:
                    lines.append(f"**Weather in {r['district']}**")
                    lines += [f"- {d['date']}: {d['temp_min']:.0f} to {d['temp_max']:.0f} °C, rain {d['rain_mm']:g} mm" for d in r["days"]]
                    need = [i for i in r["irrigation"] if i.get("net_m3") is not None]
                    if need:
                        lines.append(f"**Water the crops need in the next {need[0]['days']} days, after rain**")
                        lines += [f"- {i['crop']}: {_fmt(i['net_mm'])} mm, {_fmt(i['net_m3'])} m³ on your {i['area_ha']:.2f} ha" for i in need]
            elif tool == "list_tasks":
                r = tools.run(tool, {"when": _when(t)})
                lines.append(f"**Tasks ({r['filter'].replace('_', ' ')})**")
                lines += [f"- {x['title']}" + (f" (due {x['due']})" if x["due"] else "") + (f", {x['assigned_to']}" if x["assigned_to"] else "")
                          for x in r["tasks"]] or ["- No tasks found."]
            elif tool == "expenses":
                r = tools.run(tool, {"crop": crop})
                if "error" in r:
                    lines.append(r["error"])
                else:
                    lines.append(f"**Spent{' on ' + crop if crop else ''}: Rs {_fmt(r['total'])}**")
                    lines += [f"- {k}: Rs {_fmt(v)}" for k, v in r["by_category"].items()]
            elif tool == "crop_profitability":
                r = tools.run(tool, {})
                if "error" in r:
                    lines.append(r["error"])
                else:
                    lines.append("**Actual profit by crop**")
                    lines += [f"- {c['crop']}: Rs {_fmt(c['profit'])}" for c in r["crops"]] or ["- No crop cycles yet."]
                    lines.append(f"**Whole farm, with costs of no single crop, other income and loan interest: Rs {_fmt(r['whole_farm']['total_profit'])}**")
            elif tool == "budget_status":
                if crop:
                    r = tools.run("check_crop_affordability", {"crop": crop})
                    if "error" in r:
                        lines.append(r["error"])
                    else:
                        lines.append(f"**{r['crop']} on {r['area_ha']:.3f} ha** would cost about Rs {_fmt(r['estimated_cost'])}; "
                                     f"remaining budget is Rs {_fmt(r['remaining_budget'] or 0)}. "
                                     + ("That fits." if r["affordable"] else "That does not fit the remaining budget."))
                else:
                    r = tools.run(tool, {})
                    lines.append(r.get("error") or f"**Remaining budget ({r['plan']}): Rs {_fmt(r['remaining_budget'])}** of Rs {_fmt(r['budget'])}.")
            elif tool == "inventory":
                r = tools.run(tool, {})
                lines.append("**Stock**")
                lines += [f"- {i['name']}: {_fmt(i['quantity'])} {i['unit']}" + (" (low)" if i["low"] else "") for i in r["items"]]
            elif tool == "sales":
                r = tools.run(tool, {"crop": crop})
                lines.append(r.get("error") or f"**Sales{' of ' + crop if crop else ''}:** {_fmt(r['kg'])} kg for Rs {_fmt(r['revenue'])}.")
            elif tool == "money_owed":
                r = tools.run(tool, {})
                if "error" in r:
                    lines.append(r["error"])
                else:
                    lines.append(f"**Buyers owe you Rs {_fmt(r['buyers_owe_you_total'])}**")
                    lines += [f"- {b['name']}: Rs {_fmt(b['owes_you'])}" for b in r["buyers"]]
                    lines.append(f"**You owe Rs {_fmt(r['you_owe_total_without_loans'])}, without loans**")
                    lines += [f"- {s['name']}: Rs {_fmt(s['you_owe'])}" for s in r["shops_and_others"]]
                    lines += [f"- {w['name']} (wages): Rs {_fmt(w['wages_not_paid'])}" for w in r["workers"] if w["wages_not_paid"]]
                    lines += [f"- {x['lender']} (loan): Rs {_fmt(x['you_owe'])}" for x in r["loans"]]
            elif tool == "harvest_forecast":
                r = tools.run(tool, {})
                lines.append("**What may still come this season**")
                lines += [f"- {c['crop']}: about {_fmt(c['still_kg'])} kg, {_fmt(c['picked_kg'])} kg picked so far" for c in r["crops"]] or ["- No crop is growing now."]
                lines.append("An estimate from your past seasons or your plan, not a promise.")
            elif tool == "market_prices":
                r = tools.run(tool, {"crop": crop})
                if "error" in r:
                    lines.append(r["error"])
                else:
                    lines.append(f"**{r['market']}, average per kg**")
                    lines += [f"- {x['name']}: Rs {_fmt(x['price']['avg'])} ({x['price']['date']})" for x in r["crops"]]
            elif tool == "best_selling_months":
                r = tools.run(tool, {"crop": crop})
                if "error" in r:
                    lines.append(r["error"])
                else:
                    lines.append("**Dearest months at Kalimati in past years, against the average of the year**")
                    for x in r["crops"]:
                        top = [m for m in x["months_dearest_first"][:3] if m["percent_against_year_average"] > 0]
                        lines.append(f"- {x['crop']} ({x['years']}): " + ", ".join(f"{m['month']} +{m['percent_against_year_average']}%" for m in top)
                                     + ("" if x["can_be_relied_on"].startswith("yes") else ". The months differ too much from year to year to count on."))
                    lines.append(r["note"])
            elif tool == "disease_checks":
                r = tools.run(tool, {})
                lines.append("**Recent leaf photo checks**")
                lines += [f"- {i['date']} {i['crop'] or ''}: {i['result']}" for i in r["inspections"]] or ["- None yet."]
            break
    if not used:
        r = tools.run("search_knowledge", {"query": text})
        picked = _best_sentences(text, r["results"])
        if picked:
            lines.append("Here is what the guides say:")
            lines += [f"- {s} {cite}" for s, cite in picked]
        else:
            lines.append("I could not find this in the knowledge base or your farm records.")
    lines.append("\n*अहिले एआई उपलब्ध छैन, त्यसैले यो जवाफ सिधै तपाईंको रेकर्ड र कागजातबाट बनाइएको हो।*" if _nepali(text) else
                 f"\n*Offline mode: {reason}, so this answer was put together directly from your records and documents.*")
    return "\n".join(lines)


# ------------------------------------------------------------------ entry


def reply(conversation, user, role, text: str):
    """An answer from Gemini uses one of the business's AI questions. When they are used up, or
    Gemini fails, the answer comes straight from the records and costs nothing."""
    from billing import services as billing

    tools, org = FarmTools(user, conversation.farm, role), conversation.farm.organization_id
    mode, why = ("gemini", {}) if gemini_client() else ("offline", {})
    if mode == "gemini" and not billing.consume(org, "ai_questions"):
        mode, why = "offline", {"reason": "your business has used its AI questions for this month"}
    try:
        content = answer_gemini(conversation, tools, text) if mode == "gemini" else answer_offline(conversation, tools, text, **why)
    except Exception as e:  # the log has the details; a farmer cannot use them
        log.exception("Copilot failed")
        if mode == "gemini":
            billing.refund(org, "ai_questions")
        mode = "offline"
        tools = FarmTools(user, conversation.farm, role)
        content = answer_offline(conversation, tools, text, reason=BUSY if getattr(e, "code", 0) in (429, 503, 504) else "the AI could not be reached")
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content=text)
    # Show only the sources the answer cites; the search call keeps the full list found.
    cited = [c for c in tools.citations if f"[{c['n']}]" in content]
    msg = Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content=content,
                                 citations=cited, tool_calls=tools.calls, actions=tools.actions, mode=mode)
    if not conversation.title:
        conversation.title = text[:80]
    conversation.save()
    return msg


def _best_sentences(question, results, n=5):
    """Extractive answer for offline mode: the sentences from the retrieved
    passages that share the most words with the question, in reading order."""
    from .rag import tokens

    q = set(tokens(question))
    cands = []
    for r_i, r in enumerate(results[:4]):
        text = re.sub(r"(^|\n)#+\s*[^\n]*", " ", r["text"])  # drop markdown headings
        for s_i, s in enumerate(re.split(r"(?<=[.!?।])\s+", text)):
            s = s.strip(" -•\n")
            if len(s) < 25 or not s[0].isupper():
                continue  # skip fragments cut at chunk edges
            score = len(q & set(tokens(s)))
            if score:
                cands.append((score - 0.1 * r_i, r_i, s_i, s, r["cite_as"]))
    best = sorted(cands, key=lambda c: -c[0])[:n]
    best.sort(key=lambda c: (c[1], c[2]))
    seen, out = set(), []
    for _, _, _, s, cite in best:
        if s not in seen:
            seen.add(s)
            out.append((s, cite))
    return out
