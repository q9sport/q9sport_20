/** @odoo-module **/
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";

/* Q9SPORT: load free stock by exact product variant. */
patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(async () => this.q9LoadProductStockForSorting());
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

    q9GetVariantLabel(variant) {
        const values = variant.product_template_attribute_value_ids || [];
        const labels = values.map((value) => value.name || value.product_attribute_value_id?.name).filter(Boolean);
        return labels.length ? labels.join(" / ") : (variant.default_code || variant.display_name || variant.name);
    },

    q9GetVariantStock(variant) {
        return Math.max(0, Number(this.pos.q9StockQuantities?.[variant.id] ?? 0));
    },

    q9GetVariantCartQty(variant) {
        return this.currentOrder?.lines?.reduce((total, line) => {
            return line.product_id?.id === variant.id ? total + Number(line.qty || 0) : total;
        }, 0) || 0;
    },

    async q9AddVariantToOrder(template, variant) {
        if (!variant || !(await this.pos.canAddProductToCurrentOrder(template))) return;
        const stock = this.q9GetVariantStock(variant);
        const inCart = this.q9GetVariantCartQty(variant);
        if (!this.pos.config.allow_order_when_product_out_of_stock && stock <= inCart) {
            this.notification.add("No available stock for this size.", { type: "warning" });
            return;
        }
        const line = await this.pos.addLineToCurrentOrder(
            { product_id: variant, product_tmpl_id: template },
            {},
            variant.needToConfigure()
        );
        if (line) this.showOptionalProductPopupIfNeeded(template);
    },
});

/* Keep the existing global list and sort templates by their total variant stock. */
patch(PosStore.prototype, {
    get productToDisplayByCateg() {
        const products = this.productsToDisplay || [];
        return products.length ? [["0", products]] : [];
    },

    orderProductBySequenceAndFav(products) {
        const originalOrder = super.orderProductBySequenceAndFav(...arguments);
        const stock = this.q9StockQuantities || {};
        const templateStock = (template) => (template.product_variant_ids || []).reduce(
            (sum, variant) => sum + Number(stock[variant.id] ?? 0), 0
        );
        const originalPositions = new Map(originalOrder.map((product, index) => [product.id, index]));
        return [...originalOrder].sort((a, b) => {
            const aService = a.type === "service" || a.detailed_type === "service";
            const bService = b.type === "service" || b.detailed_type === "service";
            if (aService !== bService) return aService ? 1 : -1;
            const difference = templateStock(b) - templateStock(a);
            return difference || ((originalPositions.get(a.id) ?? 0) - (originalPositions.get(b.id) ?? 0));
        });
    },
});
