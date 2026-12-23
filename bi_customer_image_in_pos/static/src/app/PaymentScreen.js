/** @odoo-module **/

import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { patch } from "@web/core/utils/patch";
import { getPartnerImageUrl } from "./partner_image";

patch(PaymentScreen.prototype, {
    get _partner_icon_url() {
        return getPartnerImageUrl(this.currentOrder?.getPartner());
    },
});
