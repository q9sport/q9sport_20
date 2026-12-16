/** @odoo-module **/
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { proxy, onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";


function getQ9CashierState(pos) {
    if (!pos.q9CashierState) {
        pos.q9CashierState = proxy({
            employees: [],
            loading: true,
            saving: false,
            selections: {},
        });
    }

    return pos.q9CashierState;
}


function getCashierId(value) {
    if (Array.isArray(value)) {
        return value[0] || "";
    }

    if (value && typeof value === "object") {
        return value.id || "";
    }

    return value || "";
}


function getSelectedCashierId(pos, order) {
    if (!order) {
        return "";
    }

    const state = getQ9CashierState(pos);
    const uuid = String(order.uuid || "");

    if (
        Object.prototype.hasOwnProperty.call(
            state.selections,
            uuid
        )
    ) {
        return String(state.selections[uuid] || "");
    }

    return String(
        getCashierId(order.pos_cashier_employee_id) || ""
    );
}


function getQ9ErrorMessage(error) {
    return (
        error?.data?.message ||
        error?.data?.arguments?.[0] ||
        error?.message ||
        "Unknown server error"
    );
}


async function saveQ9Cashier(orm, pos, order, cashierId) {
    if (!order) {
        throw new Error("No active POS order.");
    }

    const orderUUID = String(order.uuid || "").trim();

    if (!orderUUID) {
        throw new Error("Order UUID is missing.");
    }

    await pos.syncAllOrders({
        orders: [order],
        throw: true,
    });

    const result = await orm.call(
        "pos.order",
        "set_pos_cashier_from_ui",
        [orderUUID, Number(cashierId)]
    );

    if (result !== true) {
        throw new Error("Cashier assignment was not confirmed.");
    }

    return orderUUID;
}


patch(ControlButtons.prototype, {
    setup() {
        super.setup(...arguments);

        this.pos = usePos();
        this.q9CashierOrm = useService("orm");
        this.q9CashierNotification = useService("notification");
        this.q9CashierState = getQ9CashierState(this.pos);

        onMounted(() => {
            void this.loadQ9Cashiers();
        });
    },


    async loadQ9Cashiers() {
        const configId = Number(this.pos?.config?.id || 0);

        if (!configId) {
            this.q9CashierState.loading = false;
            return;
        }

        this.q9CashierState.loading = true;

        try {
            const employees = await this.q9CashierOrm.call(
                "pos.order",
                "get_active_pos_cashiers",
                [configId]
            );

            this.q9CashierState.employees = Array.isArray(employees)
                ? employees
                : [];

        } catch (error) {
            console.error(
                "Q9SPORT: Could not load cashiers",
                error
            );

            this.q9CashierNotification.add(
                "Unable to load cashiers.",
                { type: "danger" }
            );

        } finally {
            this.q9CashierState.loading = false;
        }
    },


    getQ9SelectedCashierId() {
        return getSelectedCashierId(
            this.pos,
            this.pos?.getOrder?.()
        );
    },


    async onQ9CashierChange(event) {
        const order = this.pos?.getOrder?.();

        if (
            !order ||
            order.finalized ||
            this.q9CashierState.saving
        ) {
            return;
        }

        const orderUUID = String(order.uuid || "");
        const cashierId = Number(event?.target?.value || 0);

        if (!orderUUID) {
            return;
        }

        const previousSelection = getSelectedCashierId(
            this.pos,
            order
        );

        const previousCashierId =
            order.pos_cashier_employee_id || false;

        const previousCashierName =
            order.pos_cashier_employee_name || "";

        const previousEmployeeId =
            order.employee_id || false;

        // SELECT CASHIER: clear the cashier from the backend.
        if (!cashierId) {
            this.q9CashierState.saving = true;

            try {
                const result = await this.q9CashierOrm.call(
                    "pos.order",
                    "set_pos_cashier_from_ui",
                    [orderUUID, false]
                );

                if (result !== true) {
                    throw new Error(
                        "Backend did not confirm cashier removal."
                    );
                }

                // Clear local selection only after backend success.
                this.q9CashierState.selections[orderUUID] = "";

                order.pos_cashier_employee_id = false;
                order.pos_cashier_employee_name = "";
                order.employee_id = false;

                console.log(
                    "Q9SPORT: Cashier cleared",
                    { orderUUID }
                );

            } catch (error) {
                console.error(
                    "Q9SPORT: Failed to clear cashier",
                    error
                );

                this.q9CashierNotification.add(
                    `Could not clear cashier: ${getQ9ErrorMessage(error)}`,
                    { type: "danger" }
                );

            } finally {
                this.q9CashierState.saving = false;
            }

            return;
        }

        const cashier = this.q9CashierState.employees.find(
            employee => Number(employee.id) === cashierId
        );

        if (!cashier) {
            return;
        }

        this.q9CashierState.saving = true;

        // Update local order immediately.
        this.q9CashierState.selections[orderUUID] =
            String(cashier.id);

        order.pos_cashier_employee_id = cashier.id;
        order.pos_cashier_employee_name = cashier.name;
        order.employee_id = cashier.id;

        try {
            await saveQ9Cashier(
                this.q9CashierOrm,
                this.pos,
                order,
                cashier.id
            );

            // Restore local values after synchronization.
            order.pos_cashier_employee_id = cashier.id;
            order.pos_cashier_employee_name = cashier.name;
            order.employee_id = cashier.id;

            this.q9CashierState.selections[orderUUID] =
                String(cashier.id);

            console.log("Q9SPORT: Cashier saved", {
                orderUUID,
                cashierId: cashier.id,
                cashierName: cashier.name,
            });

        } catch (error) {
            order.pos_cashier_employee_id =
                previousCashierId;

            order.pos_cashier_employee_name =
                previousCashierName;

            order.employee_id =
                previousEmployeeId;

            this.q9CashierState.selections[orderUUID] =
                String(previousSelection || "");

            console.error(
                "Q9SPORT: Cashier save failed",
                error
            );

            this.q9CashierNotification.add(
                `Cashier was not saved: ${getQ9ErrorMessage(error)}`,
                { type: "danger" }
            );

        } finally {
            this.q9CashierState.saving = false;
        }
    },
});


patch(PaymentScreen.prototype, {
    setup() {
        super.setup(...arguments);

        this.pos = usePos();
        this.q9CashierOrm = useService("orm");
        this.q9CashierNotification = useService("notification");
    },


    async validateOrder() {
        const order = this.pos?.getOrder?.();

        if (!order) {
            return;
        }

        const cashierId = Number(
            getSelectedCashierId(this.pos, order) || 0
        );

        if (!cashierId) {
            this.q9CashierNotification.add(
                "Select a cashier before payment.",
                { type: "warning" }
            );
            return;
        }

        try {
            await saveQ9Cashier(
                this.q9CashierOrm,
                this.pos,
                order,
                cashierId
            );

        } catch (error) {
            this.q9CashierNotification.add(
                `Payment stopped: ${getQ9ErrorMessage(error)}`,
                { type: "danger" }
            );
            return;
        }

        return super.validateOrder(...arguments);
    },
});
