/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted, onWillUnmount, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);
        // A tiny reactive revision keeps the catalogue counters in sync with
        // order-line changes made anywhere in the POS (add, +, -, remove).
        this.q9Reactive = useState({ revision: 0 });
        this.q9RefreshTimer = null;
        onMounted(() => {
            this.q9LoadProductStockForSorting();
            this.q9RefreshTimer = setInterval(() => {
                this.q9Reactive.revision++;
            }, 150);
        });
        onWillUnmount(() => {
            if (this.q9RefreshTimer) {
                clearInterval(this.q9RefreshTimer);
                this.q9RefreshTimer = null;
            }
        });
    },

    async q9LoadProductStockForSorting() {
        const pos = this.pos;
        if (pos.q9StockSortLoading || pos.q9StockSortReady) return;
        pos.q9StockSortLoading = true;
        try {
            const quantities = await pos.data.call(
                "pos.session", "q9_get_product_stock_quantities", [pos.session.id]
            );
            pos.q9StockQuantities = quantities && typeof quantities === "object" ? quantities : {};
            pos.q9StockSortReady = true;
        } catch (error) {
            console.error("Q9SPORT: Stock loading failed", error);
            pos.q9StockQuantities = {};
            pos.q9StockSortReady = true;
        } finally {
            pos.q9StockSortLoading = false;
        }
    },

    // Group only variants sharing the exact full product name before #.
    // Example: "Arsenal Originals 25/26 TS FZ #S" -> group title
    // "Arsenal Originals 25/26 TS FZ". The 23/24 season remains a separate card.
    q9GroupProducts(products) {
        const groups = new Map();
        for (const variant of products || []) {
            const fullName = String(variant.name || variant.display_name || "").trim();
            const hashIndex = fullName.lastIndexOf("#");
            const groupName = (hashIndex >= 0 ? fullName.slice(0, hashIndex) : fullName).trim();
            const size = hashIndex >= 0
                ? fullName.slice(hashIndex + 1).trim()
                : this.q9GetVariantLabel(variant);
            const key = groupName.toLocaleLowerCase();
            if (!groups.has(key)) {
                groups.set(key, { key, name: groupName || fullName, variants: [], image: variant });
            }
            groups.get(key).variants.push({ product: variant, size: size || "—" });
        }
        const sizeOrder = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL", "3XL", "4XL"];
        for (const group of groups.values()) {
            group.variants.sort((a, b) => {
                const aa = String(a.size).toUpperCase().replace(/^SIZE\s*/, "").trim();
                const bb = String(b.size).toUpperCase().replace(/^SIZE\s*/, "").trim();
                const ai = sizeOrder.indexOf(aa);
                const bi = sizeOrder.indexOf(bb);
                if (ai !== -1 || bi !== -1) return (ai === -1 ? 999 : ai) - (bi === -1 ? 999 : bi);
                return aa.localeCompare(bb, undefined, { numeric: true });
            });
        }
        return [...groups.values()];
    },

    q9GetVariantLabel(variant) {
        const values = variant.product_template_attribute_value_ids || [];
        const labels = values.map((value) => value.name || value.product_attribute_value_id?.name).filter(Boolean);
        return labels.length ? labels.join(" / ") : (variant.default_code || variant.display_name || variant.name);
    },

    q9GetCurrentOrderLines() {
        const order = this.currentOrder || this.pos.get_order?.();
        if (!order) return [];
        if (typeof order.get_orderlines === "function") return order.get_orderlines();
        if (typeof order.getOrderlines === "function") return order.getOrderlines();
        return order.lines || [];
    },

    // Physical on-hand quantity for this exact product variant.
    q9GetVariantStock(variant) {
        // Read the reactive revision so Owl tracks this component as dependent
        // on the live order counters.
        void this.q9Reactive?.revision;
        return Number(this.pos.q9StockQuantities?.[variant.id] ?? 0);
    },

    q9GetVariantCartQty(variant) {
        return this.q9GetCurrentOrderLines().reduce((total, line) => {
            const product = line.product_id || line.product;
            return product?.id === variant.id ? total + Number(line.qty || 0) : total;
        }, 0);
    },

    // Remaining QOH for display. It intentionally becomes negative when
    // the cashier orders more than the physical on-hand quantity.
    q9GetVariantRemainingStock(variant) {
        return this.q9GetVariantStock(variant) - this.q9GetVariantCartQty(variant);
    },

    async q9AddVariantToOrder(variant) {
        if (!variant) return;
        // Do not block sales at zero/negative stock: QOH is allowed to go below zero.
        // Keep Odoo's native add flow for warnings, variants and product configuration.
        await this.addProductToOrder(variant);
        this.q9Reactive.revision++;
    },
});

patch(PosStore.prototype, {
    get productToDisplayByCateg() {
        const products = this.productsToDisplay || [];
        return products.length ? [["0", products]] : [];
    },

    orderProductBySequenceAndFav(products) {
        const originalOrder = super.orderProductBySequenceAndFav(...arguments);
        const stock = this.q9StockQuantities || {};
        const originalPositions = new Map(originalOrder.map((product, index) => [product.id, index]));
        return [...originalOrder].sort((a, b) => {
            const aService = a.type === "service" || a.detailed_type === "service";
            const bService = b.type === "service" || b.detailed_type === "service";
            if (aService !== bService) return aService ? 1 : -1;
            const difference = Number(stock[b.id] || 0) - Number(stock[a.id] || 0);
            return difference || ((originalPositions.get(a.id) ?? 0) - (originalPositions.get(b.id) ?? 0));
        });
    },
});
