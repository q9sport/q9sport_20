/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";


/**
 * Q9SPORT - Load stock quantities from POS warehouse.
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

            pos.q9StockQuantities =
                quantities && typeof quantities === "object"
                    ? quantities
                    : {};

            pos.q9StockSortReady = true;

            console.log(
                "Q9SPORT: Warehouse stock loaded",
                Object.keys(pos.q9StockQuantities).length
            );

        } catch (error) {
            console.error(
                "Q9SPORT: Stock loading failed",
                error
            );

            pos.q9StockQuantities = {};
            pos.q9StockSortReady = true;

        } finally {
            pos.q9StockSortLoading = false;
        }
    },
});


/**
 * Q9SPORT - Sort products by warehouse stock.
 *
 * Positive stock: highest to lowest.
 * Zero stock: after available products.
 * Negative stock: after zero stock.
 * Services: always last.
 */
patch(PosStore.prototype, {
    orderProductBySequenceAndFav(products) {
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

            // Services always at the end.
            if (aService !== bService) {
                return aService ? 1 : -1;
            }

            // Sort regular products by stock descending.
            if (!aService && !bService) {
                const aQty = Number(stock[a.id] ?? 0);
                const bQty = Number(stock[b.id] ?? 0);

                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Keep Odoo's original order for equal quantities.
            return (
                originalPositions.get(a.id) -
                originalPositions.get(b.id)
            );
        });
    },
});
