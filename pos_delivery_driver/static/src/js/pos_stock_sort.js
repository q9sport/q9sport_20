/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";


/**
 * Q9SPORT
 * Load available stock from the POS warehouse.
 */
patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);

        const pos = this.pos;

        // Reactive stock data so the product screen refreshes
        // after warehouse quantities have been loaded.
        pos.q9StockSortState = pos.q9StockSortState || useState({
            quantities: {},
            ready: false,
            loading: false,
        });

        onMounted(() => {
            void this.q9LoadProductStockForSorting();
        });
    },

    async q9LoadProductStockForSorting() {
        const pos = this.pos;
        const state = pos.q9StockSortState;

        if (!state || state.loading || state.ready) {
            return;
        }

        state.loading = true;

        try {
            const quantities = await pos.data.call(
                "pos.session",
                "q9_get_product_stock_quantities",
                [pos.session.id]
            );

            state.quantities =
                quantities && typeof quantities === "object"
                    ? quantities
                    : {};

            state.ready = true;

        } catch (error) {
            console.error(
                "Q9SPORT: Could not load warehouse stock quantities.",
                error
            );

            state.quantities = {};
            state.ready = true;

        } finally {
            state.loading = false;
        }
    },
});


/**
 * Q9SPORT - PRODUCT SORTING
 *
 * 1. Products with positive stock first.
 * 2. Highest available quantity first.
 * 3. Zero-stock products afterwards.
 * 4. Negative-stock products after zero-stock products.
 * 5. Services always at the end.
 *
 * Original Odoo order is preserved when quantities are equal.
 */
patch(PosStore.prototype, {
    orderProductBySequenceAndFav(products) {
        const originalOrder = super.orderProductBySequenceAndFav(
            ...arguments
        );

        const stockByTemplate =
            this.q9StockSortState?.quantities ||
            this.q9StockQuantities ||
            {};

        // Save original positions for stable sorting.
        const originalPositions = new Map(
            originalOrder.map((product, index) => [
                product.id,
                index,
            ])
        );

        return [...originalOrder].sort((a, b) => {
            const aIsService =
                a.type === "service" ||
                a.detailed_type === "service";

            const bIsService =
                b.type === "service" ||
                b.detailed_type === "service";

            // Services always come last.
            if (aIsService !== bIsService) {
                return aIsService ? 1 : -1;
            }

            // Sort normal products by available stock descending.
            if (!aIsService && !bIsService) {
                const aQty = Number(
                    stockByTemplate[a.id] ?? 0
                );

                const bQty = Number(
                    stockByTemplate[b.id] ?? 0
                );

                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Preserve Odoo's original order for equal quantities.
            return (
                originalPositions.get(a.id) -
                originalPositions.get(b.id)
            );
        });
    },
});
