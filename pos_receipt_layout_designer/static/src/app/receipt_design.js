import { GeneratePrinterData } from "@point_of_sale/app/utils/printer/generate_printer_data";
import { generateQRCodeDataUrl } from "@point_of_sale/utils";
import { patch } from "@web/core/utils/patch";

/**
 * Design settings of a point of sale, or null for the Standard layout (core receipt untouched).
 * Same keys as pos.config._receipt_design_values() in Python.
 */
export function receiptDesign(config) {
    if (!config || !config.receipt_design_layout || config.receipt_design_layout === "standard") {
        return null;
    }
    return {
        layout: config.receipt_design_layout,
        show_logo: config.receipt_design_show_logo,
        logo_size: config.receipt_design_logo_size || "medium",
        font_size: config.receipt_design_font_size || "normal",
        product_code: config.receipt_design_product_code,
        show_discount: config.receipt_design_show_discount,
        show_customer: config.receipt_design_show_customer,
        show_cashier: config.receipt_design_show_cashier,
        qr_mode: config.receipt_design_qr_mode,
        qr_url: config.receipt_design_qr_url,
        qr_caption: config.receipt_design_qr_caption,
    };
}

/** Mirrors pos.config._receipt_design_classes(). */
export function receiptDesignClasses(design) {
    if (!design) {
        return "";
    }
    const classes = [
        "prd-receipt",
        `prd-layout-${design.layout}`,
        `prd-font-${design.font_size}`,
        `prd-logo-${design.logo_size}`,
    ];
    if (!design.show_logo) {
        classes.push("prd-hide-logo");
    }
    if (!design.show_discount) {
        classes.push("prd-hide-discount");
    }
    if (!design.show_customer) {
        classes.push("prd-hide-customer");
    }
    if (!design.show_cashier) {
        classes.push("prd-hide-cashier");
    }
    return classes.join(" ");
}

/** Mirrors pos.config._receipt_design_qr_value(). */
export function receiptDesignQrValue(design, reference) {
    if (!design || !reference) {
        return false;
    }
    if (design.qr_mode === "order") {
        return reference;
    }
    const url = (design.qr_url || "").trim();
    if (design.qr_mode === "url" && url) {
        return url.replaceAll("{order}", encodeURIComponent(reference));
    }
    return false;
}

patch(GeneratePrinterData.prototype, {
    /**
     * Adds `extra_data.receipt_design` read by the templates of this module (same data as
     * pos.order.order_receipt_generate_data in Python). False for the Standard layout.
     */
    generateReceiptData() {
        const data = super.generateReceiptData(...arguments);
        const design = receiptDesign(this.config);
        if (design) {
            const qrValue = receiptDesignQrValue(design, this.order.pos_reference);
            data.extra_data.receipt_design = {
                ...design,
                classes: receiptDesignClasses(design),
                qr_src: qrValue ? generateQRCodeDataUrl(qrValue) : false,
            };
        } else {
            data.extra_data.receipt_design = false;
        }
        return data;
    },
});
