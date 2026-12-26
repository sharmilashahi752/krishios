"""Daily workers: a day of work is a cost at once and money owed until it is paid."""
from accounts.models import Membership
from django.contrib.auth import get_user_model
from diary.models import Expense, WorkDay
from farms.models import Farm

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops, register  # noqa: F401
from .test_tenants import DAY, send, two  # noqa: F401


def ram(a, mine):
    return send(a, "/api/labourers/", farm=mine["farms"], name="Ram", day_wage_npr="800")["id"]


def work(a, mine, rows, expect=201, **kw):
    return send(a, f"/api/farms/{mine['farms']}/work/", expect, **{"date": DAY, "rows": rows, **kw})


def owed(a, pk):
    return a.get(f"/api/labourers/{pk}/").data["owed_npr"]


def test_a_day_is_a_cost_of_the_crop_and_owed_until_paid(two):  # noqa: F811
    a, mine, _, _ = two
    r, money = ram(a, mine), f"/api/farms/{mine['farms']}/money/"
    before = a.get(money).data
    sita = send(a, "/api/labourers/", farm=mine["farms"], name="Maya", day_wage_npr="700")["id"]
    work(a, mine, [{"labourer": r, "days": 1.5}, {"labourer": sita, "days": 0.5}], cycle=mine["cycles"])
    assert owed(a, r) == 1200 and owed(a, sita) == 350
    after = a.get(money).data
    assert after["you_owe"] - before["you_owe"] == 1550 and after["cash_out"] == before["cash_out"]
    assert Expense.objects.filter(cycle=mine["cycles"], category="labour").count() == 2
    work(a, mine, [{"labourer": r, "days": 1}], date="2026-12-19")
    assert owed(a, r) == 2000
    send(a, f"/api/labourers/{r}/pay/", 200, amount_npr="1000")  # 800 for the 19th, 200 of the 20th
    assert owed(a, r) == 1000
    assert [float(w.expense.paid_npr) for w in WorkDay.objects.filter(labourer=r).order_by("date")] == [800, 200]
    for bad in ("1000.01", "0", "-5"):
        send(a, f"/api/labourers/{r}/pay/", 400, amount_npr=bad)
    send(a, f"/api/labourers/{r}/pay/", 200, amount_npr="1000")
    assert owed(a, r) == 0


def test_a_new_wage_or_name_does_not_change_what_was_earned(two):  # noqa: F811
    a, mine, _, _ = two
    r = ram(a, mine)
    work(a, mine, [{"labourer": r, "days": 1}])
    a.patch(f"/api/labourers/{r}/", {"day_wage_npr": "900", "name": "Ram Tharu"}, format="json")
    assert owed(a, r) == 800
    assert Expense.objects.get(work_day__labourer=r).supplier == "Ram Tharu"  # one person under Money owed, not two


def test_mistakes_are_refused_and_nothing_is_half_saved(two):  # noqa: F811
    a, mine, _, theirs = two
    r = ram(a, mine)
    m = send(a, "/api/labourers/", farm=mine["farms"], name="Maya", day_wage_npr="700")["id"]
    send(a, "/api/labourers/", 400, farm=mine["farms"], name="ram", day_wage_npr="800")
    work(a, mine, [{"labourer": r, "days": 1.5}])
    n = WorkDay.objects.count()
    work(a, mine, [{"labourer": m, "days": 1}, {"labourer": r, "days": 1}], 400)  # 2.5 days in one
    for kw in ({"rows": []}, {"rows": [{"labourer": m, "days": 0}]}, {"rows": [{"labourer": m, "days": 3}]}, {"date": "2083-09-05"},
               {"rows": [{"labourer": theirs["labourers"], "days": 1}]}, {"cycle": theirs["cycles"]}):
        send(a, f"/api/farms/{mine['farms']}/work/", 400, **{"date": DAY, "rows": [{"labourer": m, "days": 1}], **kw})
    assert WorkDay.objects.count() == n


def test_deleting(two):  # noqa: F811
    a, mine, _, _ = two
    r = ram(a, mine)
    w, = work(a, mine, [{"labourer": r, "days": 1}])
    assert a.delete(f"/api/labourers/{r}/").status_code == 400  # has work: switch off instead
    send(a, f"/api/labourers/{r}/pay/", 200, amount_npr="100")
    assert a.delete(f"/api/work-days/{w['id']}/").status_code == 400  # partly paid
    w2, = work(a, mine, [{"labourer": r, "days": 1}], date="2026-12-18")
    n = Expense.objects.count()
    assert a.delete(f"/api/work-days/{w2['id']}/").status_code == 204 and Expense.objects.count() == n - 1
    paid, = work(a, mine, [{"labourer": r, "days": 1}], date="2026-12-17", paid=True)
    assert a.delete(f"/api/work-days/{paid['id']}/").status_code == 204  # paid at once: the whole record goes


def test_a_worker_login_sees_no_wages(two):  # noqa: F811
    _, mine, _, _ = two
    w = register("gopal", "Other")
    Membership.objects.create(user=get_user_model().objects.get(username="gopal"), role="worker",
                              organization=Farm.objects.get(id=mine["farms"]).organization)
    assert w.get("/api/labourers/").data == [] and w.get("/api/work-days/").data == []
    assert w.post(f"/api/farms/{mine['farms']}/work/", {"date": DAY, "rows": []}, format="json").status_code == 403


def test_the_same_number_pays_and_saves_once(two):  # noqa: F811
    """The answer got lost and the person pressed Save again."""
    a, mine, _, _ = two
    r, farm = ram(a, mine), mine["farms"]
    day = {"date": DAY, "rows": [{"labourer": r, "days": 1}]}
    bill = {"date": DAY, "supplier": "Agrovet", "rows": [{"description": "Urea", "category": "fertilizer", "amount_npr": "500"}]}
    n = Expense.objects.count()

    def twice(url, body, key):
        first, again = (a.post(url, body, format="json", HTTP_IDEMPOTENCY_KEY=key) for _ in range(2))
        assert first.status_code in (200, 201) and again.data == {"detail": "Already saved."}

    twice(f"/api/farms/{farm}/work/", day, "w1")
    twice(f"/api/farms/{farm}/save-bill/", bill, "b1")
    assert Expense.objects.count() == n + 2
    pay = f"/api/labourers/{r}/pay/"
    # A refused payment does not use up its number.
    assert a.post(pay, {"amount_npr": "900"}, format="json", HTTP_IDEMPOTENCY_KEY="p1").status_code == 400
    twice(pay, {"amount_npr": "300"}, "p1")
    assert owed(a, r) == 500
    assert a.post(pay, {"amount_npr": "300"}, format="json", HTTP_IDEMPOTENCY_KEY="p2").status_code == 200 and owed(a, r) == 200  # a real second payment
    assert a.post(pay, {"amount_npr": "1"}, format="json", HTTP_IDEMPOTENCY_KEY="x" * 65).status_code == 400


def test_copilot_knows_who_is_owed(two):  # noqa: F811
    from copilot import agent
    from copilot.models import Conversation
    from copilot.tools import FarmTools

    a, mine, _, _ = two
    r = ram(a, mine)
    work(a, mine, [{"labourer": r, "days": 1.5}])
    send(a, f"/api/labourers/{r}/pay/", 200, amount_npr="200")
    farm, sita = Farm.objects.get(id=mine["farms"]), get_user_model().objects.get(username="sita")
    out = FarmTools(sita, farm, "owner").run("money_owed", {})
    assert out["workers"][-1] == {"name": "Ram", "day_wage": 800, "days_worked": 1.5, "wages_not_paid": 1000}
    assert "Ram" not in [s["name"] for s in out["shops_and_others"]]  # wages are not counted as a shop too
    assert "error" in FarmTools(sita, farm, "worker").run("money_owed", {})
    for q in ("How much do I owe in wages?", "ज्याला कति तिर्न बाँकी छ?"):  # without AI as well
        text = agent.answer_offline(Conversation(farm=farm, user=sita), FarmTools(sita, farm, "owner"), q)
        assert "Ram (wages): Rs 1,000" in text, text


def test_copilot_and_analytics_say_the_same_profit(two):  # noqa: F811
    from copilot.tools import FarmTools

    a, mine, _, _ = two
    f = mine["farms"]
    work(a, mine, [{"labourer": ram(a, mine), "days": 2}])  # belongs to no crop
    send(a, "/api/other-income/", farm=f, date=DAY, kind="subsidy", amount_npr="5000")
    said = FarmTools(get_user_model().objects.get(username="sita"), Farm.objects.get(id=f), "owner").run("crop_profitability", {})["whole_farm"]
    assert said["costs_that_belong_to_no_crop"] >= 1600 and said["subsidies_and_other_income"] >= 5000
    assert abs(said["total_profit"] - a.get(f"/api/farms/{f}/analytics/").data["kpis"]["profit"]) < 0.01
