import json

from django.core.cache import cache
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from . import push
from .models import Notification


def notify(users, code, *, key, params=None, level="blue", link="", organization=None, farm=None, editors_only=False):
    """Put a message in each person's bell. The same key is never sent to a person twice."""
    old = set(Notification.objects.filter(user__in=users, key=key[:160]).values_list("user_id", flat=True))
    users = [u for u in users if u.id not in old]
    params = json.loads(json.dumps(params or {}, cls=DjangoJSONEncoder))
    Notification.objects.bulk_create([
        Notification(user=u, code=code, key=key[:160], params=params, level=level, link=link, farm=farm,
                     organization=organization or (farm.organization if farm else None), editors_only=editors_only)
        for u in users], ignore_conflicts=True)
    push.tell(users, code, level, link, farm)


BELL_LEVELS = {"red", "amber", "green"}
SYNC_EVERY_S = 3 * 3600


def signal_key(farm, s):
    """The same problem is told at most once a week."""
    year, week, _ = timezone.localdate().isocalendar()
    return f"farm:{farm.id}:{s['code']}:{s['subject']}:{year}-{week}"


def send_signals(farm, base):
    """Put a farm's signals in the bell of each member who may see them."""
    from .signals import for_member

    for m in farm.organization.memberships.select_related("user"):
        signals = [s for s in for_member(farm, base, m.user, m.role) if s["level"] in BELL_LEVELS]
        # Most were told before, so ask once instead of once for each signal.
        told = set(Notification.objects.filter(user=m.user, key__in=[signal_key(farm, s)[:160] for s in signals]).values_list("key", flat=True))
        for s in signals:
            if signal_key(farm, s)[:160] not in told:
                notify([m.user], s["code"], key=signal_key(farm, s), params=s["params"], level=s["level"],
                       link=f"/farms/{farm.id}{s['link']}", farm=farm, editors_only=s["money"])


def send_plan_notices(org):
    """Tell the owners a week before their plan ends, and when it has ended."""
    sub = getattr(org, "subscription", None)
    if sub is None or sub.ends_on is None:
        return
    left = (sub.ends_on - timezone.localdate()).days
    if -7 <= left <= 7:
        code = "plan_ended" if left < 0 else "plan_ending"
        users = [m.user for m in org.memberships.filter(role="owner").select_related("user")]
        notify(users, code, key=f"{code}:{org.id}:{sub.ends_on}", level="amber", link=f"/billing/{org.id}", organization=org,
               params={"tier": sub.tier.name, "date": sub.ends_on, "org": org.name})


def sync(farm, base):
    """Called when someone opens the farm; does the work at most every three hours.
    `manage.py send_alerts` does it for every farm on a schedule."""
    if cache.add(f"alerts:{farm.id}", True, SYNC_EVERY_S):
        send_signals(farm, base)
        send_plan_notices(farm.organization)


def tell_editors(inspection):
    """A worker photographed a sick leaf: the owner and managers should hear it now, not tomorrow."""
    from .signals import _signal

    d, farm = inspection.disease, inspection.farm
    if inspection.status != "confident" or d is None or d.is_healthy or d.crop is None:
        return
    s = _signal("disease_found", "amber", "/vision", f"{d.crop.name}-{d.name}", crop=d.crop.name, disease=d.name)
    members = farm.organization.memberships.exclude(role="worker").exclude(user=inspection.created_by).select_related("user")
    notify([m.user for m in members], s["code"], key=signal_key(farm, s), params=s["params"], level=s["level"],
           link=f"/farms/{farm.id}{s['link']}", farm=farm)


def tell_assigned(task, by):
    """Tell someone that a task was given to them, unless they took it themselves."""
    if task.assigned_to_id and task.assigned_to_id != by.id and task.status != "done":
        notify([task.assigned_to], "task_assigned", key=f"task:{task.id}:{timezone.localdate()}", farm=task.farm,
               link=f"/farms/{task.farm_id}/tasks", params={"task_title": task.title, "date": task.due_date, "by": by.first_name or by.username})
