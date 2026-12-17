/** @odoo-module **/
import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { SearchBar } from "@point_of_sale/app/screens/ticket_screen/search_bar/search_bar";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { Component, onMounted, onWillUnmount } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

const DELIVERY_PRODUCT_ID = 38;
const DELIVERY_PRODUCT_BARCODE = "10002";

const DELIVERY_KANBAN_VIEW_XMLID =
    "pos_delivery_driver.view_pos_order_kanban_delivery_driver";

const Q9_FILTER_ALL = "Q9_ALL";
const Q9_FILTER_PAID = "Q9_PAID_NOT_INVOICED";
const Q9_FILTER_INVOICED_NOT_PAID = "Q9_INVOICED_NOT_PAID";
const Q9_FILTER_INVOICED_PAID = "Q9_INVOICED_PAID";
const Q9_FILTER_CANCELLED = "CANCELLED";
const Q9_FILTER_ONGOING = "Q9_ONGOING";

// Apply a stable CSS class to each native TicketScreen filter item.
// Odoo renders the dropdown lazily, so observe the POS DOM while the screen is open.
function q9ColorTicketFilterItems(root = document) {
    const classByLabel = new Map([
        ["all", "q9-filter-item-all"],
        ["ongoing / draft", "q9-filter-item-ongoing"],
        ["paid - not invoiced", "q9-filter-item-paid"],
        ["invoiced - not paid", "q9-filter-item-invoiced-unpaid"],
        ["invoiced - paid", "q9-filter-item-invoiced-paid"],
        ["cancelled", "q9-filter-item-cancelled"],
    ]);
    const items = root.querySelectorAll?.(
        ".pos-search-bar .filter .dropdown-item, .pos-search-bar .filter .options .dropdown-item"
    ) || [];
    for (const item of items) {
        const label = (item.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
        const cssClass = classByLabel.get(label);
        if (cssClass) {
            for (const knownClass of classByLabel.values()) {
                item.classList.remove(knownClass);
            }
            item.classList.add(cssClass);
        }
    }
}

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
// DISCOUNT HELPERS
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
            typeof line.setDiscount === "function" ||
            typeof line.update === "function"
        )
    );
}

function q9SetLineDiscount(line, discountPercent) {
    if (typeof line.set_discount === "function") {
        line.set_discount(discountPercent);
        return;
    }

    if (typeof line.setDiscount === "function") {
        line.setDiscount(discountPercent);
        return;
    }

    if (typeof line.update === "function") {
        line.update({
            discount: discountPercent,
        });
        return;
    }

    throw new Error(
        "No supported discount method found on this POS order line."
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
// DELIVERY ORDER DETECTION
// =====================================================

function isDeliveryOrder(order) {
    const lines = q9GetOrderLines(order);

    return lines.some((line) => {
        const product =
            line?.product_id ??
            line?.product ??
            line?.productId ??
            null;

        let productId = 0;

        if (Array.isArray(product)) {
            productId = Number(product[0] || 0);
        } else if (product && typeof product === "object") {
            productId = Number(
                product.id ??
                product.resId ??
                product.res_id ??
                product.product_id ??
                0
            );
        } else {
            productId = Number(product || 0);
        }

        const productBarcode =
            product && typeof product === "object"
                ? product.barcode
                : null;

        const lineBarcode =
            line?.product_barcode ||
            line?.barcode ||
            "";

        return (
            productId === DELIVERY_PRODUCT_ID ||
            String(productBarcode || "") === DELIVERY_PRODUCT_BARCODE ||
            String(lineBarcode || "") === DELIVERY_PRODUCT_BARCODE
        );
    });
}

function isRegularOrder(order) {
    return !isDeliveryOrder(order);
}

// =====================================================
// ORDER STATUS HELPERS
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

    onQ9ToggleScreenWidth() {
        const onlineMode = Boolean(this.pos?.deliveryOrdersMode);
        const registerMode = !onlineMode && !this.pos?.allOrdersMode;

        const button = document.querySelector(
            ".q9-navbar-split-toggle"
        );

        let expanded = false;

        if (onlineMode) {
            const posRoot = document.querySelector(".pos");
            const screen = document.querySelector(".ticket-screen");

            if (!posRoot || !screen) {
                return;
            }

            expanded = posRoot.classList.toggle("q9-online-wide");

            screen.classList.toggle(
                "q9-online-wide",
                expanded
            );

        } else if (registerMode) {
            const screen = document.querySelector(".product-screen");

            if (!screen) {
                return;
            }

            expanded = screen.classList.toggle("q9-register-wide");

        } else {
            return;
        }

        if (button) {
            button.setAttribute(
                "aria-pressed",
                String(expanded)
            );

            button.title = expanded
                ? "Restore normal workspace"
                : "Expand workspace";

            button.innerHTML = expanded
                ? '<span class="q9-navbar-split-icon">↙</span>'
                : '<span class="q9-navbar-split-icon">⛶</span>';
        }
    },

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

        const input = document.querySelector(
            ".product-search-container input, .search-bar input, input[placeholder*='Search']"
        );

        if (input) {
            input.value = "";
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.dispatchEvent(new Event("change", { bubbles: true }));
            input.focus();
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

            console.error(
                "Q9SPORT: Missing discount order or line",
                { order, line, pos: this.pos }
            );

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

            this.env.services.dialog.add(
                Q9DiscountPopup,
                {
                    order,
                    line,
                    pos: this.pos,
                }
            );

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

    // =================================================
    // MAKE SELECTED ORDER LINE FREE
    // =================================================

    setQ9LineFree(line) {
        const order =
            this.pos?.getOrder?.() ||
            line?.order_id ||
            line?.order ||
            this.currentOrder ||
            null;

        const notification = this.env.services.notification;

        if (!order || !line) {
            notification.add(
                "Please select a product first.",
                { type: "warning" }
            );
            return;
        }

        if (order.finalized) {
            notification.add(
                "This order is already closed and cannot be modified.",
                { type: "warning" }
            );
            return;
        }

        try {
            if (typeof order.assertEditable === "function") {
                order.assertEditable();
            }

            if (typeof line.update === "function") {
                line.update({ price_unit: 0 });
            } else if (typeof line.setUnitPrice === "function") {
                line.setUnitPrice(0);
            } else {
                throw new Error(
                    "The selected POS order line does not expose update() or setUnitPrice()."
                );
            }

            line.q9_discount_amount = 0;
            line.q9_discount_amount_label = "";

            notification.add(
                "🎁 Product marked as FREE.",
                { type: "success" }
            );

        } catch (error) {
            console.error(
                "Q9SPORT: Unable to mark product as FREE",
                error
            );

            notification.add(
                "Unable to make this product FREE.",
                { type: "danger" }
            );
        }
    },

    // =================================================
    // REMOVE ORDER LINE
    // =================================================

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
// SEARCH BAR SAFETY
// =====================================================

patch(SearchBar.prototype, {

    setup() {
        super.setup(...arguments);

        const options = this.props?.config?.filter?.options;

        if (!(options instanceof Map)) {
            return;
        }

        if (!options.size) {
            options.set("ACTIVE_ORDERS", {
                text: "Active",
                indented: false,
            });
        }

        const configuredDefault = this.props?.config?.defaultFilter;

        const fallbackFilter = options.has(configuredDefault)
            ? configuredDefault
            : options.keys().next().value;

        if (!options.has(this.state.selectedFilter)) {
            this.state.selectedFilter = fallbackFilter;
        }
    },
});

// =====================================================
// TICKET SCREEN
// =====================================================

patch(TicketScreen.prototype, {

    setup() {
        super.setup(...arguments);

        this.orm = useService("orm");
        this.q9Notification = useService("notification");
        this.busService = useService("bus_service");

        this.__q9BusRefreshHandler = (payload) => {
            if (
                !this.__q9TicketScreenActive ||
                !(this.pos.deliveryOrdersMode || this.pos.allOrdersMode)
            ) {
                return;
            }
            // Backend Kanban edits and invoice payment changes both refresh
            // the currently displayed POS order cards from the database.
            void this.loadQ9DeliveryDrivers(true);
        };

        this.busService.subscribe(
            "q9_delivery_order_updated",
            this.__q9BusRefreshHandler
        );
        this.busService.subscribe(
            "q9_delivery_invoice_payment_updated",
            this.__q9BusRefreshHandler
        );

        this.state.q9OnlineGroupBy =
            this.state.q9OnlineGroupBy || "zone_name";

        this.state.q9DeliveryDrivers = [];
        this.state.q9Assignments = {};
        this.state.q9CashierAssignments = {};

        this.q9DriversLoading = false;
        this.__q9TicketScreenActive = true;

        if (
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode
        ) {
            this.state.filter = Q9_FILTER_ALL;
            this.state.page = 1;
        }

        onMounted(() => {
            if (
                this.pos.deliveryOrdersMode ||
                this.pos.allOrdersMode
            ) {
                if (!this._getFilterOptions().has(this.state.filter)) {
                    this.state.filter = Q9_FILTER_ALL;
                }

                void this.loadQ9DeliveryDrivers();

                // Color filter options whenever Odoo opens/renders its native menu.
                q9ColorTicketFilterItems();
                this.__q9FilterObserver = new MutationObserver(() => {
                    q9ColorTicketFilterItems();
                });
                this.__q9FilterObserver.observe(document.body, {
                    childList: true,
                    subtree: true,
                });
            }
        });

        onWillUnmount(() => {
            this.__q9TicketScreenActive = false;
            this.__q9FilterObserver?.disconnect();
            this.__q9FilterObserver = null;
            this.busService.unsubscribe(
                "q9_delivery_order_updated",
                this.__q9BusRefreshHandler
            );
            this.busService.unsubscribe(
                "q9_delivery_invoice_payment_updated",
                this.__q9BusRefreshHandler
            );
        });
    },

    // =================================================
    // CASHIER / SALES PERSON
    // =================================================

    getCashier(order) {
        const orderId = Number(order?.id);
        const savedCashier =
            this.state?.q9CashierAssignments?.[String(orderId)];

        if (savedCashier?.name) {
            return savedCashier.name;
        }

        if (order?.pos_cashier_employee_name) {
            return String(order.pos_cashier_employee_name);
        }

        const cashier =
            order?.pos_cashier_employee_id ||
            order?.employee_id;

        if (Array.isArray(cashier)) {
            return cashier[1] || "Not Selected";
        }

        if (cashier && typeof cashier === "object") {
            return (
                cashier.name ||
                cashier.display_name ||
                "Not Selected"
            );
        }

        return "Not Selected";
    },

    // =================================================
    // DRIVER HELPERS
    // =================================================

    get q9DeliveryDrivers() {
        return this.state?.q9DeliveryDrivers || [];
    },

    getQ9Assignment(order) {
        const orderId = Number(order?.id);

        if (!Number.isInteger(orderId) || orderId <= 0) {
            return null;
        }

        return (
            this.state?.q9Assignments?.[String(orderId)] ||
            null
        );
    },

    getQ9DriverId(order) {
        const assignment = this.getQ9Assignment(order);

        if (assignment) {
            return assignment.driverId
                ? String(assignment.driverId)
                : "";
        }

        const driver = order?.delivery_employee_id;

        if (!driver) {
            return "";
        }

        if (Array.isArray(driver)) {
            return String(driver[0] || "");
        }

        if (typeof driver === "object") {
            return String(
                driver.id ??
                driver.resId ??
                driver.res_id ??
                ""
            );
        }

        return String(driver);
    },

    getQ9DeliveryStatusValue(order) {
        const assignment = this.getQ9Assignment(order);

        return (
            assignment?.deliveryStatus ||
            order?.delivery_status ||
            "pending"
        );
    },

    isQ9DriverInList(order) {
        const selectedDriverId = this.getQ9DriverId(order);

        if (!selectedDriverId) {
            return true;
        }

        return this.q9DeliveryDrivers.some(
            (driver) =>
                String(driver.id) === String(selectedDriverId)
        );
    },

    getQ9DriverName(order) {
        const assignment = this.getQ9Assignment(order);

        if (assignment) {
            return assignment.driverName || "Unassigned";
        }

        const driver = order?.delivery_employee_id;

        if (!driver) {
            return "Unassigned";
        }

        if (Array.isArray(driver)) {
            return driver[1] || "Unassigned";
        }

        if (typeof driver === "object") {
            return (
                driver.name ||
                driver.display_name ||
                "Unassigned"
            );
        }

        const driverId = Number(driver);

        const foundDriver = this.q9DeliveryDrivers.find(
            (item) => Number(item.id) === driverId
        );

        return foundDriver?.name || "Unassigned";
    },

    getQ9DriverNameFromRelation(order) {
        const assignment = this.getQ9Assignment(order);

        if (assignment) {
            return assignment.driverName || "";
        }

        const driver = order?.delivery_employee_id;

        if (Array.isArray(driver)) {
            return driver[1] || "";
        }

        if (driver && typeof driver === "object") {
            return driver.name || driver.display_name || "";
        }

        return "";
    },

    // =================================================
    // LOAD ACTIVE DRIVERS + EXISTING ASSIGNMENTS
    // =================================================

    async loadQ9DeliveryDrivers(forceRefresh = false) {
        if (!this.__q9TicketScreenActive) {
            return;
        }

        if (this.q9DriversLoading) {
            if (forceRefresh) {
                this.__q9RefreshPending = true;
            }
            return;
        }

        this.q9DriversLoading = true;

        try {
            const drivers = await this.orm.call(
                "pos.order",
                "get_active_delivery_employees",
                []
            );

            if (!this.__q9TicketScreenActive) {
                return;
            }

            const loadedDrivers = Array.isArray(drivers)
                ? drivers
                    .filter((driver) => driver?.id)
                    .map((driver) => ({
                        id: Number(driver.id),
                        name: String(driver.name || "Unnamed Driver"),
                    }))
                : [];

            const currentOrders = toOrderArray(
                this.pos.models?.["pos.order"]
            );

            const backendOrderIds = currentOrders
                .map((order) => Number(order?.id))
                .filter(
                    (id) => Number.isInteger(id) && id > 0
                );

            const newAssignments = {
                ...(this.state.q9Assignments || {}),
            };
            const newCashierAssignments = {
                ...(this.state.q9CashierAssignments || {}),
            };

            if (backendOrderIds.length) {
                const backendOrders = await this.orm.call(
                    "pos.order",
                    "read",
                    [
                        [...new Set(backendOrderIds)],
                        [
                            "delivery_employee_id",
                            "delivery_status",
                            "pos_cashier_employee_id",
                            "pos_cashier_employee_name",
                            "employee_id",
                            "account_move",
                            "account_move_payment_state",
                        ],
                    ]
                );

                if (!this.__q9TicketScreenActive) {
                    return;
                }

                const backendById = new Map(
                    (
                        Array.isArray(backendOrders)
                            ? backendOrders
                            : []
                    ).map((record) => [
                        Number(record.id),
                        record,
                    ])
                );

                for (const order of currentOrders) {
                    const orderId = Number(order?.id);
                    const backendRecord = backendById.get(orderId);

                    if (!backendRecord) {
                        continue;
                    }

                    const cashierRelation =
                        backendRecord.pos_cashier_employee_id ||
                        backendRecord.employee_id ||
                        false;

                    const cashierId = Array.isArray(cashierRelation)
                        ? Number(cashierRelation[0])
                        : 0;

                    const cashierName = String(
                        backendRecord.pos_cashier_employee_name ||
                        (Array.isArray(cashierRelation)
                            ? cashierRelation[1]
                            : "") ||
                        ""
                    ).trim();

                    newCashierAssignments[String(orderId)] = {
                        id: cashierId || false,
                        name: cashierName,
                    };

                    // Keep the card's invoice/payment indicators in sync too.
                    try {
                        order.account_move = backendRecord.account_move || false;
                        order.account_move_payment_state =
                            backendRecord.account_move_payment_state || false;
                    } catch (recordUpdateError) {
                        console.debug(
                            "Q9SPORT: Invoice state is read-only; refreshed card state is retained where possible.",
                            recordUpdateError
                        );
                    }

                    const relation =
                        backendRecord.delivery_employee_id || false;

                    const driverId = Array.isArray(relation)
                        ? Number(relation[0])
                        : 0;

                    const driverName = Array.isArray(relation)
                        ? String(relation[1] || "")
                        : "";

                    const deliveryStatus =
                        backendRecord.delivery_status ||
                        order.delivery_status ||
                        "pending";

                    newAssignments[String(orderId)] = {
                        driverId: driverId || false,
                        driverName: driverName || "",
                        deliveryStatus,
                    };

                    if (
                        driverId &&
                        !loadedDrivers.some(
                            (driver) => Number(driver.id) === driverId
                        )
                    ) {
                        loadedDrivers.push({
                            id: driverId,
                            name: driverName || `Driver #${driverId}`,
                        });
                    }
                }
            }

            if (!this.__q9TicketScreenActive) {
                return;
            }

            this.state.q9Assignments = newAssignments;
            this.state.q9CashierAssignments = newCashierAssignments;

            this.state.q9DeliveryDrivers.splice(
                0,
                this.state.q9DeliveryDrivers.length,
                ...loadedDrivers
            );

        } catch (error) {
            if (this.__q9TicketScreenActive) {
                console.error(
                    "Q9SPORT: Unable to load delivery drivers",
                    error
                );

                this.q9Notification.add(
                    "Unable to load the delivery driver list.",
                    { type: "warning" }
                );
            }

        } finally {
            this.q9DriversLoading = false;
            if (this.__q9RefreshPending && this.__q9TicketScreenActive) {
                this.__q9RefreshPending = false;
                void this.loadQ9DeliveryDrivers(true);
            }
        }
    },

    // =================================================
    // SAVE DRIVER ASSIGNMENT
    // =================================================

    async onQ9DriverChange(order, event) {
        const selectElement =
            event?.currentTarget ||
            event?.target ||
            null;

        const selectedValue = String(
            selectElement?.value ?? ""
        ).trim();

        const driverId = selectedValue
            ? Number(selectedValue)
            : false;

        const orderId = Number(order?.id);
        const previousDriverId = this.getQ9DriverId(order);

        const previousStatus =
            this.getQ9DeliveryStatusValue(order);

        const restoreSelection = () => {
            if (selectElement?.isConnected) {
                selectElement.value = previousDriverId || "";
                selectElement.disabled = false;
            }
        };

        if (
            !order ||
            !Number.isInteger(orderId) ||
            orderId <= 0
        ) {
            this.q9Notification.add(
                "This order is not saved in Odoo yet, so a driver cannot be assigned.",
                { type: "warning" }
            );

            restoreSelection();
            return;
        }

        if (
            driverId !== false &&
            (!Number.isInteger(driverId) || driverId <= 0)
        ) {
            this.q9Notification.add(
                "Please select a valid delivery driver.",
                { type: "warning" }
            );

            restoreSelection();
            return;
        }

        if (
            driverId &&
            !this.q9DeliveryDrivers.some(
                (driver) => Number(driver.id) === driverId
            )
        ) {
            this.q9Notification.add(
                "The selected driver is not in the active delivery driver list. Refresh the list and try again.",
                { type: "warning" }
            );

            restoreSelection();
            return;
        }

        if (["delivered", "cancelled"].includes(previousStatus)) {
            this.q9Notification.add(
                "A delivered or cancelled order cannot be reassigned.",
                { type: "warning" }
            );

            restoreSelection();
            return;
        }

        if (selectElement?.isConnected) {
            selectElement.disabled = true;
        }

        try {
            const result = await this.orm.call(
                "pos.order",
                "q9_assign_delivery_driver_from_pos",
                [orderId, driverId || false]
            );

            if (!this.__q9TicketScreenActive) {
                return;
            }

            if (
                !result ||
                result.success !== true ||
                Number(result.order_id) !== orderId
            ) {
                throw new Error(
                    result?.message ||
                    "Odoo did not confirm the driver assignment."
                );
            }

            const savedDriverId = result.driver_id
                ? Number(result.driver_id)
                : false;

            if (savedDriverId !== (driverId || false)) {
                throw new Error(
                    "The server returned a different delivery driver than the one selected."
                );
            }

            const selectedDriver = driverId
                ? this.q9DeliveryDrivers.find(
                    (driver) => Number(driver.id) === driverId
                )
                : null;

            const savedDriverName = String(
                result.driver_name ||
                selectedDriver?.name ||
                ""
            );

            const savedDeliveryStatus =
                result.delivery_status ||
                (savedDriverId ? "assigned" : "pending");

            this.state.q9Assignments = {
                ...(this.state.q9Assignments || {}),
                [String(orderId)]: {
                    driverId: savedDriverId || false,
                    driverName: savedDriverName,
                    deliveryStatus: savedDeliveryStatus,
                },
            };

            try {
                order.delivery_employee_id = savedDriverId
                    ? [savedDriverId, savedDriverName]
                    : false;

                order.delivery_status = savedDeliveryStatus;

            } catch (recordUpdateError) {
                console.debug(
                    "Q9SPORT: Order record is read-only; reactive assignment state was updated.",
                    recordUpdateError
                );
            }

            if (selectElement?.isConnected) {
                selectElement.value = savedDriverId || "";
            }

            this.q9Notification.add(
                savedDriverId
                    ? `Delivery driver assigned: ${savedDriverName}`
                    : "Delivery driver removed successfully.",
                { type: "success" }
            );

        } catch (error) {
            console.error(
                "Q9SPORT: Could not save delivery driver assignment",
                error
            );

            restoreSelection();

            if (this.__q9TicketScreenActive) {
                this.q9Notification.add(
                    error?.message ||
                    "Unable to save the delivery driver. Please try again.",
                    { type: "danger" }
                );
            }

        } finally {
            if (
                selectElement?.isConnected &&
                this.__q9TicketScreenActive
            ) {
                selectElement.disabled = false;
            }
        }
    },

    // =================================================
    // FILTER OPTIONS
    // =================================================

    _getFilterOptions() {
        const isQ9Mode = Boolean(
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode
        );

        if (!isQ9Mode) {
            return super._getFilterOptions(...arguments);
        }

        return new Map([
            [
                Q9_FILTER_ALL,
                { text: "All", indented: false },
            ],
            [
                Q9_FILTER_ONGOING,
                { text: "Ongoing / Draft", indented: false },
            ],
            [
                Q9_FILTER_PAID,
                { text: "Paid - Not Invoiced", indented: false },
            ],
            [
                Q9_FILTER_INVOICED_NOT_PAID,
                { text: "Invoiced - Not Paid", indented: false },
            ],
            [
                Q9_FILTER_INVOICED_PAID,
                { text: "Invoiced - Paid", indented: false },
            ],
            [
                Q9_FILTER_CANCELLED,
                { text: "Cancelled", indented: false },
            ],
        ]);
    },

    // =================================================
    // SEARCH BAR CONFIGURATION
    // =================================================

    getSearchBarConfig() {
        const isQ9Mode = Boolean(
            this.pos.deliveryOrdersMode ||
            this.pos.allOrdersMode
        );

        const filterOptions = new Map(this._getFilterOptions());

        let defaultFilter = this.state.filter;

        if (!filterOptions.has(defaultFilter)) {
            defaultFilter = isQ9Mode
                ? Q9_FILTER_ALL
                : filterOptions.keys().next().value;
        }

        this.state.filter = defaultFilter;

        const searchFieldDefinitions = this._getSearchFields();

        const searchFields = new Map(
            Object.entries(searchFieldDefinitions || {})
                .filter(
                    ([, field]) =>
                        field &&
                        typeof field.displayName === "string"
                )
                .map(([key, field]) => [
                    key,
                    field.displayName,
                ])
        );

        let defaultSearchDetails =
            this.state.search ||
            this.pos.getDefaultSearchDetails();

        if (
            !defaultSearchDetails?.fieldName ||
            !searchFields.has(defaultSearchDetails.fieldName)
        ) {
            const firstFieldName = searchFields.keys().next().value;

            defaultSearchDetails = {
                ...(defaultSearchDetails || {}),
                fieldName: firstFieldName,
                searchTerm: defaultSearchDetails?.searchTerm || "",
            };

            this.state.search = defaultSearchDetails;
        }

        return {
            searchFields,
            filter: {
                show: true,
                options: filterOptions,
            },
            defaultSearchDetails,
            defaultFilter,
        };
    },

    // =================================================
    // SEARCH + ONLINE ORDER HELPERS
    // =================================================

    onClearTicketSearch() {
        if (this.state.search) {
            this.state.search.searchTerm = "";
            this.state.search.partnerId = null;
        }

        this.state.page = 1;
    },

    getQ9OrderLocation(order) {
        const address =
            order?.delivery_customer_address ||
            order?.partner_id?.contact_address ||
            order?.partner_id?.address ||
            order?.partner_id?.street ||
            "";

        return String(address).trim() || "No Location";
    },

    getQ9DeliveryStatus(order) {
        const statuses = {
            pending: "Created",
            assigned: "Assigned-Not Delivered",
            in_delivery: "Driver Enroute",
            delivered: "Delivered",
            failed: "Failed",
            cancelled: "Cancelled",
        };

        return (
            statuses[this.getQ9DeliveryStatusValue(order)] ||
            "Created"
        );
    },

    onOpenCustomer(order) {
        const partner = order?.partner_id;

        const partnerId = Number(
            typeof partner === "object"
                ? q9GetRecordId(partner)
                : partner
        );

        if (!Number.isInteger(partnerId) || partnerId <= 0) {
            this.q9Notification.add(
                "This order does not have a saved customer.",
                { type: "warning" }
            );
            return;
        }

        window.open(
            `/web#id=${partnerId}&model=res.partner&view_type=form`,
            "_blank"
        );
    },

    // =================================================
    // GROUP BY
    // =================================================

    onQ9OnlineGroupByChange(event) {
        this.state.q9OnlineGroupBy =
            event?.target?.value || "zone_name";
    },

    getQ9OnlineGroupKey(order) {
        const mode =
            this.state.q9OnlineGroupBy || "zone_name";

        if (mode === "driver") {
            return this.getQ9DriverName(order) || "Unassigned";
        }

        const zone =
            order?.delivery_zone_id ||
            order?.zone_id ||
            order?.zone;

        const zoneName = Array.isArray(zone)
            ? zone[1]
            : (
                zone?.name ||
                zone?.display_name ||
                zone
            );

        if (mode === "zone_name") {
            const partner = order?.partner_id || {};

            const addressText = String(
                order?.delivery_customer_address ||
                order?.delivery_address ||
                partner?.contact_address ||
                partner?.address ||
                partner?.street ||
                ""
            ).trim();

            const regionMatch = addressText.match(
                /(?:^|[،,\n])?\s*المنطقة\s*[:：،,]?\s*([^،,\n]+)/i
            );

            const parsedRegion = regionMatch?.[1]
                ?.replace(
                    /\s*(?:الشارع|المبنى|المدينة|الرمز البريدي)\s*[:：،,]?.*$/i,
                    ""
                )
                ?.trim();

            const explicitRegion =
                order?.delivery_zone_name ||
                order?.zone_name ||
                (
                    typeof order?.delivery_zone_id === "string"
                        ? order.delivery_zone_id
                        : null
                ) ||
                (
                    typeof order?.zone_id === "string"
                        ? order.zone_id
                        : null
                );

            return String(
                parsedRegion ||
                explicitRegion ||
                zoneName ||
                "No Zone"
            ).trim();
        }

        return String(
            order?.delivery_zone_name ||
            order?.zone_name ||
            zoneName ||
            "No Zone"
        );
    },

    get q9OnlineOrderGroups() {
        const groups = new Map();

        for (const order of this._filteredOrderList || []) {
            const label = this.getQ9OnlineGroupKey(order);

            if (!groups.has(label)) {
                groups.set(label, []);
            }

            groups.get(label).push(order);
        }

        return Array.from(
            groups,
            ([label, orders], tone) => ({ label, orders, tone: tone % 6 })
        );
    },

    get _filteredOrderList() {
        return this.getFilteredOrderList();
    },

    // =================================================
    // FILTERED ORDER LIST
    // =================================================

    getFilteredOrderList() {
        if (
            !this.pos.deliveryOrdersMode &&
            !this.pos.allOrdersMode
        ) {
            return super.getFilteredOrderList(...arguments);
        }

        const filterOptions = this._getFilterOptions();
        const currentFilter = this.state.filter;

        const isInternalSyncedFilter =
            currentFilter === "SYNCED";

        const filter =
            filterOptions.has(currentFilter) ||
            isInternalSyncedFilter
                ? currentFilter
                : Q9_FILTER_ALL;

        const availableOrders = toOrderArray(
            this.pos.models?.["pos.order"]
        );

        let orders = this.pos.deliveryOrdersMode
            ? availableOrders.filter(isDeliveryOrder)
            : availableOrders.filter(isRegularOrder);

        // Use Odoo's native TicketScreen SearchBar for delivery orders too.
        // Search across the useful delivery columns without adding a second input.
        if (this.pos.deliveryOrdersMode && this.state.search?.searchTerm) {
            const term = String(this.state.search.searchTerm).trim().toLowerCase();
            orders = orders.filter((order) => {
                const customer = order?.partner_id?.name || "";
                const reference = order?.pos_reference || order?.getName?.() || "";
                const cashier = this.getCashier(order) || "";
                const location = this.getQ9OrderLocation(order) || "";
                return [reference, customer, cashier, location]
                    .some((value) => String(value).toLowerCase().includes(term));
            });
        }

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

        } else if (filter === "SYNCED") {
            orders = orders.filter(isPaidOrder);
        }

        if (!this.pos.deliveryOrdersMode && this.state.search?.searchTerm) {
            const searchFields = this._getSearchFields();
            const field =
                searchFields?.[this.state.search.fieldName];

            if (field?.repr) {
                const term = String(
                    this.state.search.searchTerm || ""
                ).toLowerCase();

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

        const screenState =
            this.pos.screenState?.ticketScreen;

        if (screenState) {
            screenState.totalCount = orders.length;
        }

        const page = Math.max(1, this.state.page || 1);

        const pageSize =
            this.state.nbrByPage ||
            orders.length ||
            1;

        return orders.slice(
            (page - 1) * pageSize,
            page * pageSize
        );
    },

    // =================================================
    // SYNC ORDERS
    // =================================================

    async _updateSyncedOrders() {
        if (
            !this.pos.deliveryOrdersMode &&
            !this.pos.allOrdersMode
        ) {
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
                if (this.__q9TicketScreenActive) {
                    this.state.filter = originalFilter;
                }
            }

            return;
        }

        if (originalFilter === Q9_FILTER_CANCELLED) {
            this.state.filter = "CANCELLED";

            try {
                await super._updateSyncedOrders(...arguments);
            } finally {
                if (this.__q9TicketScreenActive) {
                    this.state.filter = originalFilter;
                }
            }

            return;
        }

        if (originalFilter === Q9_FILTER_ALL) {
            try {
                this.state.filter = "SYNCED";
                await super._updateSyncedOrders(...arguments);

                if (!this.__q9TicketScreenActive) {
                    return;
                }

                this.state.filter = "CANCELLED";
                await super._updateSyncedOrders(...arguments);

            } finally {
                if (this.__q9TicketScreenActive) {
                    this.state.filter = originalFilter;
                }
            }
        }
    },

    // =================================================
    // OPEN SELECTED ORDER IN CUSTOM BACKEND KANBAN
    // =================================================

    onOpenDeliveryOrderBackend(order) {
        if (!order) {
            this.q9Notification.add(
                "No order was selected.",
                { type: "warning" }
            );
            return;
        }

        const orderId = Number(
            order.id ??
            order.resId ??
            order.res_id ??
            0
        );

        if (!Number.isInteger(orderId) || orderId <= 0) {
            this.q9Notification.add(
                "This order has not been saved or processed yet.",
                { type: "warning" }
            );
            return;
        }

        const actionUrl = new URL(
            "/odoo/action-990",
            window.location.origin
        );

        const domain = [["id", "=", orderId]];

        actionUrl.searchParams.set(
            "domain",
            JSON.stringify(domain)
        );

        actionUrl.searchParams.set("active_id", String(orderId));
        actionUrl.searchParams.set(
            "active_ids",
            JSON.stringify([orderId])
        );
        actionUrl.searchParams.set("id", String(orderId));
        actionUrl.searchParams.set(
            "q9_focus_order_id",
            String(orderId)
        );

        console.info(
            "Q9SPORT: Opening delivery Kanban with selected order domain",
            {
                actionId: 990,
                orderId,
                domain,
                url: actionUrl.toString(),
            }
        );

        window.open(actionUrl.toString(), "_blank");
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
        this.discountType = "amount";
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

        this.q9ApplyingDiscount = false;
        this.q9DialogClosing = false;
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

    // =================================================
    // SELECT DISCOUNT TYPE
    // =================================================

    setDiscountType(type, event) {
        if (
            !["percent", "amount"].includes(type) ||
            this.q9ApplyingDiscount
        ) {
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

    // =================================================
    // DISCOUNT HINT
    // =================================================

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

    // =================================================
    // CLOSE DISCOUNT DIALOG
    // =================================================

    close() {
        if (this.q9DialogClosing) {
            return;
        }

        this.q9DialogClosing = true;

        try {
            // First: use the official close callback if available.
            const closeDialog =
                this.props?.close ||
                this.q9Props?.close;

            if (typeof closeDialog === "function") {
                closeDialog();
                q9ActiveDiscountContext = null;

                console.info(
                    "Q9SPORT: Discount dialog closed using close callback."
                );

                return;
            }

            // Second: find this popup element only.
            const popup = document.querySelector(
                ".q9-discount-popup"
            );

            if (!popup) {
                console.error(
                    "Q9SPORT: Discount popup element was not found."
                );

                this.q9DialogClosing = false;
                return;
            }

            // Find the dialog container belonging to this popup.
            const dialogContainer =
                popup.closest(".o_dialog") ||
                popup.closest(".modal") ||
                popup.closest(".modal-dialog")?.closest(".modal") ||
                popup.closest("[role='dialog']");

            if (!dialogContainer) {
                console.error(
                    "Q9SPORT: Discount dialog container was not found."
                );

                this.q9DialogClosing = false;
                return;
            }

            // Try the actual close button inside this dialog.
            const closeButton = dialogContainer.querySelector(
                [
                    ".o_dialog_close",
                    ".btn-close",
                    "button[aria-label='Close']",
                    "button[title='Close']",
                    ".modal-header button",
                ].join(",")
            );

            if (closeButton) {
                closeButton.click();

                q9ActiveDiscountContext = null;

                console.info(
                    "Q9SPORT: Discount dialog close button clicked."
                );

                return;
            }

            // Third: Escape fallback, scoped to the active dialog.
            const escapeEvent = new KeyboardEvent(
                "keydown",
                {
                    key: "Escape",
                    code: "Escape",
                    keyCode: 27,
                    which: 27,
                    bubbles: true,
                    cancelable: true,
                }
            );

            dialogContainer.dispatchEvent(escapeEvent);

            // Check whether the dialog was actually removed.
            if (!popup.isConnected) {
                q9ActiveDiscountContext = null;

                console.info(
                    "Q9SPORT: Discount dialog closed using Escape."
                );

                return;
            }

            console.error(
                "Q9SPORT: Could not find a working close control for the discount dialog."
            );

            this.q9DialogClosing = false;

        } catch (error) {
            this.q9DialogClosing = false;

            console.error(
                "Q9SPORT: Failed to close discount dialog",
                error
            );
        }
    }

    // =================================================
    // APPLY DISCOUNT
    // =================================================

    applyDiscount() {
        if (this.q9ApplyingDiscount) {
            return;
        }

        try {
            const amount = q9ToNumber(
                String(this.value || "").replace(",", ".")
            );

            if (!Number.isFinite(amount) || amount <= 0) {
                this.notification.add(
                    "Enter a valid discount value greater than zero first.",
                    { type: "warning" }
                );
                return;
            }

            const order = this.getQ9Order();
            const selectedLine = this.getQ9Line();

            if (!order) {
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

            // assertEditable is optional across POS model implementations.
            if (typeof order.assertEditable === "function") {
                order.assertEditable();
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
                this.notification.add(
                    "No eligible product lines were found.",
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

            this.q9ApplyingDiscount = true;

            const pos =
                this.q9Pos ||
                q9ActiveDiscountContext?.pos ||
                null;

            let totalDiscountApplied = 0;

            for (const line of applicableLines) {
                const lineBase = q9GetLineBase(line);

                const lineDiscountAmount =
                    lineBase * discountPercent / 100;

                q9SetLineDiscount(line, discountPercent);

                line.q9_discount_amount = lineDiscountAmount;

                line.q9_discount_amount_label =
                    q9FormatDiscountAmount(
                        lineDiscountAmount,
                        pos
                    );

                totalDiscountApplied += lineDiscountAmount;
            }

            console.info(
                "Q9SPORT: Discount applied successfully.",
                {
                    scope: this.scope,
                    discountType: this.discountType,
                    enteredValue: amount,
                    discountPercent,
                    totalDiscountApplied,
                    baseTotal,
                    appliedLines: applicableLines.length,
                }
            );

            this.notification.add(
                `Discount applied: ${q9FormatDiscountAmount(totalDiscountApplied, pos)}`,
                { type: "success" }
            );

            // Automatically close after successful discount application.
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

        } finally {
            this.q9ApplyingDiscount = false;
        }
    }
}