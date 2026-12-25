/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";


/* =========================================================
   Q9SPORT - WAREHOUSE STOCK LOADING
========================================================= */

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);

        const pos = this.pos;

        // Initialize reactive stock state on the POS store.
        if (!pos.q9StockSortState) {
            pos.q9StockSortState = useState({
                quantities: {},
                ready: false,
                loading: false,
            });
        }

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

            // Keep the stock data accessible from the POS store.
            pos.q9StockQuantities = state.quantities;

            console.log(
                "Q9SPORT: Quantity On Hand loaded",
                Object.keys(state.quantities).length
            );

        } catch (error) {
            console.error(
                "Q9SPORT: Failed to load Quantity On Hand",
                error
            );

            state.quantities = {};
            state.ready = true;
            pos.q9StockQuantities = {};

        } finally {
            state.loading = false;
        }
    },
});


/* =========================================================
   Q9SPORT - STOCK DESCENDING PRODUCT ORDER
========================================================= */

patch(PosStore.prototype, {
    orderProductBySequenceAndFav(products) {
        const originalOrder =
            super.orderProductBySequenceAndFav(...arguments);

        const stock =
            this.q9StockSortState?.quantities ||
            this.q9StockQuantities ||
            {};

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

            // Services always appear last.
            if (aIsService !== bIsService) {
                return aIsService ? 1 : -1;
            }

            // Read stock using product.product ID.
            if (!aIsService && !bIsService) {
                const aQty = Number(stock[a.id] ?? 0);
                const bQty = Number(stock[b.id] ?? 0);

                // Highest Quantity On Hand first.
                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Preserve Odoo original order on equal quantities.
            return (
                originalPositions.get(a.id) -
                originalPositions.get(b.id)
            );
        });
    },
});
