/** @odoo-module **/
import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { patch } from "@web/core/utils/patch";

// =====================================================
// Q9SPORT CONFIGURATION
// =====================================================

const DELIVERY_PRODUCT_ID = 38;
const DELIVERY_PRODUCT_BARCODE = "10002";

// =====================================================
// Q9SPORT FILTERS
// =====================================================

const Q9_FILTER_ALL = "Q9_ALL";
const Q9_FILTER_INVOICED_NOT_PAID = "Q9_INVOICED_NOT_PAID";
const Q9_FILTER_INVOICED_PAID = "Q9_INVOICED_PAID";
const Q9_FILTER_ONGOING = "Q9_ONGOING";
const Q9_FILTER_CANCELLED = "CANCELLED";

const Q9_FILTER_OPTIONS = [
    [
        Q9_FILTER_ALL,
        { text: "📚 🗄️ All", indented: false },
    ],
    [
        Q9_FILTER_INVOICED_NOT_PAID,
        { text: "🧾 Invoiced - Not Paid", indented: false },
    ],
    [
        Q9_FILTER_INVOICED_PAID,
        { text: "✅ Invoiced - Paid", indented: false },
    ],
    [
        Q9_FILTER_ONGOING,
        { text: "📝 Ongoing / Draft", indented: false },
    ],
    [
        Q9_FILTER_CANCELLED,
        { text: "🚫 Cancelled", indented: false },
    ],
];

const Q9_FILTER_KEYS = new Set(
    Q9_FILTER_OPTIONS.map(([key]) => key)
);

const SERVER_BATCH_SIZE = 100;

// =====================================================
// DELIVERY ORDER DETECTION
// =====================================================

function isDeliveryOrder(order) {
    const lines = order?.lines || [];

    return lines.some((line) => {
        const product =
            line.product_id ||
            line.product ||
            null;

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
    return (
        order?.state === "paid" ||
        order?.state === "done"
    );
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
            getDateValue(b.date_order) -
            getDateValue(a.date_order);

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

            const targetLine =
                line.combo_parent_id || line;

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

    // -------------------------------------------------
    // INITIALIZATION
    // -------------------------------------------------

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

    // -------------------------------------------------
    // FILTER OPTIONS
    // -------------------------------------------------

    _getFilterOptions() {
        const isQ9Mode =
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode;

        if (!isQ9Mode) {
            return super._getFilterOptions(...arguments);
        }

        return new Map(Q9_FILTER_OPTIONS);
    },

    // -------------------------------------------------
    // FILTER SELECTION
    // -------------------------------------------------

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

    // -------------------------------------------------
    // CLEAR SEARCH
    // -------------------------------------------------

    onClearTicketSearch() {
        if (this.state.search) {
            this.state.search.searchTerm = "";
            this.state.search.partnerId = null;
        }

        this.state.page = 1;
    },

    // -------------------------------------------------
    // LOAD ALL SERVER ORDERS
    //
    // Load paid and cancelled orders from backend.
    // Active/draft orders are already maintained locally.
    // -------------------------------------------------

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
                    offset: offset,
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

        } while (
            offset < totalCount
        );

        const ids = [...allIds];

        // Load in smaller batches to avoid oversized RPC requests.

        for (
            let index = 0;
            index < ids.length;
            index += SERVER_BATCH_SIZE
        ) {
            const batch = ids.slice(
                index,
                index + SERVER_BATCH_SIZE
            );

            if (batch.length) {
                await this.pos.data.loadServerOrders([
                    ["id", "in", batch],
                ]);
            }
        }
    },

    // -------------------------------------------------
    // REFRESH SERVER ORDERS
    // -------------------------------------------------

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
            // ALL:
            // Fetch both paid and cancelled orders.

            if (filter === Q9_FILTER_ALL) {
                await this._loadQ9ServerOrders("paid");
                await this._loadQ9ServerOrders("cancelled");
            }

            // INVOICED FILTERS:
            // Invoices belong to paid/done POS orders.

            else if (
                filter === Q9_FILTER_INVOICED_PAID ||
                filter === Q9_FILTER_INVOICED_NOT_PAID
            ) {
                await this._loadQ9ServerOrders("paid");
            }

            // CANCELLED

            else if (filter === Q9_FILTER_CANCELLED) {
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

    // -------------------------------------------------
    // FILTERED ORDER LIST
    // -------------------------------------------------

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

        // Read the complete currently loaded model collection.

        let orders = getAllOrders(this.pos);

        // DELIVERY MODE:
        // Only orders containing delivery product.

        if (this.pos.deliveryOrdersMode) {
            orders = orders.filter(isDeliveryOrder);
        }

        // ALL:
        // No status restriction whatsoever.

        if (filter === Q9_FILTER_INVOICED_NOT_PAID) {
            orders = orders.filter(isInvoicedAndNotPaid);
        }

        else if (filter === Q9_FILTER_INVOICED_PAID) {
            orders = orders.filter(isInvoicedAndPaid);
        }

        else if (filter === Q9_FILTER_ONGOING) {
            orders = orders.filter(isOngoingOrder);
        }

        else if (filter === Q9_FILTER_CANCELLED) {
            orders = orders.filter(isCancelledOrder);
        }

        // SEARCH

        const searchTerm =
            this.state.search?.searchTerm?.trim().toLowerCase();

        if (searchTerm) {
            const searchFields = this._getSearchFields();

            const field =
                searchFields?.[this.state.search.fieldName];

            if (field?.repr) {
                orders = orders.filter((order) =>
                    String(field.repr(order) || "")
                        .toLowerCase()
                        .includes(searchTerm)
                );
            }
        }

        // CUSTOMER FILTER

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

        // PRESET FILTER

        if (this.state.selectedPreset) {
            orders = orders.filter(
                (order) =>
                    order.preset_id?.id ===
                    this.state.selectedPreset.id
            );
        }

        // TOTAL COUNT BEFORE PAGINATION

        this.pos.screenState.ticketScreen.totalCount =
            orders.length;

        // SORT

        sortNewestFirst(orders);

        // PAGINATION

        const page = Math.max(
            1,
            Number(this.state.page || 1)
        );

        const pageSize = Math.max(
            1,
            Number(this.state.nbrByPage || 30)
        );

        return orders.slice(
            (page - 1) * pageSize,
            page * pageSize
        );
    },

    // -------------------------------------------------
    // FOLLOW ORDER IN BACKEND
    // -------------------------------------------------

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
