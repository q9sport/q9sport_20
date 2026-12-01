/* global posmodel */
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as FeedbackScreen from "@point_of_sale/../tests/pos/tours/utils/feedback_screen_util";
import { registry } from "@web/core/registry";

function payOrder() {
    return [
        ProductScreen.addOrderline("Receipt Desk", "2"),
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod("Cash"),
        PaymentScreen.clickValidate(),
        FeedbackScreen.isShown(),
    ].flat();
}

/**
 * Render the receipt of the last paid order like the printer does (iframe) and run `check` on it.
 */
function checkReceipt(content, check) {
    return {
        content,
        trigger: "body",
        run: async () => {
            const order = posmodel.models["pos.order"].getAll().find((o) => o.finalized);
            const data = posmodel.ticketPrinter.getOrderReceiptData(order);
            const iframe = await posmodel.ticketPrinter.generateIframe(
                "point_of_sale.pos_order_receipt",
                data
            );
            const doc = iframe.contentDocument || iframe.contentWindow.document;
            const receipt = doc.getElementById("pos-receipt");
            const error = check(receipt);
            if (error) {
                throw new Error(error);
            }
        },
    };
}

registry.category("web_tour.tours").add("PosReceiptDesignBoxedTour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            payOrder(),
            checkReceipt("Boxed receipt with product code and QR code", (receipt) => {
                const root = receipt.querySelector(".prd-receipt");
                if (!root) {
                    return "the receipt has no designer layout";
                }
                for (const css of ["prd-layout-boxed", "prd-logo-large", "prd-hide-cashier"]) {
                    if (!root.classList.contains(css)) {
                        return `missing class ${css}`;
                    }
                }
                if (!receipt.querySelector(".prd-section-title")?.textContent.includes("Items")) {
                    return "no Items heading";
                }
                if (!receipt.querySelector(".prd-product-code")?.textContent.includes("[RD-001]")) {
                    return "no product code";
                }
                const qr = receipt.querySelector(".prd-qr img.prd-qr-image");
                if (!qr || !qr.getAttribute("src").startsWith("data:image/svg+xml")) {
                    return "no QR code";
                }
                if (!receipt.querySelector(".prd-qr-caption")?.textContent.includes("Scan to rate us")) {
                    return "no QR caption";
                }
            }),
        ].flat(),
});

registry.category("web_tour.tours").add("PosReceiptDesignStandardTour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            payOrder(),
            checkReceipt("Standard layout leaves the receipt of Odoo as it is", (receipt) => {
                if (!receipt.querySelector(".total-amount")) {
                    return "the receipt was not rendered";
                }
                const added = receipt.querySelector(
                    ".prd-receipt, .prd-product-code, .prd-qr, .prd-section-title, .prd-header-end"
                );
                if (added) {
                    return `unexpected element ${added.className}`;
                }
            }),
        ].flat(),
});
