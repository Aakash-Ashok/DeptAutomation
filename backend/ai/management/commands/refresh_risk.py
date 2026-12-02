from django.core.management.base import BaseCommand

from accounts.models import User
from ai.risk import refresh_predictions
from notifications.services import notify_high_risk


class Command(BaseCommand):
    help = "Recompute risk predictions for every active student and send high-risk alerts."

    def handle(self, *args, **opts):
        preds = refresh_predictions(User.objects.filter(role="STUDENT", is_active=True))
        sent = notify_high_risk([p for p in preds if p.subject_id])
        self.stdout.write(self.style.SUCCESS(f"{len(preds)} predictions updated, {sent} high-risk alerts sent."))
