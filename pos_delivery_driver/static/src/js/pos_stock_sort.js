/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
/* =========================================================
   Q9SPORT - LOAD WAREHOUSE STOCK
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

        } catch (error) {
            console.error(
                "Q9SPORT: Could not load warehouse stock.",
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
   Q9SPORT - GLOBAL STOCK DESCENDING ORDER
========================================================= */

patch(PosStore.prototype, {

    /**
     * Available quantity:
     * Highest stock first.
     * Lowest stock afterwards.
     * Services always last.
     */
    q9GetProductAvailableQty(product) {
        const quantities = this.q9StockQuantities || {};

        return Number(quantities[product.id] ?? 0);
    },


    q9IsServiceProduct(product) {
        return (
            product.type === "service" ||
            product.detailed_type === "service"
        );
    },


    /**
     * Preserve Odoo's original ordering for equal quantities.
     */
    orderProductBySequenceAndFav(products) {
        const originalOrder = super.orderProductBySequenceAndFav(
            [...products]
        );

        const stockByTemplate = this.q9StockQuantities || {};

        return [...originalOrder].sort((a, b) => {

            const aIsService = this.q9IsServiceProduct(a);
            const bIsService = this.q9IsServiceProduct(b);

            // Services always at the end.
            if (aIsService !== bIsService) {
                return aIsService ? 1 : -1;
            }

            // Stockable products: descending quantity.
            if (!aIsService) {
                const aQty = Number(stockByTemplate[a.id] ?? 0);
                const bQty = Number(stockByTemplate[b.id] ?? 0);

                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Keep Odoo's original order when quantities are equal.
            return originalOrder.indexOf(a) -
                originalOrder.indexOf(b);
        });
    },


    /**
     * Filter all eligible products, sort the complete collection
     * by stock first, then take Odoo's first 100 display records.
     *
     * This avoids Odoo taking the first 100 products before
     * applying the stock sorting.
     */
    filterExcludedProducts(products) {
        const filteredList = [];

        const excludedProductIds = new Set(
            this.getExcludedProductIds()
        );

        const availableCateg = new Set(
            (this.config.iface_available_categ_ids || [])
                .map(category => category.id)
        );

        for (const product of products) {

            if (
                excludedProductIds.has(product.id) ||
                !product.canBeDisplayed
            ) {
                continue;
            }

            if (
                availableCateg.size &&
                !this.config._pos_special_display_products_ids?.includes(
                    product.id
                ) &&
                !product.pos_categ_ids.some(
                    category => availableCateg.has(category.id)
                )
            ) {
                continue;
            }

            filteredList.push(product);
        }

        // Apply the global stock order before limiting the displayed list.
        const searchMode = Boolean(
            this.searchProductWord?.trim()
        );

        filteredList.sort((a, b) => {

            const aIsService = this.q9IsServiceProduct(a);
            const bIsService = this.q9IsServiceProduct(b);

            if (aIsService !== bIsService) {
                return aIsService ? 1 : -1;
            }

            if (!aIsService) {
                const aQty = this.q9GetProductAvailableQty(a);
                const bQty = this.q9GetProductAvailableQty(b);

                if (aQty !== bQty) {
                    return bQty - aQty;
                }
            }

            // Same-quantity tie-breaker.
            if (searchMode) {
                return (
                    Number(b.is_favorite || 0) -
                    Number(a.is_favorite || 0)
                );
            }

            if (a.is_favorite !== b.is_favorite) {
                return (
                    Number(b.is_favorite || 0) -
                    Number(a.is_favorite || 0)
                );
            }

            if (a.pos_sequence !== b.pos_sequence) {
                return (
                    Number(a.pos_sequence || 0) -
                    Number(b.pos_sequence || 0)
                );
            }

            return String(a.name || "").localeCompare(
                String(b.name || "")
            );
        });

        // Keep Odoo's standard display limit.
        return filteredList.slice(0, 100);
    },


    /**
     * Force one global product list.
     * Do not split products into separate category sections.
     *
     * Selecting a category still filters products normally
     * through Odoo's productsToDisplay getter.
     */
    get productToDisplayByCateg() {
        const products = this.productsToDisplay;

        return products.length
            ? [["0", products]]
            : [];
    },

});
