/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";


/* =========================================================
   Q9SPORT - LOAD QUANTITY ON HAND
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

            pos.q9StockQuantities =
                quantities && typeof quantities === "object"
                    ? quantities
                    : {};

            pos.q9StockSortReady = true;

            console.log(
                "Q9SPORT STOCK SORT: Loaded Quantity On Hand",
                pos.q9StockQuantities
            );

        } catch (error) {
            console.error(
                "Q9SPORT STOCK SORT: Stock loading error",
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
   Q9SPORT - ONE GENERAL PRODUCT LIST
   NO CATEGORY / GROUP PRIORITY
========================================================= */

patch(PosStore.prototype, {

    get productToDisplayByCateg() {
        const products = this.productsToDisplay;

        // Display all products in one general list.
        // Do not split products by category.
        return products.length
            ? [["0", products]]
            : [];
    },


    /* =====================================================
       SORT BY QUANTITY ON HAND
    ===================================================== */

    orderProductBySequenceAndFav(products) {

        // Keep Odoo's original ordering as the tie-breaker.
        const originalOrder =
            super.orderProductBySequenceAndFav(...arguments);

        const stock = this.q9StockQuantities || {};

        const originalPositions = new Map(
            originalOrder.map((product, index) => [
                product.id,
                index,
            ])
        );

        return [...originalOrder].sort((a, b) => {

            const aService =
                a.type === "service" ||
                a.detailed_type === "service";

            const bService =
                b.type === "service" ||
                b.detailed_type === "service";


            // 1. Services always appear last.
            if (aService !== bService) {
                return aService ? 1 : -1;
            }


            // 2. Sort products by Quantity On Hand.
            // Highest quantity first.
            const aQty = Number(stock[a.id] ?? 0);
            const bQty = Number(stock[b.id] ?? 0);

            if (aQty !== bQty) {
                return bQty - aQty;
            }


            // 3. Preserve Odoo's original order
            // when stock quantities are equal.
            return (
                (originalPositions.get(a.id) ?? 0) -
                (originalPositions.get(b.id) ?? 0)
            );
        });
    },
});
