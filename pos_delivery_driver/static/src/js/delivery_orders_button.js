/** @odoo-module **/
import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { patch } from "@web/core/utils/patch";
import { Component, useState, onMounted, onWillUnmount } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

// =====================================================
// Q9SPORT CONFIGURATION
// =====================================================

const DELIVERY_PRODUCT_ID = 38;
const DELIVERY_PRODUCT_BARCODE = "10002";
const SERVER_BATCH_SIZE = 100;
const LONG_PRESS_DELAY = 650;

// =====================================================
// Q9SPORT FILTERS
// =====================================================

const Q9_FILTER_ALL = "Q9_ALL";
const Q9_FILTER_INVOICED_NOT_PAID = "Q9_INVOICED_NOT_PAID";
const Q9_FILTER_INVOICED_PAID = "Q9_INVOICED_PAID";
const Q9_FILTER_ONGOING = "Q9_ONGOING";
const Q9_FILTER_CANCELLED = "CANCELLED";

const Q9_FILTER_OPTIONS = [
    [Q9_FILTER_ALL, { text: "📚 🗄️ All", indented: false }],
    [Q9_FILTER_INVOICED_NOT_PAID, { text: "🧾 Invoiced - Not Paid", indented: false }],
    [Q9_FILTER_INVOICED_PAID, { text: "✅ Invoiced - Paid", indented: false }],
    [Q9_FILTER_ONGOING, { text: "📝 Ongoing / Draft", indented: false }],
    [Q9_FILTER_CANCELLED, { text: "🚫 Cancelled", indented: false }],
];

const Q9_FILTER_KEYS = new Set(
    Q9_FILTER_OPTIONS.map(([key]) => key)
);

// =====================================================
// DISCOUNT POPUP
// =====================================================

class Q9DiscountPopup extends Component {
    static template = "pos_delivery_driver.Q9DiscountPopup";
    static components = { Dialog };

    setup() {
        this.state = useState({
            scope: "line",
            type: "percent",
            value: "",
        });
    }

    get selectedLine() {
        return this.props.order?.get_selected_orderline();
    }

    get selectedLines() {
        if (this.state.scope === "line") {
            return this.selectedLine ? [this.selectedLine] : [];
        }

        return (this.props.order?.get_orderlines() || []).filter(
            (line) => !line.is_reward_line
        );
    }

    get subtotal() {
        return this.selectedLines.reduce((sum, line) => {
            return sum + Math.max(
                0,
                Number(line.get_price_with_tax() || 0)
            );
        }, 0);
    }

    get discountPreview() {
        const value = Math.max(0, Number(this.state.value || 0));

        if (this.state.type === "percent") {
            return this.subtotal * Math.min(value, 100) / 100;
        }

        return Math.min(value, this.subtotal);
    }

    onValueChange(event) {
        let value = String(event.target.value || "");
        value = value.replace(/[^0-9.]/g, "");

        const parts = value.split(".");
        if (parts.length > 2) {
            value = parts[0] + "." + parts.slice(1).join("");
        }

        this.state.value = value;
    }

    selectScope(scope) {
        this.state.scope = scope;
    }

    selectType(type) {
        this.state.type = type;
    }

    applyDiscount() {
        const order = this.props.order;
        const lines = this.selectedLines;
        const value = Number(this.state.value);

        if (!order || !lines.length) {
            this.env.services.notification.add(
                "Please select a product first.",
                { type: "warning" }
            );
            return;
        }

        if (!Number.isFinite(value) || value <= 0) {
            this.env.services.notification.add(
                "Enter a valid discount value.",
                { type: "warning" }
            );
            return;
        }

        const subtotal = this.subtotal;

        if (subtotal <= 0) {
            this.env.services.notification.add(
                "There is no amount available for discount.",
                { type: "warning" }
            );
            return;
        }

        if (this.state.type === "percent" && value > 100) {
            this.env.services.notification.add(
                "Discount percentage cannot exceed 100%.",
                { type: "warning" }
            );
            return;
        }

        if (this.state.type === "amount" && value > subtotal) {
            this.env.services.notification.add(
                "Discount cannot exceed the selected amount.",
                { type: "warning" }
            );
            return;
        }

        const discountRate = this.state.type === "percent"
            ? value
            : (value / subtotal) * 100;

        for (const line of lines) {
            const oldDiscount = Number(line.get_discount() || 0);

            const combinedDiscount =
                100 - (
                    (100 - oldDiscount) *
                    (100 - discountRate) / 100
                );

            line.set_discount(
                Math.max(0, Math.min(100, combinedDiscount))
            );
        }

        this.env.services.notification.add(
            "Discount applied successfully.",
            { type: "success" }
        );

        this.props.close();
    }

    cancel() {
        this.props.close();
    }
}

// =====================================================
// LONG PRESS DISCOUNT
// =====================================================

let q9LongPressTimer = null;
let q9LongPressTriggered = false;
let q9ActiveProductScreen = null;

function isDiscountButton(element) {
    const button = element?.closest?.(
        'button, [role="button"], .numpad button'
    );

    if (!button) {
        return false;
    }

    const mode = (
        button.getAttribute("data-mode") ||
        button.dataset?.mode ||
        button.getAttribute("data-value") ||
        ""
    ).toLowerCase();

    const label = (
        button.innerText ||
        button.textContent ||
        button.getAttribute("aria-label") ||
        button.getAttribute("title") ||
        ""
    ).trim().toLowerCase();

    return (
        mode === "discount" ||
        mode === "disc" ||
        label.includes("%") ||
        label.includes("٪") ||
        label.includes("disc") ||
        label.includes("discount") ||
        label.includes("خصم")
    );
}

function openQ9DiscountPopup(screen) {
    const order = screen?.pos?.getOrder();

    if (!order) {
        screen?.env.services.notification.add(
            "لا يوجد طلب حالي",
            { type: "warning" }
        );
        return;
    }

    if (!order.get_selected_orderline()) {
        screen.env.services.notification.add(
            "حدد المنتج أولاً",
            { type: "warning" }
        );
        return;
    }

    screen.env.services.dialog.add(Q9DiscountPopup, {
        order,
    });
}

function onQ9PointerDown(event) {
    if (!q9ActiveProductScreen) {
        return;
    }

    if (event.pointerType === "mouse" && event.button !== 0) {
        return;
    }

    if (!isDiscountButton(event.target)) {
        return;
    }

    clearTimeout(q9LongPressTimer);
    q9LongPressTriggered = false;

    const screen = q9ActiveProductScreen;

    q9LongPressTimer = setTimeout(() => {
        if (
            !q9ActiveProductScreen ||
            q9ActiveProductScreen !== screen
        ) {
            return;
        }

        q9LongPressTriggered = true;
        openQ9DiscountPopup(screen);
    }, LONG_PRESS_DELAY);
}

function onQ9PointerEnd() {
    clearTimeout(q9LongPressTimer);
    q9LongPressTimer = null;
}

function onQ9DiscountClick(event) {
    if (!q9LongPressTriggered) {
        return;
    }

    if (!isDiscountButton(event.target)) {
        return;
    }

    event.preventDefault();
    event.stopPropagation();
    event.stopImmediatePropagation();

    q9LongPressTriggered = false;
}

function installQ9LongPress() {
    document.removeEventListener("pointerdown", onQ9PointerDown, true);
    document.removeEventListener("pointerup", onQ9PointerEnd, true);
    document.removeEventListener("pointercancel", onQ9PointerEnd, true);
    document.removeEventListener("click", onQ9DiscountClick, true);

    document.addEventListener("pointerdown", onQ9PointerDown, true);
    document.addEventListener("pointerup", onQ9PointerEnd, true);
    document.addEventListener("pointercancel", onQ9PointerEnd, true);
    document.addEventListener("click", onQ9DiscountClick, true);
}

function uninstallQ9LongPress() {
    clearTimeout(q9LongPressTimer);
    q9LongPressTimer = null;

    document.removeEventListener("pointerdown", onQ9PointerDown, true);
    document.removeEventListener("pointerup", onQ9PointerEnd, true);
    document.removeEventListener("pointercancel", onQ9PointerEnd, true);
    document.removeEventListener("click", onQ9DiscountClick, true);

    q9ActiveProductScreen = null;
    q9LongPressTriggered = false;
}

// =====================================================
// DELIVERY ORDER DETECTION
// =====================================================

function isDeliveryOrder(order) {
    const lines = order?.lines || [];

    return lines.some((line) => {
        const product = line.product_id || line.product || null;

        return (
            Number(product?.id) === DELIVERY_PRODUCT_ID ||
            String(product?.barcode || "") === DELIVERY_PRODUCT_BARCODE
        );
    });
}

// =====================================================
// ORDER STATUS
// =====================================================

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
    return (
        isInvoicedOrder(order) &&
        getInvoicePaymentState(order) === "paid"
    );
}

function isInvoicedAndNotPaid(order) {
    return (
        isInvoicedOrder(order) &&
        ["not_paid", "partial", "in_payment"].includes(
            getInvoicePaymentState(order)
        )
    );
}

function isOngoingOrder(order) {
    return (
        !isPaidOrder(order) &&
        !isCancelledOrder(order) &&
        !isInvoicedOrder(order)
    );
}

// =====================================================
// ORDER COLLECTION
// =====================================================

function getAllOrders(pos) {
    const model = pos?.models?.["pos.order"];

    if (!model) {
        return [];
    }

    if (typeof model.getAll === "function") {
        return [...model.getAll()];
    }

    if (Array.isArray(model.records)) {
        return [...model.records];
    }

    if (Array.isArray(model.models)) {
        return [...model.models];
    }

    if (typeof model[Symbol.iterator] === "function") {
        return [...model];
    }

    return [];
}

// =====================================================
// SORTING
// =====================================================

function getDateValue(value) {
    if (!value) {
        return 0;
    }

    if (typeof value.toMillis === "function") {
        return value.toMillis();
    }

    if (typeof value.toJSDate === "function") {
        return value.toJSDate().getTime();
    }

    if (typeof value.ts === "number") {
        return value.ts;
    }

    const timestamp = new Date(value).getTime();

    return Number.isFinite(timestamp) ? timestamp : 0;
}

function sortNewestFirst(orders) {
    return orders.sort((a, b) => {
        const dateDifference =
            getDateValue(b.date_order) - getDateValue(a.date_order);

        if (dateDifference !== 0) {
            return dateDifference;
        }

        const nameA =
            parseInt(String(a.pos_reference || "").replace(/\D/g, "")) || 0;

        const nameB =
            parseInt(String(b.pos_reference || "").replace(/\D/g, "")) || 0;

        return nameB - nameA;
    });
}

// =====================================================
// NAVBAR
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

    onClearProductSearch() {
        this.pos.searchProductWord = "";

        if (this.inputRef) {
            const input = this.inputRef();
            if (input) {
                input.focus();
            }
        }
    },

    async onCancelCurrentOrder() {
        const order = this.pos.getOrder();

        if (!order) {
            this.env.services.notification.add(
                "لا يوجد طلب حالي لإلغائه",
                { type: "warning" }
            );
            return;
        }

        if (order.finalized) {
            this.env.services.notification.add(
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

            this.env.services.notification.add(
                "تعذر إلغاء الطلب الحالي",
                { type: "danger" }
            );
        }
    },
});

// =====================================================
// PRODUCT SCREEN
// =====================================================

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);

        onMounted(() => {
            q9ActiveProductScreen = this;
            installQ9LongPress();
        });

        onWillUnmount(() => {
            if (q9ActiveProductScreen === this) {
                uninstallQ9LongPress();
            }
        });
    },
});

// =====================================================
// ORDER SUMMARY - REMOVE ORDER LINE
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
// TICKET SCREEN
// =====================================================

patch(TicketScreen.prototype, {

    setup() {
        super.setup(...arguments);

        const isQ9Mode =
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode;

        if (isQ9Mode) {
            this.state.filter = Q9_FILTER_ALL;
            this.state.page = 1;
        }
    },

    _getFilterOptions() {
        const isQ9Mode =
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode;

        if (!isQ9Mode) {
            return super._getFilterOptions(...arguments);
        }

        return new Map(Q9_FILTER_OPTIONS);
    },

    async onFilterSelected(selectedFilter) {
        const isQ9Mode =
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode;

        if (!isQ9Mode) {
            return super.onFilterSelected(...arguments);
        }

        this.state.filter = Q9_FILTER_KEYS.has(selectedFilter)
            ? selectedFilter
            : Q9_FILTER_ALL;

        this.state.page = 1;

        const screenState = this.pos.screenState.ticketScreen;

        screenState.totalCount = 0;
        screenState.offsetByDomain = {};

        await this._updateSyncedOrders();

        this.updateOrderTimers();
    },

    onClearTicketSearch() {
        if (this.state.search) {
            this.state.search.searchTerm = "";
            this.state.search.partnerId = null;
        }

        this.state.page = 1;
    },

    async _loadQ9ServerOrders(stateFilter) {
        const configId = this.pos.config.id;
        const allIds = new Set();

        let offset = 0;
        let totalCount = 0;

        do {
            const result = await this.pos.data.call(
                "pos.order",
                "search_order_ids",
                [],
                {
                    config_id: configId,
                    domain: [],
                    limit: SERVER_BATCH_SIZE,
                    offset,
                    state_filter: stateFilter,
                }
            );

            const ordersInfo = result?.ordersInfo || [];

            totalCount = Number(result?.totalCount || 0);

            if (!ordersInfo.length) {
                break;
            }

            for (const info of ordersInfo) {
                if (info?.[0]) {
                    allIds.add(info[0]);
                }
            }

            offset += ordersInfo.length;

        } while (offset < totalCount);

        const ids = [...allIds];

        for (
            let index = 0;
            index < ids.length;
            index += SERVER_BATCH_SIZE
        ) {
            const batch = ids.slice(index, index + SERVER_BATCH_SIZE);

            if (batch.length) {
                await this.pos.data.loadServerOrders([
                    ["id", "in", batch],
                ]);
            }
        }
    },

    async _updateSyncedOrders() {
        const isQ9Mode =
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode;

        if (!isQ9Mode) {
            return super._updateSyncedOrders(...arguments);
        }

        const filter = Q9_FILTER_KEYS.has(this.state.filter)
            ? this.state.filter
            : Q9_FILTER_ALL;

        try {
            if (filter === Q9_FILTER_ALL) {
                await this._loadQ9ServerOrders("paid");
                await this._loadQ9ServerOrders("cancelled");
            } else if (
                filter === Q9_FILTER_INVOICED_PAID ||
                filter === Q9_FILTER_INVOICED_NOT_PAID
            ) {
                await this._loadQ9ServerOrders("paid");
            } else if (filter === Q9_FILTER_CANCELLED) {
                await this._loadQ9ServerOrders("cancelled");
            }
        } catch (error) {
            console.error(
                "Q9SPORT: Unable to load server orders",
                error
            );

            this.env.services.notification.add(
                "تعذر تحميل الأوردرات من السيرفر",
                { type: "warning" }
            );
        }
    },

    getFilteredOrderList() {
        const isQ9Mode =
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode;

        if (!isQ9Mode) {
            return super.getFilteredOrderList(...arguments);
        }

        const filter = Q9_FILTER_KEYS.has(this.state.filter)
            ? this.state.filter
            : Q9_FILTER_ALL;

        let orders = getAllOrders(this.pos);

        if (this.pos.deliveryOrdersMode) {
            orders = orders.filter(isDeliveryOrder);
        }

        if (filter === Q9_FILTER_INVOICED_NOT_PAID) {
            orders = orders.filter(isInvoicedAndNotPaid);
        } else if (filter === Q9_FILTER_INVOICED_PAID) {
            orders = orders.filter(isInvoicedAndPaid);
        } else if (filter === Q9_FILTER_ONGOING) {
            orders = orders.filter(isOngoingOrder);
        } else if (filter === Q9_FILTER_CANCELLED) {
            orders = orders.filter(isCancelledOrder);
        }

        const searchTerm =
            this.state.search?.searchTerm?.trim().toLowerCase();

        if (searchTerm) {
            const searchFields = this._getSearchFields();
            const field = searchFields?.[this.state.search.fieldName];

            if (field?.repr) {
                orders = orders.filter((order) =>
                    String(field.repr(order) || "")
                        .toLowerCase()
                        .includes(searchTerm)
                );
            }
        }

        if (
            this.state.search?.partnerId &&
            this.state.search.fieldName === "PARTNER"
        ) {
            orders = orders.filter(
                (order) =>
                    order.partner_id?.id === this.state.search.partnerId
            );
        }

        if (this.state.selectedPreset) {
            orders = orders.filter(
                (order) =>
                    order.preset_id?.id === this.state.selectedPreset.id
            );
        }

        this.pos.screenState.ticketScreen.totalCount = orders.length;

        sortNewestFirst(orders);

        const page = Math.max(1, Number(this.state.page || 1));
        const pageSize = Math.max(1, Number(this.state.nbrByPage || 30));

        return orders.slice(
            (page - 1) * pageSize,
            page * pageSize
        );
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

        if (!Number.isInteger(orderId) || orderId <= 0) {
            this.env.services.notification.add(
                "This order has not been saved or processed yet.",
                { type: "warning" }
            );
            return;
        }

        window.open(
            `/web#id=${orderId}&model=pos.order&view_type=form`,
            "_blank"
        );
    },
});
