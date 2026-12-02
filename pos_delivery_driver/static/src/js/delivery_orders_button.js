/** @odoo-module **/
import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { Component } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

// =====================================================
// Q9SPORT CONFIGURATION
// =====================================================

const DELIVERY_PRODUCT_ID = 38;
const DELIVERY_PRODUCT_BARCODE = "10002";

const Q9_FILTER_ALL = "Q9_ALL";
const Q9_FILTER_PAID = "Q9_PAID_NOT_INVOICED";
const Q9_FILTER_INVOICED_NOT_PAID = "Q9_INVOICED_NOT_PAID";
const Q9_FILTER_INVOICED_PAID = "Q9_INVOICED_PAID";
const Q9_FILTER_CANCELLED = "CANCELLED";
const Q9_FILTER_ONGOING = "Q9_ONGOING";

let q9ActiveDiscountContext = null;

// =====================================================
// GENERAL HELPERS
// =====================================================

function q9GetRecordId(record) {
    return record?.id ?? record?.resId ?? record?.res_id ?? null;
}

function q9ToNumber(value) {
    if (value === null || value === undefined || value === "") {
        return 0;
    }

    const number = Number(value);
    return Number.isFinite(number) ? number : 0;
}

function toOrderArray(source) {
    if (!source) {
        return [];
    }

    if (Array.isArray(source)) {
        return [...source];
    }

    if (source instanceof Map) {
        return [...source.values()];
    }

    if (Array.isArray(source.records)) {
        return [...source.records];
    }

    if (Array.isArray(source.models)) {
        return [...source.models];
    }

    if (typeof source.getAll === "function") {
        try {
            const records = source.getAll();
            if (Array.isArray(records)) {
                return [...records];
            }
        } catch (error) {
            console.warn("Q9SPORT: Could not read records", error);
        }
    }

    if (typeof source[Symbol.iterator] === "function") {
        try {
            return [...source];
        } catch {
            return [];
        }
    }

    return [];
}

// =====================================================
// ORDER LINE HELPERS
// =====================================================

function q9GetOrderLines(order) {
    if (!order) {
        return [];
    }

    if (typeof order.get_orderlines === "function") {
        return toOrderArray(order.get_orderlines());
    }

    if (typeof order.getOrderlines === "function") {
        return toOrderArray(order.getOrderlines());
    }

    return toOrderArray(order.lines);
}

function q9GetLineQuantity(line) {
    let quantity;

    if (typeof line?.get_quantity === "function") {
        quantity = line.get_quantity();
    } else if (typeof line?.getQuantity === "function") {
        quantity = line.getQuantity();
    } else {
        quantity =
            line?.qty ??
            line?.quantity ??
            line?.product_uom_qty ??
            1;
    }

    return q9ToNumber(quantity);
}

function q9GetLineUnitPrice(line) {
    let price;

    if (typeof line?.get_unit_price === "function") {
        price = line.get_unit_price();
    } else if (typeof line?.getUnitPrice === "function") {
        price = line.getUnitPrice();
    } else {
        price =
            line?.price_unit ??
            line?.unit_price ??
            line?.price ??
            line?.lst_price ??
            0;
    }

    return q9ToNumber(price);
}

function q9GetLineBase(line) {
    if (!line) {
        return 0;
    }

    return Math.abs(
        q9GetLineQuantity(line) * q9GetLineUnitPrice(line)
    );
}

function q9IsRewardLine(line) {
    return Boolean(
        line?.is_reward_line ||
        line?.reward_id ||
        line?.is_reward
    );
}

function q9CanSetLineDiscount(line) {
    return Boolean(
        line &&
        (
            typeof line.set_discount === "function" ||
            typeof line.update === "function"
        )
    );
}

function q9SetLineDiscount(line, discountPercent) {
    if (typeof line.set_discount === "function") {
        line.set_discount(discountPercent);
        return;
    }

    if (typeof line.update === "function") {
        line.update({
            discount: discountPercent,
        });
        return;
    }

    throw new Error(
        "This order line does not expose a discount update method."
    );
}

function q9GetDiscountPercent(line) {
    return q9ToNumber(
        line?.discount ??
        line?.discount_percent ??
        line?.discount_rate ??
        0
    );
}

function q9GetCurrencySymbol(pos) {
    return (
        pos?.currency?.symbol ||
        pos?.currency?.name ||
        ""
    );
}

function q9FormatDiscountAmount(amount, pos) {
    const symbol = q9GetCurrencySymbol(pos);
    const formatted = q9ToNumber(amount).toFixed(2);

    return symbol
        ? `${formatted} ${symbol}`
        : formatted;
}

// =====================================================
// DELIVERY ORDER HELPERS
// =====================================================

function isDeliveryOrder(order) {
    const lines = q9GetOrderLines(order);

    return lines.some((line) => {
        const product =
            line?.product_id ||
            line?.product ||
            null;

        const productId = Number(
            typeof product === "object"
                ? product?.id
                : product
        );

        return (
            productId === DELIVERY_PRODUCT_ID ||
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
    return (
        isInvoicedOrder(order) &&
        getInvoicePaymentState(order) === "paid"
    );
}

function isInvoicedAndNotPaid(order) {
    const state = getInvoicePaymentState(order);

    return (
        isInvoicedOrder(order) &&
        ["not_paid", "partial", "in_payment"].includes(state)
    );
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
            this.notification.add(
                "There is no current order to cancel.",
                { type: "warning" }
            );
            return;
        }

        if (order.finalized) {
            this.notification.add(
                "A paid or closed order cannot be cancelled here.",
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

            this.notification.add(
                "Unable to cancel the current order.",
                { type: "danger" }
            );
        }
    },
});

// =====================================================
// ORDER SUMMARY
// DISCOUNT + REMOVE ORDER LINE
// =====================================================

patch(OrderSummary.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
    },

    getQ9DiscountAmountLabel(line) {
        if (!line) {
            return "";
        }

        const amount = q9ToNumber(line.q9_discount_amount);

        if (amount <= 0) {
            return "";
        }

        return (
            line.q9_discount_amount_label ||
            q9FormatDiscountAmount(amount, this.pos)
        );
    },

    openQ9Discount(line) {
        const order =
            this.pos?.getOrder?.() ||
            line?.order_id ||
            line?.order ||
            this.currentOrder ||
            null;

        if (!order || !line) {
            this.env.services.notification.add(
                "Please select a product first.",
                { type: "warning" }
            );

            console.error("Q9SPORT: Missing discount order or line", {
                order,
                line,
                pos: this.pos,
            });

            return;
        }

        if (order.finalized) {
            this.env.services.notification.add(
                "This order is already closed and cannot be modified.",
                { type: "warning" }
            );
            return;
        }

        try {
            q9ActiveDiscountContext = {
                order,
                line,
                pos: this.pos,
            };

            this.env.services.dialog.add(Q9DiscountPopup, {
                order,
                line,
                pos: this.pos,
            });
        } catch (error) {
            q9ActiveDiscountContext = null;

            console.error(
                "Q9SPORT: Unable to open discount popup",
                error
            );

            this.env.services.notification.add(
                "Unable to open the discount window.",
                { type: "danger" }
            );
        }
    },

    onRemoveOrderLine(line) {
        const order =
            this.pos?.getOrder?.() ||
            line?.order_id ||
            line?.order ||
            this.currentOrder ||
            null;

        if (!order || !line) {
            this.env.services.notification.add(
                "The selected product could not be found.",
                { type: "warning" }
            );
            return;
        }

        try {
            if (typeof order.assertEditable === "function") {
                order.assertEditable();
            }

            const targetLine = line.combo_parent_id || line;

            if (typeof order.removeOrderline !== "function") {
                throw new Error(
                    "Order removeOrderline method is unavailable"
                );
            }

            order.removeOrderline(targetLine);
            this.numberBuffer?.reset?.();

        } catch (error) {
            console.error(
                "Q9SPORT: Unable to remove order line",
                error
            );

            this.env.services.notification.add(
                "This product cannot be removed.",
                { type: "warning" }
            );
        }
    },
});

// =====================================================
// TICKET SCREEN
// =====================================================

patch(TicketScreen.prototype, {
    _getFilterOptions() {
        if (!this.pos.deliveryOrdersMode && !this.pos.allOrdersMode) {
            return super._getFilterOptions(...arguments);
        }

        return new Map([
            [
                Q9_FILTER_ALL,
                {
                    text: "🌐 All",
                    indented: false,
                },
            ],
            [
                Q9_FILTER_PAID,
                {
                    text: "💳 Paid - Not Invoiced",
                    indented: false,
                },
            ],
            [
                Q9_FILTER_INVOICED_NOT_PAID,
                {
                    text: "🧾 Invoiced - Not Paid",
                    indented: false,
                },
            ],
            [
                Q9_FILTER_INVOICED_PAID,
                {
                    text: "✅ Invoiced - Paid",
                    indented: false,
                },
            ],
            [
                Q9_FILTER_CANCELLED,
                {
                    text: "🚫 Cancelled",
                    indented: false,
                },
            ],
            [
                Q9_FILTER_ONGOING,
                {
                    text: "📝 Ongoing / Draft",
                    indented: false,
                },
            ],

            // Required by Odoo native synchronization.
            // _updateSyncedOrders temporarily switches to SYNCED.
            [
                "SYNCED",
                {
                    text: "💳 Paid Orders",
                    indented: false,
                },
            ],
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

        const availableOrders = toOrderArray(
            this.pos.models?.["pos.order"]
        );

        let orders = this.pos.deliveryOrdersMode
            ? availableOrders.filter(isDeliveryOrder)
            : [...availableOrders];

        if (filter === Q9_FILTER_PAID) {
            orders = orders.filter(
                (order) => isPaidOrder(order) && !isInvoicedOrder(order)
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
                const term = this.state.search.searchTerm.toLowerCase();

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
                    q9GetRecordId(order.partner_id) ===
                    this.state.search.partnerId
            );
        }

        if (this.state.selectedPreset) {
            orders = orders.filter(
                (order) =>
                    q9GetRecordId(order.preset_id) ===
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

        const screenState = this.pos.screenState?.ticketScreen;

        if (screenState) {
            screenState.totalCount = orders.length;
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

        if (
            [
                Q9_FILTER_PAID,
                Q9_FILTER_INVOICED_NOT_PAID,
                Q9_FILTER_INVOICED_PAID,
            ].includes(originalFilter)
        ) {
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
        }
    },

    onOpenDeliveryOrderBackend(order) {
        if (!order) {
            this.env.services.notification.add(
                "No order was selected.",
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

// =====================================================
// Q9SPORT DISCOUNT POPUP
// =====================================================

export class Q9DiscountPopup extends Component {
    static template = "pos_delivery_driver.Q9DiscountPopup";
    static components = { Dialog };

    setup() {
        super.setup?.(...arguments);

        this.q9Props = this.props || {};

        this.scope = "line";
        this.discountType = "percent";
        this.value = "";

        this.notification = useService("notification");

        const fallback = q9ActiveDiscountContext || {};

        this.q9Order =
            this.q9Props.order ||
            fallback.order ||
            null;

        this.q9Line =
            this.q9Props.line ||
            fallback.line ||
            null;

        this.q9Pos =
            this.q9Props.pos ||
            fallback.pos ||
            null;
    }

    getQ9Order() {
        return (
            this.q9Order ||
            this.q9Props?.order ||
            q9ActiveDiscountContext?.order ||
            this.q9Pos?.getOrder?.() ||
            null
        );
    }

    getQ9Line() {
        return (
            this.q9Line ||
            this.q9Props?.line ||
            q9ActiveDiscountContext?.line ||
            null
        );
    }

    onValueInput(event) {
        this.value = event?.target?.value ?? "";
    }

    setScope(scope, event) {
        if (!["line", "order"].includes(scope)) {
            return;
        }

        this.scope = scope;

        const container = event?.currentTarget?.closest(
            ".q9-discount-options"
        );

        if (container) {
            container
                .querySelectorAll(".q9-discount-option")
                .forEach((button) => {
                    button.classList.toggle(
                        "active",
                        button === event.currentTarget
                    );
                });
        }

        this.updateDiscountHint();
    }

    setDiscountType(type, event) {
        if (!["percent", "amount"].includes(type)) {
            return;
        }

        this.discountType = type;

        const container = event?.currentTarget?.closest(
            ".q9-discount-type"
        );

        if (container) {
            container
                .querySelectorAll("button")
                .forEach((button) => {
                    button.classList.toggle(
                        "active",
                        button === event.currentTarget
                    );
                });
        }
    }

    updateDiscountHint() {
        const hint = document.querySelector(
            ".q9-discount-popup .q9-discount-hint"
        );

        if (!hint) {
            return;
        }

        hint.textContent =
            this.scope === "line"
                ? "The discount will be applied to the selected product only."
                : "The discount will be distributed proportionally across eligible order products.";
    }

    close() {
        const closeDialog = this.q9Props?.close;

        if (typeof closeDialog === "function") {
            closeDialog();
        }

        q9ActiveDiscountContext = null;
    }

    applyDiscount() {
        try {
            const amount = q9ToNumber(
                String(this.value || "").replace(",", ".")
            );

            if (!Number.isFinite(amount) || amount <= 0) {
                this.notification.add(
                    "Enter a valid discount value greater than zero.",
                    { type: "warning" }
                );
                return;
            }

            const order = this.getQ9Order();
            const selectedLine = this.getQ9Line();

            if (!order) {
                console.error(
                    "Q9SPORT: Discount popup has no valid order.",
                    {
                        props: this.q9Props,
                        context: q9ActiveDiscountContext,
                    }
                );

                this.notification.add(
                    "The current order could not be found. Please reopen the discount window.",
                    { type: "warning" }
                );
                return;
            }

            if (order.finalized) {
                this.notification.add(
                    "This order is already closed and cannot be modified.",
                    { type: "warning" }
                );
                return;
            }

            if (typeof order.assertEditable !== "function") {
                this.notification.add(
                    "This order cannot be edited.",
                    { type: "warning" }
                );
                return;
            }

            const lines =
                this.scope === "order"
                    ? q9GetOrderLines(order)
                    : selectedLine
                        ? [selectedLine]
                        : [];

            const applicableLines = lines.filter((line) => {
                return (
                    line &&
                    !q9IsRewardLine(line) &&
                    q9GetLineBase(line) > 0 &&
                    q9CanSetLineDiscount(line)
                );
            });

            if (!applicableLines.length) {
                console.error(
                    "Q9SPORT DISCOUNT DEBUG: No eligible order lines.",
                    {
                        order,
                        selectedLine,
                        scope: this.scope,
                        lines,
                        firstLine: lines[0] || null,
                        firstLineKeys: lines[0]
                            ? Object.keys(lines[0])
                            : [],
                        setDiscountType:
                            typeof lines[0]?.set_discount,
                        updateType:
                            typeof lines[0]?.update,
                        quantity:
                            q9GetLineQuantity(lines[0]),
                        unitPrice:
                            q9GetLineUnitPrice(lines[0]),
                        lineBase:
                            q9GetLineBase(lines[0]),
                    }
                );

                this.notification.add(
                    "No eligible product lines were found. Check the browser console.",
                    { type: "warning" }
                );
                return;
            }

            const baseTotal = applicableLines.reduce(
                (total, line) => total + q9GetLineBase(line),
                0
            );

            if (!Number.isFinite(baseTotal) || baseTotal <= 0) {
                this.notification.add(
                    "The selected products have no valid amount.",
                    { type: "warning" }
                );
                return;
            }

            let discountPercent = amount;

            if (this.discountType === "amount") {
                if (amount >= baseTotal) {
                    this.notification.add(
                        "The discount amount must be less than the selected products total.",
                        { type: "warning" }
                    );
                    return;
                }

                discountPercent = (amount / baseTotal) * 100;
            }

            if (
                !Number.isFinite(discountPercent) ||
                discountPercent <= 0 ||
                discountPercent > 100
            ) {
                this.notification.add(
                    "The discount percentage must be greater than 0 and not exceed 100.",
                    { type: "warning" }
                );
                return;
            }

            order.assertEditable();

            const pos =
                this.q9Pos ||
                q9ActiveDiscountContext?.pos ||
                null;

            let totalDiscountApplied = 0;

            for (const line of applicableLines) {
                const lineBase = q9GetLineBase(line);
                const lineDiscountAmount =
                    lineBase * discountPercent / 100;

                // Store the actual monetary discount on this line.
                // The XML displays this value below the product.
                line.q9_discount_amount = lineDiscountAmount;
                line.q9_discount_amount_label =
                    q9FormatDiscountAmount(lineDiscountAmount, pos);

                q9SetLineDiscount(line, discountPercent);

                totalDiscountApplied += lineDiscountAmount;
            }

            console.info("Q9SPORT: Discount applied successfully.", {
                scope: this.scope,
                discountType: this.discountType,
                enteredValue: amount,
                discountPercent,
                totalDiscountApplied,
                baseTotal,
                appliedLines: applicableLines.length,
            });

            this.notification.add(
                `Discount applied: ${q9FormatDiscountAmount(totalDiscountApplied, pos)}`,
                { type: "success" }
            );

            this.close();

        } catch (error) {
            console.error(
                "Q9SPORT: Discount application failed",
                error
            );

            this.notification.add(
                "Unable to apply the discount. Please check the browser console.",
                { type: "danger" }
            );
        }
    }
}
