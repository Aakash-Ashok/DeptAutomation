from django.core.management.base import BaseCommand

from notifications.services import run_all_alerts


class Command(BaseCommand):
    help = "Send low-attendance and missed-assignment alerts. Schedule this daily (cron / Task Scheduler)."

    def handle(self, *args, **options):
        result = run_all_alerts()
        self.stdout.write(self.style.SUCCESS(f"Alerts sent: {result}"))
