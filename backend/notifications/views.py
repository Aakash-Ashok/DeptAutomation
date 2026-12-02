from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHODOrTeacher

from .models import Notification
from .services import run_all_alerts


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "type", "message", "read", "created_at"]
        read_only_fields = ["id", "type", "message", "created_at"]


class NotificationViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.query_params.get("unread") == "1":
            qs = qs.filter(read=False)
        return qs[:100] if self.action == "list" else qs

    @action(detail=False, methods=["post"])
    def mark_all_read(self, request):
        Notification.objects.filter(user=request.user, read=False).update(read=True)
        return Response({"detail": "ok"})

    @action(detail=False, methods=["get"])
    def unread_count(self, request):
        return Response({"count": Notification.objects.filter(user=request.user, read=False).count()})


class RunAlertsView(APIView):
    """Manually trigger the smart alerts (they also run via `manage.py run_alerts`)."""

    permission_classes = [IsHODOrTeacher]

    def post(self, request):
        return Response(run_all_alerts())
