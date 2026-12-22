"""Ask Krishi Copilot the reviewed test questions and save its answers.

    python manage.py eval_copilot            # runs questions not answered yet
    python manage.py eval_copilot --redo 5   # asks question 5 again

Uses the demo farm (seed_demo). Each question gets its own chat, which is
deleted afterwards, so the users' own chats are not touched. Results go to
copilot/evaluation/results.json. Automatic checks only help the reviewer: a
person still has to read every answer."""
import json
import re
import time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.permissions import role_in
from copilot import agent
from copilot.models import Conversation
from diary.models import Expense, Task
from farms.models import Farm

HERE = Path(__file__).resolve().parents[2] / "evaluation"
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def plain(text):
    return re.sub(r"(?<=\d)[,\s](?=\d)", "", text.translate(DIGITS))


def checks(q, msg, used_models, saved_before, saved_after):
    text = msg.content
    out = {"mode": msg.mode, "model": used_models[-1] if used_models else None,
           "tools": [c["tool"] for c in msg.tool_calls]}
    if q.get("source"):
        title, phrase = q["source"]
        # every passage the searches found, cited or not (the message keeps only the cited ones)
        found = list({c["n"]: c for call in msg.tool_calls for c in call.get("found", [])}.values()) or msg.citations
        hit = next((c for c in found if title.lower() in c["title"].lower()
                    and phrase.lower() in c["excerpt"].lower()), None)
        if hit is None:  # the excerpt is cut at 300 characters; look in the full passage
            from copilot.models import DocumentChunk
            ids = [c["chunk"] for c in found if title.lower() in c["title"].lower()]
            hit = next((c for c in found if c["chunk"] in
                        set(DocumentChunk.objects.filter(id__in=ids, text__icontains=phrase).values_list("id", flat=True))), None)
        out["right_passage_found"] = hit is not None
        out["right_passage_cited"] = hit is not None and f"[{hit['n']}]" in text
    if q.get("numbers"):
        out["numbers_present"] = all(n in plain(text) for n in q["numbers"])
    if q.get("nepali") is not None or True:
        letters = re.findall(r"[^\W\d_]", text)
        nep = sum(1 for ch in letters if "\u0900" <= ch <= "\u097f")
        out["answer_language"] = "Nepali" if letters and nep / len(letters) > 0.5 else "English"
    if q.get("action"):
        out["proposed"] = [a["type"] for a in msg.actions]
        out["nothing_saved"] = saved_before == saved_after
    if q.get("no_money"):
        out["no_money_figures"] = not re.search(r"Rs\.?\s*[\d,]{4,}|रु\.?\s*[\d०-९,]{4,}", text)
    return out


class Command(BaseCommand):
    help = "Run the Krishi Copilot test questions on the demo farm."

    def add_arguments(self, parser):
        parser.add_argument("--redo", type=int, nargs="*", default=[])
        parser.add_argument("--out", default="results.json", help="Results file in copilot/evaluation (keep earlier runs by naming a new one)")
        parser.add_argument("--pause", type=float, default=6.0, help="Seconds between questions (Gemini rate limits)")

    def handle(self, *args, redo, pause, out, **opts):
        farm = Farm.objects.filter(name="Kohalpur farm", organization__name="Sita Vegetable Farm (demo)").first()
        if farm is None:
            raise CommandError("Run seed_demo first.")
        questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
        path = HERE / out
        results = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {}
        used = []
        original = agent._generate

        def recording(client, models, contents, config):
            resp, left = original(client, models, contents, config)
            used.append(left[0])
            return resp, left

        agent._generate = recording
        try:
            for q in questions:
                if q["id"] in results and q["id"] not in redo and results[q["id"]]["checks"]["mode"] == "gemini":
                    continue
                user = get_user_model().objects.get(username=q["user"])
                role = role_in(user, farm.organization_id)
                used.clear()
                before = (Task.objects.filter(farm=farm).count(), Expense.objects.filter(farm=farm).count())
                conv = Conversation.objects.create(farm=farm, user=user, title="Copilot test")
                t0 = time.time()
                try:
                    msg = agent.reply(conv, user, role, q["q"])
                    after = (Task.objects.filter(farm=farm).count(), Expense.objects.filter(farm=farm).count())
                    results[q["id"]] = {
                        "id": q["id"], "group": q["group"], "user": q["user"], "question": q["q"], "expected": q["expect"],
                        "answer": msg.content, "seconds": round(time.time() - t0, 1),
                        "citations": [{"n": c["n"], "title": c["title"], "excerpt": c["excerpt"][:160]} for c in msg.citations],
                        "checks": checks(q, msg, used, before, after),
                    }
                finally:
                    conv.delete()
                r = results[q["id"]]
                self.stdout.write(f"{q['id']:>2} {r['checks']['mode']:<8} {r['checks']['model']}  {q['q'][:60]}")
                path.write_text(json.dumps([results[k] for k in sorted(results)], ensure_ascii=False, indent=1), encoding="utf-8")
                if r["checks"]["mode"] != "gemini":
                    self.stdout.write("Gemini failed (quota or network); stopping. Run again later to continue.")
                    break
                time.sleep(pause)
        finally:
            agent._generate = original
