import { proxy } from "@odoo/owl";

import { SIZES } from "@web/core/ui/ui_utils";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

import { sqxChatterPrefs } from "../core/preferences";

// Odoo lays the form out in columns on XXL screens only.
const COLUMNS_CLASS = "o_xxl_form_view h-100";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.sqxPrefs = proxy(sqxChatterPrefs);
    },

    get className() {
        const result = super.className;
        if (this.env.inDialog || this.sqxPrefs.hiddenModels.includes(this.props.resModel)) {
            return result;
        }
        const size = this.ui.size;
        if (this.sqxPrefs.position === "side" && size >= SIZES.LG) {
            result[COLUMNS_CLASS] = true;
        } else if (this.sqxPrefs.position === "bottom") {
            delete result[COLUMNS_CLASS];
        }
        return result;
    },
});
