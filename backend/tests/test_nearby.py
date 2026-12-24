"""Disease warnings between farms of one district: only for who joins, and never who it was."""
import datetime as dt

from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import AuditLog, Organization
from farms.models import Farm
from vision.models import Inspection

from .test_advisor import cycle, photo
from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops, register  # noqa: F401
from .test_tenants import send


def joined(name, district="Banke", share=True):
    c = register(name, f"{name} business")
    org = c.get("/api/organizations/").data[0]["id"]
    farm = Farm.objects.get(id=send(c, "/api/farms/", organization=org, name=f"{name} farm", district=district)["id"])
    if share:
        assert c.patch(f"/api/organizations/{org}/", {"share_diseases": True}, format="json").status_code == 200
    return c, farm


def seen(c, farm):
    return c.get(f"/api/farms/{farm.id}/nearby-diseases/").data["rows"]


def test_a_warning_needs_two_other_joined_businesses_of_the_district(crops):  # noqa: F811
    me, mine = joined("sita")
    _, f1 = joined("one")
    _, far = joined("far", district="Kaski")
    _, shy = joined("shy", share=False)
    cycle(mine)
    photo(mine), photo(f1), photo(f1), photo(far), photo(shy)
    assert seen(me, mine) == []  # one business is not enough, however many photos
    _, f2 = joined("two", district="banke")
    p = photo(f2)
    assert seen(me, mine) == [{"crop": "Potato", "disease": "Late blight", "farms": 2}]
    text = str(me.get(f"/api/farms/{mine.id}/nearby-diseases/").data)
    assert "one" not in text and "two farm" not in text
    for change in ({"feedback": "wrong"}, {"feedback": "", "status": "uncertain"},
                   {"status": "confident", "created_at": timezone.now() - dt.timedelta(days=15)}):
        Inspection.objects.filter(id=p.id).update(**change)
        assert seen(me, mine) == [], change


def test_the_advisor_warns_only_who_grows_the_crop_and_does_not_have_it_yet(crops):  # noqa: F811
    me, mine = joined("sita")
    for n in ("one", "two"):
        photo(joined(n)[1])

    def warned():
        return [s["params"] for s in me.get(f"/api/farms/{mine.id}/advisor/").data["signals"] if s["code"] == "nearby_disease"]

    assert warned() == []
    cycle(mine)
    assert warned() == [{"crop": "Potato", "disease": "Late blight", "farms": 2}]
    photo(mine)
    assert warned() == []


def test_who_leaves_sees_nothing_and_only_the_owner_decides(crops):  # noqa: F811
    me, mine = joined("sita")
    for n in ("one", "two"):
        photo(joined(n)[1])
    assert seen(me, mine)
    org = mine.organization_id
    manager = register("gita", "Other")
    Organization.objects.get(id=org).memberships.create(user=get_user_model().objects.get(username="gita"), role="manager")
    assert manager.patch(f"/api/organizations/{org}/", {"share_diseases": False}, format="json").status_code == 403
    me.patch(f"/api/organizations/{org}/", {"share_diseases": False}, format="json")
    assert seen(me, mine) == []
    assert [a.summary for a in AuditLog.objects.filter(organization=org, model="Organization").order_by("id")][-2:] == [
        "Joined the disease warnings of the district", "Left the disease warnings of the district"]
