/** @odoo-module **/
import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";
import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { patch } from "@web/core/utils/patch";

const DELIVERY_PRODUCT_ID = 38;
const DELIVERY_PRODUCT_BARCODE = "10002";

const Q9_FILTER_ALL = "Q9_ALL";
const Q9_FILTER_PAID = "Q9_PAID_NOT_INVOICED";
const Q9_FILTER_INVOICED_NOT_PAID = "Q9_INVOICED_NOT_PAID";
const Q9_FILTER_INVOICED_PAID = "Q9_INVOICED_PAID";
const Q9_FILTER_CANCELLED = "CANCELLED";
const Q9_FILTER_ONGOING = "Q9_ONGOING";

function isDeliveryOrder(order) {
    const lines = order?.lines || [];

    return lines.some((line) => {
        const product = line.product_id;

        return (
            product?.id === DELIVERY_PRODUCT_ID ||
            product?.barcode === DELIVERY_PRODUCT_BARCODE
        );
    });
}

function isPaidOrder(order) {
    return order?.state === "paid" || order?.state === "done";
}

function isCancelledOrder(order) {
    return order?.state === "cancel";
}

function getInvoicePaymentState(order) {
    return (
        order?.account_move_payment_state ||
        order?.account_move?.payment_state ||
        order?.invoice_payment_state ||
        false
    );
}

function isInvoicedOrder(order) {
    return Boolean(
        order?.invoiceName ||
        order?.account_move ||
        order?.account_move_payment_state ||
        order?.invoice_payment_state
    );
}

function isInvoicedAndPaid(order) {
    return isInvoicedOrder(order) && getInvoicePaymentState(order) === "paid";
}

function isInvoicedAndNotPaid(order) {
    const paymentState = getInvoicePaymentState(order);
    return (
        isInvoicedOrder(order) &&
        ["not_paid", "partial", "in_payment"].includes(paymentState)
    );
}

function toOrderArray(source) {
    if (!source) return [];
    if (Array.isArray(source)) return [...source];
    if (source instanceof Map) return [...source.values()];
    if (Array.isArray(source.records)) return [...source.records];
    if (Array.isArray(source.models)) return [...source.models];
    if (typeof source.getAll === "function") {
        const records = source.getAll();
        if (Array.isArray(records)) return [...records];
    }
    if (typeof source[Symbol.iterator] === "function") {
        try { return [...source]; } catch { return []; }
    }
    return [];
}

// =====================================================
// NAVBAR - DELIVERY + CURRENT ORDER ACTIONS
// =====================================================

patch(Navbar.prototype, {
    onDeliveryOrdersClick() {
        this.pos.allOrdersMode = false;
        this.pos.deliveryOrdersMode = true;
        this.pos.navigate("TicketScreen");
    },

    onAllOrdersClick() {
        this.pos.deliveryOrdersMode = false;
        this.pos.allOrdersMode = true;
        this.pos.navigate("TicketScreen");
    },

    onTicketButtonClick() {
        this.pos.deliveryOrdersMode = false;
        this.pos.allOrdersMode = false;
        return super.onTicketButtonClick(...arguments);
    },

    onClickRegister() {
        this.pos.deliveryOrdersMode = false;
        this.pos.allOrdersMode = false;
        return super.onClickRegister(...arguments);
    },

    // CLEAR PRODUCT SEARCH
    onClearProductSearch() {
        this.pos.searchProductWord = "";

        if (this.inputRef) {
            const input = this.inputRef();

            if (input) {
                input.focus();
            }
        }
    },

    // CANCEL CURRENT ACTIVE ORDER
    async onCancelCurrentOrder() {
        const order = this.pos.getOrder();

        if (!order) {
            this.notification.add("لا يوجد طلب حالي لإلغائه", {
                type: "warning",
            });
            return;
        }

        if (order.finalized) {
            this.notification.add(
                "لا يمكن إلغاء طلب مدفوع أو مغلق من هنا",
                { type: "warning" }
            );
            return;
        }

        try {
            await this.pos.onDeleteOrder(order);
        } catch (error) {
            console.error(
                "Q9SPORT: Current order cancellation failed",
                error
            );

            this.notification.add("تعذر إلغاء الطلب الحالي", {
                type: "danger",
            });
        }
    },
});

// =====================================================
// ORDER SUMMARY - DELETE INDIVIDUAL PRODUCT LINE
// =====================================================

patch(OrderSummary.prototype, {
    onRemoveOrderLine(line) {
        const order = this.currentOrder;

        if (!order || !line) {
            return;
        }

        try {
            order.assertEditable();

            const targetLine = line.combo_parent_id || line;

            order.removeOrderline(targetLine);
            this.numberBuffer.reset();
        } catch (error) {
            console.error(
                "Q9SPORT: Unable to remove order line",
                error
            );

            this.env.services.notification.add(
                "لا يمكن حذف هذا المنتج",
                { type: "warning" }
            );
        }
    },
});

// =====================================================
// TICKET SCREEN - ONLINE ORDERS + ALL ORDERS + FOUR FILTERS
// =====================================================

patch(TicketScreen.prototype, {
    _getFilterOptions() {
        if (!this.pos.deliveryOrdersMode && !this.pos.allOrdersMode) {
            return super._getFilterOptions(...arguments);
        }

        return new Map([
            [Q9_FILTER_ALL, { text: "🌐 All", indented: false }],
            [Q9_FILTER_PAID, { text: "💳 Paid - Not Invoiced", indented: false }],
            [Q9_FILTER_INVOICED_NOT_PAID, { text: "🧾 Invoiced - Not Paid", indented: false }],
            [Q9_FILTER_INVOICED_PAID, { text: "✅ Invoiced - Paid", indented: false }],
            [Q9_FILTER_CANCELLED, { text: "🚫 Cancelled", indented: false }],
            [Q9_FILTER_ONGOING, { text: "📝 Ongoing / Draft", indented: false }],
        ]);
    },

    onMounted() {
        const options = this._getFilterOptions();

        if (
            options instanceof Map &&
            options.size &&
            !options.has(this.state.filter)
        ) {
            this.state.filter =
                this.pos.deliveryOrdersMode || this.pos.allOrdersMode
                    ? Q9_FILTER_ALL
                    : options.keys().next().value;
        }

        return super.onMounted(...arguments);
    },

    onClearTicketSearch() {
        if (this.state.search) {
            this.state.search.searchTerm = "";
            this.state.search.partnerId = null;
        }
        this.state.page = 1;
    },

    getFilteredOrderList() {
        if (!this.pos.deliveryOrdersMode && !this.pos.allOrdersMode) {
            return super.getFilteredOrderList(...arguments);
        }

        const filterOptions = this._getFilterOptions();

        const filter = filterOptions.has(this.state.filter)
            ? this.state.filter
            : Q9_FILTER_ALL;

        const availableOrders = toOrderArray(this.pos.models?.["pos.order"]);
        let orders = this.pos.deliveryOrdersMode
            ? availableOrders.filter(isDeliveryOrder)
            : [...availableOrders];

        if (filter === Q9_FILTER_PAID) {
            orders = orders.filter(
                (order) =>
                    isPaidOrder(order) &&
                    !isInvoicedOrder(order)
            );
        } else if (filter === Q9_FILTER_INVOICED_NOT_PAID) {
            orders = orders.filter(isInvoicedAndNotPaid);
        } else if (filter === Q9_FILTER_INVOICED_PAID) {
            orders = orders.filter(isInvoicedAndPaid);
        } else if (filter === Q9_FILTER_CANCELLED) {
            orders = orders.filter(isCancelledOrder);
        } else if (filter === Q9_FILTER_ONGOING) {
            orders = orders.filter(
                (order) =>
                    !isPaidOrder(order) &&
                    !isCancelledOrder(order)
            );
        }

        if (this.state.search?.searchTerm) {
            const searchFields = this._getSearchFields();
            const field = searchFields[this.state.search.fieldName];

            if (field?.repr) {
                const term =
                    this.state.search.searchTerm.toLowerCase();

                orders = orders.filter((order) =>
                    String(field.repr(order) || "")
                        .toLowerCase()
                        .includes(term)
                );
            }
        }

        if (
            this.state.search?.partnerId &&
            this.state.search.fieldName === "PARTNER"
        ) {
            orders = orders.filter(
                (order) =>
                    order.partner_id?.id ===
                    this.state.search.partnerId
            );
        }

        if (this.state.selectedPreset) {
            orders = orders.filter(
                (order) =>
                    order.preset_id?.id ===
                    this.state.selectedPreset.id
            );
        }

        orders.sort((a, b) => {
            const dateA = a.date_order;
            const dateB = b.date_order;

            if (dateA && dateB) {
                const valueA =
                    typeof dateA.toMillis === "function"
                        ? dateA.toMillis()
                        : new Date(dateA).getTime();

                const valueB =
                    typeof dateB.toMillis === "function"
                        ? dateB.toMillis()
                        : new Date(dateB).getTime();

                if (
                    Number.isFinite(valueA) &&
                    Number.isFinite(valueB) &&
                    valueA !== valueB
                ) {
                    return valueB - valueA;
                }
            }

            const nameA =
                parseInt(
                    String(a.pos_reference || "").replace(/\D/g, "")
                ) || 0;

            const nameB =
                parseInt(
                    String(b.pos_reference || "").replace(/\D/g, "")
                ) || 0;

            return nameB - nameA;
        });

        const ticketScreenState =
            this.pos.screenState?.ticketScreen;

        if (ticketScreenState) {
            ticketScreenState.totalCount = orders.length;
        }

        const page = Math.max(1, this.state.page || 1);
        const pageSize = this.state.nbrByPage || orders.length || 1;

        return orders.slice(
            (page - 1) * pageSize,
            page * pageSize
        );
    },

    async _updateSyncedOrders() {
        if (!this.pos.deliveryOrdersMode && !this.pos.allOrdersMode) {
            return super._updateSyncedOrders(...arguments);
        }

        const originalFilter = this.state.filter;

        if ([Q9_FILTER_PAID, Q9_FILTER_INVOICED_NOT_PAID, Q9_FILTER_INVOICED_PAID].includes(originalFilter)) {
            this.state.filter = "SYNCED";

            try {
                await super._updateSyncedOrders(...arguments);
            } finally {
                this.state.filter = originalFilter;
            }

            return;
        }

        if (originalFilter === Q9_FILTER_CANCELLED) {
            this.state.filter = "CANCELLED";

            try {
                await super._updateSyncedOrders(...arguments);
            } finally {
                this.state.filter = originalFilter;
            }

            return;
        }

        if (originalFilter === Q9_FILTER_ALL) {
            try {
                this.state.filter = "SYNCED";
                await super._updateSyncedOrders(...arguments);

                this.state.filter = "CANCELLED";
                await super._updateSyncedOrders(...arguments);
            } finally {
                this.state.filter = originalFilter;
            }

            return;
        }
    },

    onOpenDeliveryOrderBackend(order) {
        if (!order) {
            this.env.services.notification.add(
                "لم يتم تحديد الأوردر",
                { type: "warning" }
            );
            return;
        }

        const orderId = Number(order.id);

        if (
            !Number.isInteger(orderId) ||
            orderId <= 0
        ) {
            this.env.services.notification.add(
                "This order has not been saved or processed yet.",
                { type: "warning" }
            );
            return;
        }

        const url =
            `/web#id=${orderId}&model=pos.order&view_type=form`;

        window.open(url, "_blank");
    },
});

// =====================================================
// Q9SPORT - DISCOUNT BUTTON ON EVERY ORDER LINE
// =====================================================

function q9GetOrderLines(order) {
    if (!order) return [];
    if (typeof order.get_orderlines === "function") {
        return order.get_orderlines();
    }
    if (typeof order.getOrderlines === "function") {
        return order.getOrderlines();
    }
    return Array.isArray(order.lines) ? order.lines : [];
}

function q9GetLineBase(line) {
    const quantity = Number(
        typeof line.get_quantity === "function"
            ? line.get_quantity()
            : line.qty ?? line.quantity ?? 1
    );
    const unitPrice = Number(
        typeof line.get_unit_price === "function"
            ? line.get_unit_price()
            : line.price_unit ?? line.price ?? 0
    );
    return Math.max(0, quantity * unitPrice);
}

export class Q9DiscountPopup extends Component {
    static template = "pos_delivery_driver.Q9DiscountPopup";
    static components = { Dialog };

    setup() {
        this.state = useState({
            scope: "line",
            discountType: "percent",
            value: "",
        });
        this.notification = useService("notification");
    }

    onValueInput(event) {
        this.state.value = event.target.value;
    }

    setScope(scope) {
        this.state.scope = scope;
    }

    setDiscountType(type) {
        this.state.discountType = type;
    }

    close() {
        this.props.close();
    }

    applyDiscount() {
        const amount = Number(String(this.state.value).replace(",", "."));
        if (!Number.isFinite(amount) || amount <= 0) {
            this.notification.add("أدخل قيمة خصم صحيحة أكبر من صفر", {
                type: "warning",
            });
            return;
        }

        const order = this.props.order;
        const selectedLine = this.props.line;
        const lines = this.state.scope === "order"
            ? q9GetOrderLines(order)
            : [selectedLine];

        const applicableLines = lines.filter((line) =>
            line &&
            typeof line.set_discount === "function" &&
            !line.is_reward_line &&
            q9GetLineBase(line) > 0
        );

        if (!applicableLines.length) {
            this.notification.add("لا يوجد منتج صالح لتطبيق الخصم عليه", {
                type: "warning",
            });
            return;
        }

        const baseTotal = applicableLines.reduce(
            (total, line) => total + q9GetLineBase(line),
            0
        );

        let discountPercent = amount;
        if (this.state.discountType === "amount") {
            if (amount >= baseTotal) {
                this.notification.add(
                    "قيمة الخصم يجب أن تكون أقل من إجمالي المنتجات المحددة",
                    { type: "warning" }
                );
                return;
            }
            discountPercent = (amount / baseTotal) * 100;
        }

        if (discountPercent > 100) {
            this.notification.add("نسبة الخصم لا يمكن أن تتجاوز 100%", {
                type: "warning",
            });
            return;
        }

        try {
            for (const line of applicableLines) {
                line.set_discount(discountPercent);
            }
            this.notification.add(
                this.state.scope === "order"
                    ? "تم تطبيق الخصم على الطلب بالكامل"
                    : "تم تطبيق الخصم على المنتج المحدد",
                { type: "success" }
            );
            this.close();
        } catch (error) {
            console.error("Q9SPORT: Discount application failed", error);
            this.notification.add("تعذر تطبيق الخصم على الطلب", {
                type: "danger",
            });
        }
    }
}

patch(Orderline.prototype, {
    setup() {
        super.setup(...arguments);
        this.q9Pos = usePos();
        this.q9Dialog = useService("dialog");
    },

    openQ9Discount() {
        const line = this.props.line;
        const order =
            line?.order_id ||
            this.q9Pos.get_order?.() ||
            this.q9Pos.getOrder?.();

        if (!line || !order) {
            this.env.services.notification.add(
                "حدد منتجًا من الطلب أولًا",
                { type: "warning" }
            );
            return;
        }

        this.q9Dialog.add(Q9DiscountPopup, { line, order });
    },
});
