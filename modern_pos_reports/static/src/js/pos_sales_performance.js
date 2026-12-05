/** @odoo-module **/
import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class Q9PosSalesPerformance extends Component {
    static template = "modern_pos_reports.Dashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        const now = new Date();

        const today = [
            now.getFullYear(),
            String(now.getMonth() + 1).padStart(2, "0"),
            String(now.getDate()).padStart(2, "0"),
        ].join("-");

        this.state = proxy({
            loading: true,
            exporting: false,
            activeTab: "summary",

            date_from: today,
            date_to: today,

            config_id: "",
            salesman_id: "",
            delivery_man_id: "",

            options: {
                configs: [],
                salesmen: [],
                delivery_men: [],
            },

            data: null,
        });

        onWillStart(async () => {
            try {
                this.state.options = await this.orm.call(
                    "pos.sales.performance.report",
                    "get_filter_options",
                    []
                );

                await this.refresh();

            } catch (error) {
                console.error(
                    "Q9SPORT initialization error:",
                    error
                );

                this.notification.add(
                    error.data?.message ||
                    error.message ||
                    "Unable to initialize POS Sales Report.",
                    { type: "danger" }
                );

                this.state.loading = false;
            }
        });
    }

    // =====================================================
    // FILTERS
    // =====================================================

    get filters() {
        return {
            date_from: this.state.date_from,
            date_to: this.state.date_to,

            config_id: this.state.config_id || false,
            salesman_id: this.state.salesman_id || false,
            delivery_man_id: this.state.delivery_man_id || false,
        };
    }

    // =====================================================
    // REFRESH DASHBOARD
    // =====================================================

    async refresh() {
        if (
            this.state.date_from &&
            this.state.date_to &&
            this.state.date_from > this.state.date_to
        ) {
            this.notification.add(
                "The end date cannot be earlier than the start date.",
                { type: "warning" }
            );
            return;
        }

        this.state.loading = true;

        try {
            const result = await this.orm.call(
                "pos.sales.performance.report",
                "get_dashboard_data",
                [this.filters]
            );

            console.log(
                "Q9SPORT POS Report Filters:",
                this.filters
            );

            console.log(
                "Q9SPORT POS Report Data:",
                result
            );

            this.state.data = result || null;

            if (result?.diagnostics) {
                console.log(
                    "Q9SPORT Matching POS Orders:",
                    result.diagnostics.orders_count
                );
            }

            if (!result) {
                this.notification.add(
                    "The POS report returned no data.",
                    { type: "warning" }
                );
            }

        } catch (error) {
            console.error(
                "Q9SPORT POS Report Error:",
                error
            );

            this.notification.add(
                error.data?.message ||
                error.message ||
                "Unable to load POS report.",
                { type: "danger" }
            );

        } finally {
            this.state.loading = false;
        }
    }

    // =====================================================
    // PDF EXPORT
    // =====================================================

    async exportPdf() {
        this.state.exporting = true;

        try {
            const action = await this.orm.call(
                "pos.sales.performance.report",
                "action_export_pdf",
                [this.filters]
            );

            await this.action.doAction(action);

        } catch (error) {
            console.error(
                "Q9SPORT PDF Export Error:",
                error
            );

            this.notification.add(
                error.data?.message ||
                error.message ||
                "PDF export failed.",
                { type: "danger" }
            );

        } finally {
            this.state.exporting = false;
        }
    }

    // =====================================================
    // EXCEL EXPORT
    // =====================================================

    async exportXlsx() {
        this.state.exporting = true;

        try {
            const action = await this.orm.call(
                "pos.sales.performance.report",
                "action_export_xlsx",
                [this.filters]
            );

            await this.action.doAction(action);

        } catch (error) {
            console.error(
                "Q9SPORT Excel Export Error:",
                error
            );

            this.notification.add(
                error.data?.message ||
                error.message ||
                "Excel export failed.",
                { type: "danger" }
            );

        } finally {
            this.state.exporting = false;
        }
    }

    // =====================================================
    // TABS
    // =====================================================

    setTab(tab) {
        this.state.activeTab = tab;
    }

    // =====================================================
    // HOURLY CHART
    // =====================================================

    get maxHourlySales() {
        const values = (
            this.state.data?.hourly || []
        ).map((row) => Number(row.sales || 0));

        return Math.max(...values, 1);
    }

    barWidth(value) {
        return `${Math.max(
            0,
            (Number(value || 0) / this.maxHourlySales) * 100
        )}%`;
    }

    // =====================================================
    // LINE CHART ENGINE
    // =====================================================

    linePoints(rows, field = "sales") {
        if (!Array.isArray(rows) || !rows.length) {
            return "";
        }

        const values = rows.map((row) => {
            return Math.max(
                0,
                Number(row[field] || 0)
            );
        });

        const maxValue = Math.max(...values, 1);

        const width = 640;
        const height = 220;

        const paddingX = 12;
        const paddingTop = 16;
        const paddingBottom = 18;

        const usableWidth = width - (paddingX * 2);
        const usableHeight = height - paddingTop - paddingBottom;

        if (values.length === 1) {
            const y = height - paddingBottom -
                (values[0] / maxValue) * usableHeight;

            return `${width / 2},${y}`;
        }

        return values.map((value, index) => {
            const x = paddingX +
                (index / (values.length - 1)) * usableWidth;

            const y = height - paddingBottom -
                (value / maxValue) * usableHeight;

            return `${x.toFixed(2)},${y.toFixed(2)}`;
        }).join(" ");
    }

    // =====================================================
    // CHART MAXIMUMS
    // =====================================================

    maxValue(rows, field = "sales") {
        if (!Array.isArray(rows) || !rows.length) {
            return 1;
        }

        return Math.max(
            ...rows.map((row) => Number(row[field] || 0)),
            1
        );
    }

    // =====================================================
    // DISPLAY HELPERS
    // =====================================================

    get dailyTrendCount() {
        return this.state.data?.daily_trends?.length || 0;
    }

    get topSalesman() {
        return this.state.data?.best_salesman || {
            name: "No Salesman",
            sales_label: "0.00",
            transactions: 0,
        };
    }

    get topCustomer() {
        return this.state.data?.top_customers?.[0] || null;
    }

    get hasDailyTrend() {
        return this.dailyTrendCount > 0;
    }
}

registry.category("actions").add(
    "modern_pos_reports.dashboard",
    Q9PosSalesPerformance
);
