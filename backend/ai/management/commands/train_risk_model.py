from django.core.management.base import BaseCommand

from ai.risk import train


class Command(BaseCommand):
    help = "Train the at-risk prediction model on synthetic data and save it to ai/ml_models/."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, **opts):
        metrics = train(seed=opts["seed"])
        self.stdout.write(self.style.SUCCESS(f"Risk model trained: {metrics}"))
