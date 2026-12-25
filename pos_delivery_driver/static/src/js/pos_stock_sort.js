/** @odoo-module **/

import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";

/**
 * Load warehouse-specific available quantities once when the product screen
 * is mounted. The server calculates stock from the source location configured
 * on this POS.
 */
patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);

        onMounted(() => {
            void this.q9LoadProductStockForSorting();
        });
    },

    async q9LoadProductStockForSorting() {
        const pos = this.pos;

        if (pos.q9StockSortLoading || pos.q9StockSortReady) {
            return;
        }

        pos.q9StockSortLoading = true;

        try {
            const quantities = await pos.data.call(
                "pos.session",
                "q9_get_product_stock_quantities",
                [pos.session.id]
            );

            pos.q9StockQuantities = quantities && typeof quantities === "object"
                ? quantities
                : {};
            pos.q9StockSortReady = true;
        } catch (error) {
            console.error(
                "Q9SPORT: Could not load warehouse stock for product sorting.",
                error
            );
            // Keep the POS usable if the stock query is unavailable.
            pos.q9StockQuantities = {};
            pos.q9StockSortReady = true;
        } finally {
            pos.q9StockSortLoading = false;
        }
    },
});

/**
 * Keep Odoo's existing product order as the tie-breaker, but place:
 * 1) regular products with the highest available quantity first;
 * 2) lower quantities afterwards;
 * 3) service products at the end.
 *
 * This method is called by Odoo for the complete product list and separately
 * for each category when category grouping is enabled.
 */
patch(PosStore.prototype, {
    orderProductBySequenceAndFav(products) {
        const originalOrder = super.orderProductBySequenceAndFav(...arguments);
        const stockByTemplate = this.q9StockQuantities || {};

        return [...originalOrder].sort((a, b) => {
            const aIsService =
                a.type === "service" || a.detailed_type === "service";
            const bIsService =
                b.type === "service" || b.detailed_type === "service";

            if (aIsService !== bIsService) {
                return aIsService ? 1 : -1;
            }

            if (!aIsService) {
                const aQty = Number(stockByTemplate[a.id] || 0);
                const bQty = Number(stockByTemplate[b.id] || 0);

                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Preserve Odoo's own favorites/sequence/name ordering on ties.
            return originalOrder.indexOf(a) - originalOrder.indexOf(b);
        });
    },
});
