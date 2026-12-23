/** @odoo-module **/

import { SelectPartnerButton } from "@point_of_sale/app/screens/product_screen/control_buttons/select_partner_button/select_partner_button";
import { patch } from "@web/core/utils/patch";
import { getPartnerImageUrl } from "./partner_image";

patch(SelectPartnerButton.prototype, {
    get _partner_icon_url() {
        return getPartnerImageUrl(this.props.partner);
    },
});
