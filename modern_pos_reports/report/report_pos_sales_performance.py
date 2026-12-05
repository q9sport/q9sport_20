from odoo import api, models


class ReportPosSalesPerformance(models.AbstractModel):
    _name = "report.modern_pos_reports.report_pos_sales_performance_document"
    _description = "Q9 POS Sales Performance PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        return {"doc_ids": docids, "doc_model": "pos.sales.performance.report", "report_data": (data or {}).get("report_data", {})}
