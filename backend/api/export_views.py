import csv
import logging

from django.http import HttpResponse, JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from api.permissions import IsSuperUser
from registry.models import EXPORT_REGISTRY
from services.export_service import get_export_data, export_to_excel

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([IsSuperUser])  # exports customer, order and payment data
def export_data(request, model_name):
    config = EXPORT_REGISTRY.get(model_name)
    if not config:
        return Response({"error": f"Model '{model_name}' not found in registry."}, status=400)

    export_format = request.query_params.get("format", "xlsx").lower()
    try:
        queryset = config["model"].objects.all()
        # Pass request to get absolute URLs automatically via Serializer context
        fields, data_list = get_export_data(queryset, config["serializer"], request=request)

        if export_format == "json":
            response = JsonResponse(data_list, safe=False)
            response["Content-Disposition"] = f'attachment; filename="{model_name}.json"'
            return response

        if export_format == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = f'attachment; filename="{model_name}.csv"'
            writer = csv.DictWriter(response, fieldnames=fields)
            writer.writeheader()
            writer.writerows(data_list)
            return response

        # Default to XLSX
        wb = export_to_excel(fields, data_list, sheet_name=model_name)
        response = HttpResponse(
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = f'attachment; filename="{model_name}.xlsx"'
        wb.save(response)
        return response

    except Exception:
        logger.exception("Export failed", extra={"model": model_name, "format": export_format})
        return Response({"error": "Internal server error during export"}, status=500)
