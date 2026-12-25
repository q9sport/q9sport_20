/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";


/* =========================================================
   Q9SPORT - LOAD WAREHOUSE QUANTITY ON HAND
========================================================= */

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);

        onMounted(() => {
            void this.q9LoadProductStockForSorting();
        });
    },

    async q9LoadProductStockForSorting() {
        const pos = this.pos;

        if (
            pos.q9StockSortLoading ||
            pos.q9StockSortReady
        ) {
            return;
        }

        pos.q9StockSortLoading = true;

        try {
            const quantities = await pos.data.call(
                "pos.session",
                "q9_get_product_stock_quantities",
                [pos.session.id]
            );

            // Keys are product.template IDs.
            pos.q9StockQuantities =
                quantities && typeof quantities === "object"
                    ? quantities
                    : {};

            pos.q9StockSortReady = true;

            console.log(
                "Q9SPORT STOCK SORT: Loaded",
                Object.keys(pos.q9StockQuantities).length,
                "product templates"
            );

            console.table(
                Object.entries(pos.q9StockQuantities).map(
                    ([templateId, quantity]) => ({
                        templateId,
                        quantityOnHand: quantity,
                    })
                )
            );

        } catch (error) {
            console.error(
                "Q9SPORT STOCK SORT: Failed to load stock",
                error
            );

            pos.q9StockQuantities = {};
            pos.q9StockSortReady = true;

        } finally {
            pos.q9StockSortLoading = false;
        }
    },
});


/* =========================================================
   Q9SPORT - SORT PRODUCTS BY QUANTITY ON HAND
========================================================= */

patch(PosStore.prototype, {

    /**
     * Products with the highest Quantity On Hand first.
     * Zero stock products afterwards.
     * Services always at the end.
     */
    orderProductBySequenceAndFav(products) {
        const originalOrder =
            super.orderProductBySequenceAndFav([...products]);

        const stock = this.q9StockQuantities || {};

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

            // Services always last.
            if (aIsService !== bIsService) {
                return aIsService ? 1 : -1;
            }

            // Product IDs here are product.template IDs.
            if (!aIsService && !bIsService) {
                const aQty = Number(stock[a.id] ?? 0);
                const bQty = Number(stock[b.id] ?? 0);

                // Descending Quantity On Hand.
                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Preserve Odoo's original ordering on ties.
            return (
                originalPositions.get(a.id) -
                originalPositions.get(b.id)
            );
        });
    },


    /**
     * Show one complete product list instead of category sections.
     */
    get productToDisplayByCateg() {
        const products = this.productsToDisplay;

        return products.length
            ? [["0", products]]
            : [];
    },

});
