/** @odoo-module **/

import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class Q9WarehousePortal extends Component {
    static template = "q9sport_warehouse_control.WarehousePortal";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({
            loading: true,
            busy: false,
            employees: [],
            employeeId: "",
            pin: "",
            token: "",
            employeeName: "",
            isAdmin: false,
            dashboard: null,
            error: "",
        });
        onWillStart(async () => {
            try {
                const result = await this.orm.call("q9.warehouse.portal", "get_bootstrap", []);
                this.state.employees = result.employees || [];
                this.state.isAdmin = !!result.is_admin;
                if (result.is_admin) {
                    this.state.employeeName = "Administrator — All Warehouses";
                    this.state.dashboard = result.dashboard;
                }
            } catch (error) {
                this.state.error = this.errorMessage(error, "Unable to load warehouse data.");
            } finally {
                this.state.loading = false;
            }
        });
    }

    errorMessage(error, fallback) {
        return error && error.data && error.data.message || error && error.message || fallback;
    }


    openEmployeeLogin() {
        this.state.dashboard = null;
        this.state.error = "";
        this.state.employeeId = "";
        this.state.pin = "";
    }

    async login() {
        if (!this.state.employeeId || !this.state.pin || this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            const result = await this.orm.call("q9.warehouse.portal", "authenticate_employee", [
                Number(this.state.employeeId), this.state.pin,
            ]);
            this.state.token = result.token;
            this.state.employeeName = result.employee_name;
            this.state.dashboard = result.dashboard;
            this.state.pin = "";
        } catch (error) {
            this.state.error = this.errorMessage(error, "Employee or PIN is incorrect.");
        } finally {
            this.state.busy = false;
        }
    }

    async refresh() {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            this.state.dashboard = await this.orm.call(
                "q9.warehouse.portal", "get_dashboard", [this.state.token]
            );
        } catch (error) {
            this.state.error = this.errorMessage(error, "Unable to refresh warehouse data.");
            if (!this.state.isAdmin) await this.logout(false);
        } finally {
            this.state.busy = false;
        }
    }

    async approveTransfer(pickingId) {
        if (!this.state.token || this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            await this.orm.call("q9.warehouse.portal", "acknowledge_transfer", [
                this.state.token, pickingId,
            ]);
            this.notification.add("Transfer receipt approved and recorded.", { type: "success" });
            this.state.dashboard = await this.orm.call(
                "q9.warehouse.portal", "get_dashboard", [this.state.token]
            );
        } catch (error) {
            this.state.error = this.errorMessage(error, "Could not approve this transfer.");
        } finally {
            this.state.busy = false;
        }
    }

    async logout(showMessage = false) {
        if (this.state.token) {
            try {
                await this.orm.call("q9.warehouse.portal", "logout_employee", [this.state.token]);
            } catch (_) {
                // Local logout must still complete if the server session has expired.
            }
        }
        this.state.token = "";
        this.state.employeeName = "";
        this.state.dashboard = null;
        this.state.employeeId = "";
        this.state.pin = "";
        this.state.error = "";
        if (showMessage) this.notification.add("Signed out.", { type: "info" });
    }

    formatDate(value) {
        return value ? value.replace("T", " ").slice(0, 16) : "—";
    }
}

registry.category("actions").add("q9sport_warehouse_control.portal", Q9WarehousePortal);
