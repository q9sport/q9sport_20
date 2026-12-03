/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";

const DELIVERY_PRODUCT_ID = 38;
const DELIVERY_PRODUCT_BARCODE = "10002";

const DELIVERY_REQUIRED_MESSAGE =
    "🚨 DANGER 🚨\n\n" +
    "⛔ PAYMENT REFUSED!\n\n" +
    "Delivery Product Required!\n\n" +
    "⚠️ Payment cannot be processed. Please add the Delivery product before proceeding with Online Payment.";

function hasDeliveryProduct(order) {
    if (!order) {
        return false;
    }

    return (order.lines || []).some((line) => {
        const product = line.product_id;

        return (
            product &&
            (
                Number(product.id) === DELIVERY_PRODUCT_ID ||
                String(product.barcode || "").trim() === DELIVERY_PRODUCT_BARCODE
            )
        );
    });
}

function requiresDelivery(paymentMethod) {
    if (!paymentMethod) {
        return false;
    }

    const name = String(paymentMethod.name || "").trim().toLowerCase();

    const isCustomerPayment =
        paymentMethod.type === "pay_later" ||
        name.includes("customer payment") ||
        name.includes("customer account") ||
        name.includes("customer_account") ||
        name.includes("حساب العميل") ||
        name.includes("دفع العميل");

    const isOnlinePayment =
        name.includes("online") ||
        Boolean(paymentMethod.payment_provider) ||
        Boolean(paymentMethod.payment_interface) ||
        Boolean(paymentMethod.useBankQrCode);

    return isCustomerPayment || isOnlinePayment;
}

patch(PosStore.prototype, {
    async validateOrder(args = {}) {
        const order = this.getOrder();

        if (order && !hasDeliveryProduct(order)) {
            const paymentLines = order.payment_ids || [];

            const restrictedPayment = paymentLines.some((line) =>
                requiresDelivery(line.payment_method_id)
            );

            if (restrictedPayment) {
                window.alert(DELIVERY_REQUIRED_MESSAGE);
                return false;
            }
        }

        return await super.validateOrder(...arguments);
    },
});

patch(PaymentScreen.prototype, {
    /**
     * Payment methods having a non-zero payment line.
     */
    getQ9SelectedPaymentMethodIds() {
        return new Set(
            this.paymentLines
                .filter(
                    (line) =>
                        line.payment_method_id &&
                        Number(line.getAmount()) !== 0
                )
                .map((line) => line.payment_method_id.id)
        );
    },

    /**
     * XML uses this method to apply the selected CSS class.
     */
    isQ9PaymentMethodSelected(paymentMethod) {
        if (!paymentMethod) {
            return false;
        }

        return this.getQ9SelectedPaymentMethodIds().has(
            paymentMethod.id
        );
    },

    /**
     * Combine amounts belonging to the same payment method.
     */
    getSplitAmount(paymentMethod) {
        const amount = this.paymentLines
            .filter(
                (line) =>
                    line.payment_method_id.id === paymentMethod.id
            )
            .reduce(
                (sum, line) =>
                    sum + (Number(line.getAmount()) || 0),
                0
            );

        return amount ? String(amount) : "";
    },

    /**
     * Only completed native payment lines count as Paid.
     */
    getSplitPaidTotal() {
        return this.currentOrder.amountPaid || 0;
    },

    /**
     * Update a native POS payment line from the textbox.
     */
    async setSplitAmount(paymentMethod, event) {
        const input = event.currentTarget;
        const rawValue = String(input.value ?? "").trim();

        const lines = this.paymentLines.filter(
            (line) =>
                line.payment_method_id.id === paymentMethod.id
        );

        let line = lines[0];

        if (!rawValue) {
            for (const oldLine of lines) {
                this.deletePaymentLine(oldLine.uuid);
            }
            return;
        }

        let amount = Number(rawValue);

        if (!Number.isFinite(amount) || amount < 0) {
            input.value = this.getSplitAmount(paymentMethod);

            this.notification.add(
                "Enter a valid non-negative amount.",
                { type: "warning" }
            );
            return;
        }

        const order = this.currentOrder;
        const currency = order.currency;

        amount = currency.round(amount);

        const allocatedByOthers = this.paymentLines
            .filter(
                (paymentLine) =>
                    paymentLine.payment_method_id.id !== paymentMethod.id
            )
            .reduce(
                (sum, paymentLine) =>
                    sum + (Number(paymentLine.getAmount()) || 0),
                0
            );

        const maximum = Math.max(
            0,
            currency.round(order.totalDue - allocatedByOthers)
        );

        if (amount > maximum) {
            amount = maximum;
            input.value = String(amount || "");

            this.notification.add(
                "The amount cannot exceed the remaining unallocated balance.",
                { type: "warning" }
            );
        }

        // Remove duplicate legacy payment lines.
        for (const duplicate of lines.slice(1)) {
            this.deletePaymentLine(duplicate.uuid);
        }

        // Never create a zero payment line.
        if (amount <= 0 || maximum <= 0) {
            if (line) {
                this.deletePaymentLine(line.uuid);
            }

            input.value = "";
            return;
        }

        if (!line) {
            await this.addNewPaymentLine(paymentMethod);

            line = this.paymentLines.find(
                (paymentLine) =>
                    paymentLine.payment_method_id.id === paymentMethod.id
            );
        }

        if (!line) {
            input.value = "";

            this.notification.add(
                "Odoo could not create a payment line for this method. Please try again.",
                { type: "warning" }
            );
            return;
        }

        line.setAmount(amount);
        input.value = String(amount);
    },
});
